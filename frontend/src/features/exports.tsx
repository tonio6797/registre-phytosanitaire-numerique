import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { Telechargement } from "../components/Telechargement";
import { api, type ApercuExport, type Campagnes, type Etablissement } from "../lib/api";
import { jour, pluriel } from "../lib/format";
import { AvecCampagne } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { Points } from "../components/Points";

export function Exports({ modifiable }: { modifiable: boolean }) {
  return (
    <Page titre="Exporter le registre">
      <AvecExploitation inactives>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(_annee, _passee, campagne) => (
              <Export key={e.id} exploitation={e} campagne={campagne} modifiable={modifiable} />
            )}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

interface ExportProps {
  exploitation: Etablissement;
  campagne: Campagnes["campagnes"][number];
  modifiable: boolean;
}

export const useApercuExport = (exploitation: Etablissement, debut: string, fin: string) =>
  useQuery({
    queryKey: ["registre", exploitation.id, "export", debut, fin],
    queryFn: () => api<ApercuExport>("GET", `/exports?etablissement_id=${exploitation.id}&debut=${debut}&fin=${fin}`),
    placeholderData: keepPreviousData,
  });

/**
 * La campagne de l'en-tête (ADM-13), sauf si d'autres dates sont tapées. Elles s'écrivent dans
 * l'adresse, pour les retrouver après avoir corrigé un traitement (EXP-4), et ne valent que pour
 * cette campagne.
 */
function Export({ exploitation, campagne, modifiable }: ExportProps) {
  const [adresse, setAdresse] = useSearchParams();
  const gardee = adresse.get("annee") === String(campagne.annee);
  const debut = (gardee && adresse.get("debut")) || campagne.debut;
  const fin = (gardee && adresse.get("fin")) || campagne.fin;
  const requete = useApercuExport(exploitation, debut, fin);
  const a = requete.data;
  // Pendant un changement de période, l'ancien aperçu ne vaut plus.
  const pret = a !== undefined && !requete.isPlaceholderData;
  const choisir = (d: string, f: string) =>
    setAdresse(
      { exploitation: String(exploitation.id), annee: String(campagne.annee), debut: d, fin: f },
      { replace: true },
    );
  return (
    <>
      <fieldset className="periode">
        <legend>Période</legend>
        <div className="rangee">
          <button
            className="bouton pastille"
            type="button"
            aria-pressed={debut === campagne.debut && fin === campagne.fin}
            onClick={() => choisir(campagne.debut, campagne.fin)}
          >
            Campagne {campagne.annee}
          </button>
        </div>
        <div className="rangee">
          <div className="champ">
            <label htmlFor="debut">Du</label>
            <input
              id="debut"
              type="date"
              value={debut}
              onChange={(e) => e.target.value && choisir(e.target.value, fin)}
            />
          </div>
          <div className="champ">
            <label htmlFor="fin">Au</label>
            <input
              id="fin"
              type="date"
              value={fin}
              onChange={(e) => e.target.value && choisir(debut, e.target.value)}
            />
          </div>
        </div>
      </fieldset>
      {requete.isError && <Message niveau="erreur">{requete.error.message}</Message>}
      {!requete.isError && !pret && <p role="status">Chargement…</p>}
      {pret && !requete.isError && <Contenu apercu={a} exploitation={exploitation} modifiable={modifiable} />}
    </>
  );
}

interface ContenuProps {
  apercu: ApercuExport;
  exploitation: Etablissement;
  modifiable: boolean;
}

function Contenu({ apercu: a, exploitation, modifiable }: ContenuProps) {
  const n = a.traitements_incomplets;
  const brouillons = a.brouillons > 0 && (
    <Message niveau="avertissement">
      {pluriel(a.brouillons, "brouillon")} {a.brouillons > 1 ? "ne seront pas exportés" : "ne sera pas exporté"} :{" "}
      ce n'est pas encore le registre.{" "}
      <Link to={`/traitements?exploitation=${exploitation.id}`}>Voir les brouillons</Link>
    </Message>
  );
  if (a.traitements === 0) {
    return (
      <>
        <p className="vide">Aucun traitement enregistré sur cette période.</p>
        {brouillons}
      </>
    );
  }
  return (
    <>
      <p>
        <strong>{pluriel(a.traitements, "traitement")}</strong>, en {pluriel(a.interventions, "intervention")}. Un
        traitement est un produit appliqué sur une parcelle.
      </p>
      {brouillons}
      {n === 0 ? (
        <p className="situation situation-ouverte">Complet pour l'export</p>
      ) : (
        <>
          <h2>À compléter</h2>
          <Message niveau="avertissement">
            {pluriel(n, "traitement")} {n > 1 ? "sont incomplets" : "est incomplet"}. Vous pouvez exporter quand
            même : le PDF marquera «&nbsp;manquant&nbsp;» chaque donnée absente.
          </Message>
          <ul className="fiches">
            {a.incompletes.map((i) => (
              <li key={i.id}>
                <div>
                  <strong className="fiche-titre">{jour(i.jour)}</strong>
                  <span>{i.produits.join(", ")}</span>
                </div>
                <Points liste={i.manques} />
                {i.manques.some((m) => m.endsWith("localisation de la parcelle")) && (
                  <p className="aide">
                    Indiquez d'abord où est la parcelle, dans{" "}
                    <Link to={`/parcelles?exploitation=${exploitation.id}`}>Parcelles</Link>, puis corrigez le
                    traitement.
                  </p>
                )}
                <Link
                  className="bouton"
                  to={modifiable && exploitation.actif ? `/traitements/${i.id}/corriger` : `/traitements/${i.id}`}
                  aria-label={`${modifiable && exploitation.actif ? "Corriger" : "Voir"} le traitement du ${jour(i.jour)}, ${i.produits.join(", ")}`}
                >
                  {modifiable && exploitation.actif ? "Corriger" : "Voir"}
                </Link>
              </li>
            ))}
          </ul>
        </>
      )}
      <h2>Fichiers</h2>
      <p>Le téléchargement réunit trois fichiers dans un ZIP :</p>
      <ul className="points">
        <li>le JSON, format électronique aux intitulés de la notice du ministère ;</li>
        <li>le CSV, les mêmes données pour un tableur ;</li>
        <li>le PDF, à lire ou à imprimer.</li>
      </ul>
      <Message niveau="information">
        Le PDF seul n'est pas un registre électronique. Gardez et transmettez-le avec le JSON ou le CSV.
      </Message>
      <div className="barre-action">
        <Telechargement
          chemin={`/exports/registre.zip?etablissement_id=${exploitation.id}&debut=${a.debut}&fin=${a.fin}`}
          texte="Télécharger l'export"
          principal
        />
      </div>
    </>
  );
}
