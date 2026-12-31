import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { ChoixParcelles } from "../components/ChoixParcelles";
import { Champ, Formulaire } from "../components/Formulaire";
import { Page } from "../components/Page";
import { Suppression } from "../components/Suppression";
import { api, type Etablissement, type Parcellaire, type VendangeIft } from "../lib/api";
import { AvecExploitation } from "./exploitation";
import { useParcellaire } from "./parcelles";

/** Fin de vendange propre à certaines parcelles (IFT-1). */
export function VendangePropre() {
  const { annee = "" } = useParams();
  const [adresse] = useSearchParams();
  const retour = new URLSearchParams(adresse);
  retour.delete("jour");
  return (
    <Page titre={`Vendange ${annee} de certaines parcelles`} retour={{ vers: `/ift?${retour}`, nom: "IFT" }} large>
      <AvecExploitation>
        {(e) => <Charge key={e.id} exploitation={e} annee={annee} jour={adresse.get("jour")} />}
      </AvecExploitation>
    </Page>
  );
}

interface Props {
  exploitation: Etablissement;
  annee: string;
  /** Date à modifier. Vide : une nouvelle date. */
  jour: string | null;
}

function Charge(props: Props) {
  const { exploitation, annee } = props;
  const dates = useQuery({
    queryKey: ["registre", exploitation.id, "ift", "vendange", annee],
    queryFn: () =>
      api<VendangeIft>("GET", `/ift/vendanges/${encodeURIComponent(annee)}?etablissement_id=${exploitation.id}`),
  });
  const parcellaire = useParcellaire(exploitation, Number(annee));
  // Registre commencé après cette vendange : le plus ancien parcellaire connu sert, comme au bilan.
  const ancien = parcellaire.data?.parcelles.length === 0 ? Number(parcellaire.data.campagnes.at(-1) ?? annee) : null;
  const repli = useParcellaire(exploitation, ancien ?? Number(annee));
  return (
    <Chargement requete={dates}>
      {(d) => (
        <Chargement requete={ancien ? repli : parcellaire}>
          {(p) =>
            p.parcelles.length > 0 ? (
              <Saisie {...props} dates={d} parcellaire={p} />
            ) : (
              <p className="vide">Aucune parcelle à choisir.</p>
            )
          }
        </Chargement>
      )}
    </Chargement>
  );
}

function Saisie({ exploitation, annee, jour, dates, parcellaire }: Props & { dates: VendangeIft; parcellaire: Parcellaire }) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const existante = dates.propres.find((x) => x.jour === jour);
  const [selection, setSelection] = useState<ReadonlySet<number>>(
    () => new Set(existante?.parcelles.map((p) => p.id)),
  );

  async function noter(suivant: string | null, parcelles: number[]) {
    await api("PUT", `/ift/vendanges/${encodeURIComponent(annee)}/parcelles`, {
      etablissement_id: exploitation.id,
      jour: suivant,
      parcelles,
      remplace: existante?.jour ?? null,
    });
    await cache.invalidateQueries({ queryKey: ["registre", exploitation.id, "ift"] });
    await naviguer(`/ift?exploitation=${exploitation.id}`);
  }

  return (
    <>
      <p>
        Choisissez les parcelles vendangées à une autre date que le reste de l'exploitation. Leurs traitements comptent
        pour {annee} jusqu'à ce jour, puis pour l'année suivante.
      </p>
      <Formulaire action="Enregistrer la date" envoyer={(v) => noter(v("jour") || null, [...selection])}>
        <Champ nom="jour" type="date" libelle={`Dernier jour de la vendange ${annee}`} valeur={existante?.jour} />
      </Formulaire>
      {existante && (
        <Suppression
          objet="la date propre"
          question="Supprimer cette date ? Ses parcelles reprennent celle de l'exploitation."
          supprimer={() => noter(null, [])}
        />
      )}
      <ChoixParcelles
        parcelles={parcellaire.parcelles.filter((p) => !p.retiree || selection.has(p.id))}
        groupes={parcellaire.groupes}
        selection={selection}
        changer={setSelection}
      />
    </>
  );
}
