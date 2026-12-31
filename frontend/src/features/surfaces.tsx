import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, type Etablissement, type Parcelle } from "../lib/api";
import { ares, pluriel } from "../lib/format";
import { basculer, differeDuCasier, situer } from "../lib/parcelles";
import { AvecCampagne, Portee } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { relireParcellaire, useParcellaire } from "./parcelles";

const RETOUR = { vers: "/parcelles", nom: "Parcelles" };

/** Surface utilisée face à celle du casier viticole (PAR-16). Rien ne change sans l'accord de l'exploitant. */
export function Surfaces() {
  return (
    <Page titre="Comparer les surfaces" retour={RETOUR}>
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee, passee) => (
              <Comparaison key={`${e.id}-${annee}`} exploitation={e} annee={annee} passee={passee} />
            )}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

const ecart = (p: Parcelle) => p.surface_cvi_m2! - (p.surface_m2 ?? 0);

function origine(p: Parcelle): string {
  if (p.surface_saisie) return "saisie à la main";
  return p.contour ? "contour Telepac" : "surface admissible PAC";
}

function Comparaison({ exploitation, annee, passee }: { exploitation: Etablissement; annee: number; passee: boolean }) {
  const requete = useParcellaire(exploitation, annee);
  const [selection, setSelection] = useState<ReadonlySet<number>>(new Set());
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const reprendre = useMutation({
    mutationFn: (corps: { campagne: string; choix: { parcelle_id: number; surface_m2: number }[] }) =>
      api("PUT", "/parcelles/surfaces", { etablissement_id: exploitation.id, ...corps }),
    onSuccess: async () => {
      await relireParcellaire(cache);
      await naviguer(`/parcelles?exploitation=${exploitation.id}`);
    },
  });
  return (
    <Chargement requete={requete}>
      {(p) => {
        const actives = p.parcelles.filter((x) => !x.retiree);
        const differentes = actives
          .filter(differeDuCasier)
          .sort((a, b) => Math.abs(ecart(b)) - Math.abs(ecart(a)));
        const sansTotal = actives.filter((x) => x.surface_cvi_m2 === null).length;
        const choisies = differentes.filter((x) => selection.has(x.id));
        if (differentes.length === 0)
          return <p className="vide">Aucun écart de plus d'un are ou de plus de 5 % avec le casier viticole.</p>;
        return (
          <>
            <p>
              Le casier viticole donne la surface plantée. Le contour Telepac peut aussi comprendre des tournières. Les plus
              grands écarts sont en premier.
            </p>
            <Message niveau="avertissement">
              Un grand écart peut venir d'un rattachement : une plantation à cheval sur deux parcelles compte en entier
              dans une seule. Vérifiez-le avant de reprendre la surface.
            </Message>
            <div className="rangee">
              <button
                className="bouton"
                type="button"
                onClick={() =>
                  setSelection(choisies.length === differentes.length ? new Set() : new Set(differentes.map((x) => x.id)))
                }
              >
                {choisies.length === differentes.length ? "Tout désélectionner" : `Tout sélectionner (${differentes.length})`}
              </button>
            </div>
            <ul className="parcelles">
              {differentes.map((x) => (
                <li key={x.id}>
                  <label className="case">
                    <input
                      type="checkbox"
                      checked={selection.has(x.id)}
                      onChange={() => setSelection(basculer(selection, [x.id]))}
                    />
                    <span>
                      <strong>{x.libelle}</strong>
                      <span className="aide">{situer(x)}</span>
                      <span className="ligne">
                        Utilisée : {x.surface_m2 === null ? "inconnue" : `${ares(x.surface_m2)}, ${origine(x)}`}
                      </span>
                      <span className="ligne">
                        Casier viticole : {ares(x.surface_cvi_m2!)}
                        {x.surface_m2 !== null && `, soit ${ares(Math.abs(ecart(x)))} de ${ecart(x) > 0 ? "plus" : "moins"}`}
                      </span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
            {sansTotal > 0 && (
              <p className="aide">
                Sans comparaison : {pluriel(sansTotal, "parcelle")}, faute de plantation rattachée ou de surface au casier.
              </p>
            )}
            <Portee annee={annee} passee={passee} />
            <p>
              Les traitements enregistrés gardent leur surface. L'IFT de
              l'exploitation est recalculé avec les nouvelles.
            </p>
            {reprendre.error && <Message niveau="erreur">{reprendre.error.message}</Message>}
            <button
              className="bouton bouton-principal"
              type="button"
              disabled={choisies.length === 0 || reprendre.isPending}
              onClick={() =>
                reprendre.mutate({
                  campagne: String(annee),
                  choix: choisies.map((x) => ({ parcelle_id: x.id, surface_m2: x.surface_cvi_m2! })),
                })
              }
            >
              {choisies.length === 0
                ? "Choisissez des parcelles"
                : `Reprendre ${pluriel(choisies.length, "surface")} du casier`}
            </button>
          </>
        );
      }}
    </Chargement>
  );
}
