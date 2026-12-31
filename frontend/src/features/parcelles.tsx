import { useQuery, useQueryClient, type QueryClient } from "@tanstack/react-query";
import { useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router";
import { CarteDifferee } from "../components/CarteDifferee";
import type { Position } from "../components/Carte";
import { ChampCommune } from "../components/ChampCommune";
import { Chargement } from "../components/Chargement";
import { ChoixParcelles } from "../components/ChoixParcelles";
import { ChoixSurface } from "../components/ChoixSurface";
import { Case, Champ, Choix, Formulaire } from "../components/Formulaire";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { Points } from "../components/Points";
import { Suppression } from "../components/Suppression";
import { api, ErreurApi, type Etablissement, type Groupe, type Parcellaire, type Parcelle } from "../lib/api";
import { ares, dateHeure, pluriel } from "../lib/format";
import { CULTURES } from "../lib/libelles";
import { differeDuCasier, etiquette, numeros, situer, trier } from "../lib/parcelles";
import { AvecCampagne, Portee } from "./campagne";
import { AvecExploitation } from "./exploitation";

const RETOUR = { vers: "/parcelles", nom: "Parcelles" };

/** Sans campagne : le parcellaire le plus récent. */
export function useParcellaire(exploitation: Etablissement, annee: number | null) {
  return useQuery({
    queryKey: ["parcelles", exploitation.id, annee],
    queryFn: () =>
      api<Parcellaire>("GET", `/parcelles?etablissement_id=${exploitation.id}${annee ? `&campagne=${annee}` : ""}`),
  });
}

/** Après un changement des parcelles : l'IFT et les campagnes proposées en dépendent. */
export const relireParcellaire = (cache: QueryClient) =>
  Promise.all(["parcelles", "registre"].map((cle) => cache.invalidateQueries({ queryKey: [cle] })));

/** Une description vaut jusqu'à la suivante : l'année de celle qui sert. */
export const parcellaireDe = (p: Parcellaire) => p.campagnes.find((c) => c <= (p.campagne ?? ""));

export function Parcelles({ modifiable }: { modifiable: boolean }) {
  return (
    <Page titre="Parcelles" large>
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {/* Une sélection, un groupe ou un filtre d'une campagne pourrait tout masquer dans une autre. */}
            {(annee) => <Vue key={`${e.id}-${annee}`} exploitation={e} annee={annee} modifiable={modifiable} />}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

function Vue({ exploitation, annee, modifiable }: { exploitation: Etablissement; annee: number; modifiable: boolean }) {
  const requete = useParcellaire(exploitation, annee);
  const [selection, setSelection] = useState<ReadonlySet<number>>(new Set());
  const suite = `?exploitation=${exploitation.id}`;
  return (
    <Chargement requete={requete}>
      {(p) => {
        const actives = p.parcelles.filter((x) => !x.retiree);
        const differentes = actives.filter(differeDuCasier).length;
        const retirees = trier(p.parcelles.filter((x) => x.retiree));
        const modifier = (x: Parcelle) => (
          <Link className="bouton" to={`/parcelles/${x.id}${suite}`} aria-label={`Modifier ${x.libelle}`}>
            Modifier
          </Link>
        );
        return (
          <>
            {actives.length > 0 && (
              <p className="aide">
                Parcellaire {parcellaireDe(p)}
                {p.importe_le && `, importé de Telepac le ${dateHeure(p.importe_le)}`}.
              </p>
            )}
            {modifiable && actives.length > 0 && (
              <div className="rangee">
                <Link
                  className="bouton"
                  to={`/parcelles/import${suite}`}
                >
                  Importer un dossier Telepac
                </Link>
                <Link className="bouton" to={`/parcelles/nouvelle${suite}`}>
                  Ajouter une parcelle à la main
                </Link>
                <Link className="bouton" to={`/parcelles/cepages${suite}`}>
                  Cépages
                </Link>
              </div>
            )}
            {modifiable && differentes > 0 && (
              <p>
                {pluriel(differentes, "parcelle")} : la surface diffère de celle du casier viticole.{" "}
                <Link to={`/parcelles/surfaces${suite}`}>Comparer les surfaces</Link>
              </p>
            )}
            {modifiable && p.groupes.length > 0 && (
              <details className="repli">
                <summary>Modifier ou supprimer un groupe ({p.groupes.length})</summary>
                <ul className="parcelles">
                  {p.groupes.map((g) => (
                    <li key={g.id}>
                      <Link className="retour" to={`/groupes/${g.id}${suite}`}>
                        {g.nom}
                      </Link>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {actives.length === 0 ? (
              <p className="vide">
                Aucune parcelle
                {p.campagnes.length > 0 &&
                  ` connue pour la campagne ${annee}. Votre plus ancien parcellaire est celui de ${p.campagnes.at(-1)}`}
                .{" "}
                {modifiable
                  ? "Importez votre dossier Telepac, ou placez une parcelle sur la carte."
                  : "L'exploitant doit d'abord importer son dossier Telepac."}
              </p>
            ) : (
              <ChoixParcelles
                parcelles={actives}
                groupes={p.groupes}
                selection={selection}
                changer={setSelection}
                action={modifiable ? modifier : undefined}
              >
                {modifiable && selection.size > 0 && (
                  <>
                    <Link
                      className="bouton"
                      to={`/parcelles/selection${suite}`}
                      state={{ selection: [...selection] }}
                      aria-label="Modifier la sélection"
                    >
                      Modifier
                    </Link>
                    <Link
                      className="bouton"
                      to={`/groupes/nouveau${suite}`}
                      state={{ selection: [...selection] }}
                    >
                      Créer un groupe
                    </Link>
                  </>
                )}
              </ChoixParcelles>
            )}
            {modifiable && actives.length === 0 && (
              <div className="rangee">
                <Link
                  className="bouton bouton-principal"
                  to={`/parcelles/import${suite}`}
                >
                  Importer un dossier Telepac
                </Link>
                <Link className="bouton" to={`/parcelles/nouvelle${suite}`}>
                  Ajouter une parcelle à la main
                </Link>
              </div>
            )}
            {retirees.length > 0 && (
              <details className="repli">
                <summary>Parcelles retirées ({retirees.length})</summary>
                <ul className="fiches">
                  {retirees.map((x) => (
                    <li key={x.id}>
                      <div>
                        <strong className="fiche-titre">{x.libelle}</strong>
                        <span className="aide">{numeros(x)}</span>
                      </div>
                      <span>{x.surface_m2 !== null && ares(x.surface_m2)}</span>
                      {modifiable && modifier(x)}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        );
      }}
    </Chargement>
  );
}

/** Sans identifiant : une parcelle hors déclaration PAC (PAR-5). */
export function FicheParcelle() {
  const { id } = useParams();
  return (
    <Page titre={id ? "Modifier la parcelle" : "Ajouter une parcelle"} retour={RETOUR}>
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee, passee) => (
              <Chargee key={`${e.id}-${annee}`} exploitation={e} annee={annee} passee={passee} id={id} />
            )}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

interface CampagneProps {
  exploitation: Etablissement;
  annee: number;
  /** Ce qu'on y corrige vaut aussi pour les suivantes. */
  passee: boolean;
}

function Chargee({ id, ...lieu }: CampagneProps & { id?: string }) {
  const requete = useParcellaire(lieu.exploitation, lieu.annee);
  return (
    <Chargement requete={requete}>
      {(p) => {
        const existante = p.parcelles.find((x) => String(x.id) === id);
        if (id && !existante)
          return (
            <Message niveau="erreur">
              Cette parcelle n'existe pas, ou pas encore pendant la campagne {lieu.annee}.
            </Message>
          );
        return (
          <SaisieParcelle
            {...lieu}
            voisines={p.parcelles.filter((x) => !x.retiree && x !== existante)}
            existante={existante}
          />
        );
      }}
    </Chargement>
  );
}

function SaisieParcelle({
  exploitation,
  annee,
  passee,
  voisines,
  existante,
}: CampagneProps & {
  voisines: Parcelle[];
  existante?: Parcelle;
}) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const champs = useRef<HTMLDivElement>(null);
  const declaree = existante?.ilot != null;
  const [position, setPosition] = useState<Position | null>(
    existante?.longitude != null && existante.latitude != null
      ? { longitude: existante.longitude, latitude: existante.latitude }
      : null,
  );
  // Pour une parcelle déclarée, seulement elle ; sinon les voisines servent de repère.
  const [reperes] = useState(() =>
    (declaree ? [existante!] : voisines).map((p) => ({ ...p, cle: String(p.id), libelle: etiquette(p) })),
  );

  function placer({ longitude, latitude }: Position) {
    const arrondie = { longitude: Number(longitude.toFixed(6)), latitude: Number(latitude.toFixed(6)) };
    setPosition(arrondie);
    for (const [nom, valeur] of Object.entries(arrondie)) {
      const champ = champs.current?.querySelector<HTMLInputElement>(`input[name="${nom}"]`);
      if (champ) champ.value = String(valeur);
    }
  }

  async function revenir() {
    await relireParcellaire(cache);
    await naviguer(`/parcelles?exploitation=${exploitation.id}`);
  }

  return (
    <>
      {declaree ? (
        <>
          <CarteDifferee reperes={reperes} />
          <p>
            <strong>{numeros(existante!)}</strong>
            <span className="ligne aide">{situer(existante!)}</span>
            <span className="ligne aide">Déclaration PAC {existante!.campagne}</span>
          </p>
        </>
      ) : (
        <>
          <p>Pour une parcelle absente de votre déclaration PAC. Touchez la carte à son emplacement.</p>
          <CarteDifferee reperes={reperes} position={position} placer={placer} />
        </>
      )}
      <Portee annee={annee} passee={passee} />
      <Formulaire
        action="Enregistrer la parcelle"
        envoyer={async (v) => {
          // Vide voudrait dire « comme la déclaration » : ce n'est pas ce qui est coché.
          if (v("source_surface") === "autre" && !v("surface").trim())
            throw new ErreurApi("Indiquez la surface en ares. Exemple : 35,5.", 422, "surface");
          const corps = {
            campagne: String(annee),
            nom: v("nom") || null,
            surface: v("surface"),
            unite: "a",
            precision: v("precision") || null,
            bio: v("bio") === "on",
            ...(!declaree && {
              insee: v("insee") || null,
              latitude: v("latitude"),
              longitude: v("longitude"),
            }),
          };
          if (existante) {
            const retiree = v("exploitee") !== "on";
            await api("PUT", `/parcelles/${existante.id}`, { ...corps, retiree });
          } else {
            await api("POST", "/parcelles", { ...corps, etablissement_id: exploitation.id });
          }
          await revenir();
        }}
      >
        <Champ
          nom="nom"
          libelle={declaree ? "Nom (facultatif)" : "Nom"}
          aide="Celui que vous employez : Clos du Haut, Riesling route de…"
          valeur={existante?.nom}
        />
        <ChoixSurface parcelle={existante} />
        {existante && existante.cepages.length > 0 && (
          <div>
            <strong>Cépages, d'après le casier viticole</strong>
            <div>
              <Points
                liste={existante.cepages.map((c) =>
                  [c.cepage, c.surface_m2 !== null && ares(c.surface_m2), c.annee && `planté en ${c.annee}`, c.lieu_dit]
                    .filter(Boolean)
                    .join(", "),
                )}
              />
            </div>
          </div>
        )}
        <Choix
          nom="precision"
          libelle="Culture"
          options={CULTURES}
          valeur={existante ? (existante.precision ?? "") : "001"}
        />
        <Case
          nom="bio"
          libelle="Conduite en agriculture biologique"
          aide="Figure dans le registre."
          coche={existante?.bio ?? false}
        />
        {declaree && (
          <p className="aide">
            {existante!.corrections.length > 0 &&
              `Votre déclaration PAC indique : ${existante!.corrections.join(", ")}. `}
            Une correction faite ici ne change pas votre déclaration PAC. Elle est gardée aux prochains
            imports, sauf si la déclaration change sur ce point.
          </p>
        )}
        {!declaree && (
          <>
            <div className="formulaire" ref={champs}>
              <Champ
                nom="latitude"
                libelle="Latitude"
                aide="Remplie quand vous touchez la carte. Exemple : 47,02552."
                valeur={existante?.latitude?.toString()}
              />
              <Champ nom="longitude" libelle="Longitude" valeur={existante?.longitude?.toString()} />
            </div>
            <ChampCommune nom="insee" valeur={existante?.insee} />
          </>
        )}
        {existante && (
          <Case
            nom="exploitee"
            libelle="Parcelle exploitée"
            aide={`Décochez si vous ne l'exploitez plus à partir de ${annee}. Rien n'est effacé.`}
            coche={!existante.retiree}
          />
        )}
      </Formulaire>
      {existante && (
        <Suppression
          objet="la parcelle"
          question={
            `Supprimer « ${existante.libelle} » de toutes les campagnes ? Faites-le seulement si elle a été créée par erreur.` +
            (existante.retiree ? "" : " Si vous ne l'exploitez plus, décochez plutôt « Parcelle exploitée ».") +
            (declaree ? " Un nouvel import Telepac qui la contient la recréera." : "")
          }
          supprimer={async () => {
            await api("DELETE", `/parcelles/${existante.id}`);
            await revenir();
          }}
        />
      )}
    </>
  );
}

/** Culture et bio de plusieurs parcelles à la fois (PAR-3). */
export function LotParcelles() {
  return (
    <Page titre="Modifier la sélection" retour={RETOUR} large>
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee, passee) => <LotCharge key={`${e.id}-${annee}`} exploitation={e} annee={annee} passee={passee} />}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

function LotCharge(lieu: CampagneProps) {
  const requete = useParcellaire(lieu.exploitation, lieu.annee);
  return (
    <Chargement requete={requete}>
      {(p) =>
        p.parcelles.length > 0 ? (
          <SaisieLot {...lieu} parcellaire={p} />
        ) : (
          <p className="vide">Aucune parcelle à modifier.</p>
        )
      }
    </Chargement>
  );
}

function SaisieLot({ exploitation, annee, passee, parcellaire }: CampagneProps & { parcellaire: Parcellaire }) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const { state } = useLocation();
  const [selection, setSelection] = useState<ReadonlySet<number>>(() => new Set<number>(state?.selection ?? []));
  const nombre = selection.size;
  return (
    <>
      <Portee annee={annee} passee={passee} />
      <p className="aide">Votre déclaration PAC ne change pas.</p>
      <Formulaire
        action={nombre > 1 ? `Modifier ${nombre} parcelles` : "Modifier la parcelle"}
        envoyer={async (v) => {
          await api("PUT", "/parcelles", {
            etablissement_id: exploitation.id,
            campagne: String(annee),
            parcelles: [...selection],
            precision: v("precision") || null,
            bio: v("bio") === "" ? null : v("bio") === "oui",
          });
          await relireParcellaire(cache);
          await naviguer(`/parcelles?exploitation=${exploitation.id}`);
        }}
      >
        <Choix
          nom="precision"
          libelle="Culture"
          options={{ "": { nom: "Ne pas changer" }, ...CULTURES }}
          valeur=""
        />
        <Choix
          nom="bio"
          libelle="Conduite en agriculture biologique"
          options={{ "": { nom: "Ne pas changer" }, oui: { nom: "Agriculture biologique" }, non: { nom: "Non bio" } }}
          valeur=""
        />
      </Formulaire>
      <ChoixParcelles
        parcelles={parcellaire.parcelles.filter((p) => !p.retiree)}
        groupes={parcellaire.groupes}
        selection={selection}
        changer={setSelection}
      />
    </>
  );
}

export function FicheGroupe() {
  const { id } = useParams();
  return (
    <Page titre={id ? "Modifier le groupe" : "Créer un groupe"} retour={RETOUR} large>
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee) => <GroupeCharge key={`${e.id}-${annee}`} exploitation={e} annee={annee} id={id} />}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

function GroupeCharge({ exploitation, annee, id }: { exploitation: Etablissement; annee: number; id?: string }) {
  const requete = useParcellaire(exploitation, annee);
  return (
    <Chargement requete={requete}>
      {(p) => {
        const existant = p.groupes.find((g) => String(g.id) === id);
        if (id && !existant) return <Message niveau="erreur">Ce groupe n'existe pas.</Message>;
        return <SaisieGroupe exploitation={exploitation} parcellaire={p} existant={existant} />;
      }}
    </Chargement>
  );
}

function SaisieGroupe({
  exploitation,
  parcellaire,
  existant,
}: {
  exploitation: Etablissement;
  parcellaire: Parcellaire;
  existant?: Groupe;
}) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const { state } = useLocation();
  const [selection, setSelection] = useState<ReadonlySet<number>>(
    () => new Set<number>(existant?.parcelles ?? state?.selection ?? []),
  );
  const revenir = async () => {
    await cache.invalidateQueries({ queryKey: ["parcelles"] });
    await naviguer(`/parcelles?exploitation=${exploitation.id}`);
  };
  return (
    <>
      <Formulaire
        action="Enregistrer le groupe"
        envoyer={async (v) => {
          // Les membres absents de cette campagne restent dans le groupe.
          const corps = { nom: v("nom"), parcelles: [...selection] };
          if (existant) await api("PUT", `/groupes/${existant.id}`, corps);
          else await api("POST", "/groupes", { ...corps, etablissement_id: exploitation.id });
          await revenir();
        }}
      >
        <Champ
          nom="nom"
          libelle="Nom du groupe"
          aide="Un cépage, un secteur… Une parcelle peut être dans plusieurs groupes."
          valeur={existant?.nom}
        />
      </Formulaire>
      {existant && (
        <Suppression
          objet="le groupe"
          question={`Supprimer « ${existant.nom} » ? Ses parcelles restent.`}
          supprimer={async () => {
            await api("DELETE", `/groupes/${existant.id}`);
            await revenir();
          }}
        />
      )}
      <ChoixParcelles
        parcelles={parcellaire.parcelles.filter((p) => !p.retiree)}
        groupes={[]}
        selection={selection}
        changer={setSelection}
      />
    </>
  );
}
