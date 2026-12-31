import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useLocation, useParams } from "react-router";
import { Chargement } from "../components/Chargement";
import { DessinBbch } from "../components/DessinBbch";
import { Formulaire, Champ } from "../components/Formulaire";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import {
  api,
  type Brouillon,
  type Etablissement,
  type EtatIntervention,
  type Intervention,
  type InterventionResumee,
  type References,
  type Registre,
  type Version,
} from "../lib/api";
import { dateHeure, ares, jour, quantite, siret, traitementNumero } from "../lib/format";
import { MODES } from "../lib/libelles";
import { bilan, numeros } from "../lib/parcelles";
import { aujourdhui, identifiant } from "../lib/saisie";
import { DESSINES, libelleStade } from "../lib/stades";
import { AvecCampagne } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { Points } from "../components/Points";

const useReferences = () =>
  useQuery({
    queryKey: ["references"],
    queryFn: () => api<References>("GET", "/interventions/references"),
    staleTime: Infinity,
  });

function Fait() {
  const fait = (useLocation().state as { fait?: string } | null)?.fait;
  return fait ? <Message niveau="succes">{fait}</Message> : null;
}

export function Traitements({ modifiable, exploitant }: { modifiable: boolean; exploitant: boolean }) {
  return (
    <Page titre="Traitements">
      <Fait />
      <AvecExploitation>
        {(e) => (
          <AvecCampagne exploitation={e}>
            {(annee) => (
              <Liste key={e.id} exploitation={e} annee={annee} modifiable={modifiable} exploitant={exploitant} />
            )}
          </AvecCampagne>
        )}
      </AvecExploitation>
    </Page>
  );
}

interface ListeProps {
  exploitation: Etablissement;
  annee: number;
  modifiable: boolean;
  exploitant: boolean;
}

/** Traitements d'une campagne, avec tous les brouillons. */
export const useRegistre = (exploitation: Etablissement, annee: number) =>
  useQuery({
    queryKey: ["registre", exploitation.id, "liste", annee],
    queryFn: () => api<Registre>("GET", `/interventions?etablissement_id=${exploitation.id}&campagne=${annee}`),
  });

function Liste({ exploitation, modifiable, exploitant, annee }: ListeProps) {
  const requete = useRegistre(exploitation, annee);
  return (
    <>
      {modifiable && (
        <Link className="bouton bouton-principal" to={`/traitements/nouveau?exploitation=${exploitation.id}`}>
          Nouveau traitement
        </Link>
      )}
      <Chargement requete={requete}>
        {(r) => (
          <>
            {r.brouillons.length > 0 && (
              <Brouillons brouillons={r.brouillons} exploitation={exploitation} modifiable={modifiable} />
            )}
            {r.interventions.length === 0 && r.campagnes.length > 0 ? (
              <p className="vide">Aucun traitement enregistré pour la campagne {annee}.</p>
            ) : r.interventions.length === 0 ? (
              <p className="vide">
                Aucun traitement enregistré.
                {modifiable && " Touchez « Nouveau traitement » pour noter le premier."}
                {exploitant && (
                  <>
                    {" "}
                    Il reste des réglages à faire ? <Link to="/demarrer">Reprendre la configuration</Link>
                  </>
                )}
              </p>
            ) : (
              <ul className="registre">
                {r.interventions.map((i) => (
                  <li key={i.id}>
                    <Resume intervention={i} />
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </Chargement>
    </>
  );
}

export function enBref(noms: string[]): string {
  return noms.length > 3 ? `${noms.slice(0, 2).join(", ")} et ${noms.length - 2} autres` : noms.join(", ");
}

export function Resume({ intervention: i }: { intervention: InterventionResumee }) {
  return (
    <Link to={`/traitements/${i.id}`} className={i.statut === "annule" ? "annulee" : undefined}>
      <span className="ligne">
        <strong>
          n°&nbsp;{i.numero}, {jour(i.date)}
        </strong>{" "}
        {enBref(i.parcelles)}, {ares(i.surface_m2)}
      </span>
      {i.produits.map((p) => (
        <span className="ligne" key={p.ligne}>
          {p.produit}, {quantite(p.dose, p.unite)}
          {p.cible && <span className="aide"> contre {p.cible}</span>}
        </span>
      ))}
      {i.prestataire && <span className="aide">Par {i.prestataire}</span>}
      {i.statut === "annule" && <span className="situation situation-fermee">Annulé</span>}
      {i.a_completer > 0 && <span className="situation situation-limitee">À compléter pour l'export</span>}
    </Link>
  );
}

interface BrouillonsProps {
  brouillons: Brouillon[];
  exploitation: Etablissement;
  modifiable: boolean;
}

function Brouillons({ brouillons, exploitation, modifiable }: BrouillonsProps) {
  const cache = useQueryClient();
  const supprimer = useMutation({
    mutationFn: (id: string) => api("DELETE", `/brouillons/${id}`),
    onSuccess: () => cache.invalidateQueries({ queryKey: ["registre"] }),
  });
  // INT-12. Arrêté du 24 décembre 2025, article 4 : conversion avant le 31 janvier de l'année suivante.
  const cetteAnnee = Number(aujourdhui().slice(0, 4));
  const anciens = brouillons.filter((b) => {
    const annee = Number(b.saisie.date.slice(0, 4));
    return annee >= 2027 && annee < cetteAnnee;
  });
  return (
    <section className="section">
      <h2>Brouillons</h2>
      <p>Ils ne sont pas encore dans le registre.</p>
      {anciens.length > 0 && (
        <Message niveau="avertissement">
          {anciens.length > 1 ? `${anciens.length} brouillons datent` : "Un brouillon date"} d'une année passée. Les
          traitements d'une année sont à enregistrer avant le 31 janvier suivant.
        </Message>
      )}
      <ul className="fiches fiches-simples">
        {brouillons.map((b) => (
          <li key={b.id}>
            <div>
              <strong className="fiche-titre">
                {b.saisie.date ? jour(b.saisie.date) : "Sans date"}
                {b.saisie.produits.length > 0 && `, ${b.saisie.produits.map((p) => p.nom).join(", ")}`}
              </strong>
              <span className="aide">
                Par {b.auteur}, le {dateHeure(b.modifie_le)}
              </span>
            </div>
            {modifiable && (
              <div className="rangee">
                <Link
                  className="bouton"
                  to={`/traitements/nouveau?${new URLSearchParams({ exploitation: String(exploitation.id), brouillon: b.id })}`}
                >
                  Reprendre
                </Link>
                <button className="bouton" type="button" onClick={() => supprimer.mutate(b.id)}>
                  Supprimer
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
      {supprimer.error && <Message niveau="erreur">{supprimer.error.message}</Message>}
    </section>
  );
}

export function FicheTraitement({ modifiable }: { modifiable: boolean }) {
  const { id } = useParams();
  const requete = useQuery({
    queryKey: ["intervention", id],
    queryFn: () => api<Intervention>("GET", `/interventions/${encodeURIComponent(id!)}`),
  });
  return (
    <Page
      titre={
        requete.data ? `${traitementNumero(requete.data.numero)} du ${jour(requete.data.etat.date)}` : "Traitement"
      }
      retour={{
        vers: `/traitements${requete.data ? `?exploitation=${requete.data.etablissement_id}` : ""}`,
        nom: "Traitements",
      }}
    >
      {requete.data && <p className="aide">Campagne {requete.data.campagne}</p>}
      <Fait />
      <Chargement requete={requete}>{(i) => <Fiche key={i.version} intervention={i} modifiable={modifiable} />}</Chargement>
    </Page>
  );
}

function Fiche({ intervention: i, modifiable }: { intervention: Intervention; modifiable: boolean }) {
  const [annulation, setAnnulation] = useState(false);
  const [cle] = useState(identifiant);
  const cache = useQueryClient();
  const vivant = i.statut === "enregistre";
  const copie = `/traitements/nouveau?${new URLSearchParams({ exploitation: String(i.etablissement_id), copie: i.id })}`;
  // Annulée, une intervention montre ce qu'elle contenait juste avant.
  const montre = vivant ? i.etat : (i.versions[1]?.etat ?? i.etat);
  return (
    <>
      {!vivant && (
        <Message niveau="avertissement">
          Traitement annulé : {i.versions[0]?.motif}. Il reste au registre, mais ne sera pas exporté.
        </Message>
      )}
      {i.avertissements.length > 0 && (
        <Message niveau="avertissement">
          <Points liste={i.avertissements} />
        </Message>
      )}
      {i.a_completer.length > 0 && (
        <Message niveau="information">À compléter pour l'export : {i.a_completer.join(" ; ")}.</Message>
      )}
      {vivant && i.a_completer.length === 0 && <p className="situation situation-ouverte">Complet pour l'export</p>}
      <Detail etat={montre} />
      {modifiable && (
        <div className="rangee">
          {vivant && (
            <Link className="bouton" to={`/traitements/${i.id}/corriger`}>
              Corriger
            </Link>
          )}
          <Link className="bouton" to={copie}>
            Dupliquer
          </Link>
          {vivant && !annulation && (
            <button className="bouton" type="button" onClick={() => setAnnulation(true)}>
              Annuler ce traitement
            </button>
          )}
        </div>
      )}
      {annulation && vivant && (
        <Formulaire
          action="Annuler définitivement ce traitement"
          enCours="Annulation…"
          envoyer={async (valeur) => {
            await api("POST", `/interventions/${i.id}/annulation`, { version: i.version, cle, motif: valeur("motif") });
            for (const q of ["intervention", "registre", "reprises"]) void cache.invalidateQueries({ queryKey: [q] });
          }}
        >
          <Champ
            nom="motif"
            libelle="Pourquoi l'annuler ?"
            aide="Exemple : saisi deux fois. Le traitement reste visible au registre, marqué « Annulé »."
          />
        </Formulaire>
      )}
      <Historique versions={i.versions} />
    </>
  );
}

const ACTIONS: Record<Version["action"], string> = {
  creation: "Enregistré",
  correction: "Corrigé",
  annulation: "Annulé",
};

function Historique({ versions }: { versions: Version[] }) {
  return (
    <section className="section">
      <h2>Historique</h2>
      <ul className="fiches fiches-simples">
        {versions.map((v, rang) => (
          <li key={v.numero}>
            <div>
              <strong className="fiche-titre">
                {ACTIONS[v.action]} le {dateHeure(v.le)}
              </strong>
              <span className="ligne">
                Par {v.auteur}
                {v.motif && ` : ${v.motif}`}
              </span>
              {rang > 0 && v.action !== "annulation" && (
                <details className="repli">
                  <summary>Voir cette version</summary>
                  <Detail etat={v.etat} />
                </details>
              )}
            </div>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** L'état d'une intervention, actuel ou passé. */
function Detail({ etat }: { etat: EtatIntervention }) {
  const stades = useReferences().data?.stades ?? [];
  const actifs = etat.traitements.filter((t) => t.statut === "enregistre");
  const produits = [...new Map(actifs.map((t) => [t.ligne, t])).values()];
  const parcelles = [...new Map(actifs.map((t) => [t.parcelle_id, t])).values()];
  const heures = [etat.heure_debut && `de ${etat.heure_debut}`, etat.heure_fin && `à ${etat.heure_fin}`];
  const r = etat.rentree;
  return (
    <div className="detail">
      <h2>{produits.length > 1 ? `${produits.length} produits en mélange` : "Produit"}</h2>
      <ul className="fiches fiches-simples">
        {produits.map((p) => (
          <li key={p.ligne}>
            <div>
              <strong className="fiche-titre">
                {p.produit}, {quantite(p.dose, p.unite)}
              </strong>
              <span className="ligne">
                {p.cible ? `Contre ${p.cible}` : "Cible manquante"}
                {p.mode && p.mode !== p.cible && `, ${MODES[p.mode] ?? p.mode}`}
              </span>
              <span className="aide">
                {p.amm ? (
                  <>
                    AMM <span className="mono">{p.amm}</span>
                  </>
                ) : (
                  "Sans numéro d'AMM"
                )}
              </span>
            </div>
          </li>
        ))}
      </ul>
      <h2>{bilan(parcelles.map((p) => ({ surface_m2: p.surface_traitee_m2 })))}</h2>
      <ul className="fiches fiches-simples">
        {parcelles.map((p) => (
          <li key={p.parcelle_id}>
            <div>
              <strong className="fiche-titre">{p.parcelle}</strong>
              <span className="ligne">
                {ares(p.surface_traitee_m2)}
                {p.surface_parcelle_m2 !== null &&
                  p.surface_parcelle_m2 !== p.surface_traitee_m2 &&
                  ` sur ${ares(p.surface_parcelle_m2)}`}
                {p.bio && ", bio"}
              </span>
              {p.parcelle !== numeros(p) && <span className="aide">{numeros(p)}</span>}
            </div>
          </li>
        ))}
      </ul>
      <h2>Conditions</h2>
      {etat.stade && DESSINES[etat.stade] && <DessinBbch code={etat.stade} />}
      <dl className="donnees">
        <dt>Stade de la vigne</dt>
        <dd>{etat.stade ? libelleStade(etat.stade, stades) : "Non indiqué"}</dd>
        {etat.volume && (
          <div className="donnee">
            <dt>Volume de bouillie</dt>
            <dd>{quantite(etat.volume, "L/ha")}</dd>
          </div>
        )}
        {heures.some(Boolean) && (
          <div className="donnee">
            <dt>Heures</dt>
            <dd>{heures.filter(Boolean).join(" ")}</dd>
          </div>
        )}
        <dt>Traité par</dt>
        <dd>
          {etat.prestataire_nom ?? etat.exploitation_nom}, SIRET{" "}
          <span className="mono">{siret(etat.prestataire_siret ?? etat.exploitation_siret)}</span>
        </dd>
        {etat.prestataire_siret && (
          <div className="donnee">
            <dt>Pour</dt>
            <dd>
              {etat.exploitation_nom}, SIRET <span className="mono">{siret(etat.exploitation_siret)}</span>
            </dd>
          </div>
        )}
        {r && (
          <div className="donnee">
            <dt>Rentrée anticipée</dt>
            <dd>
              {[
                r.moment && `le ${r.moment.slice(0, 10).split("-").reverse().join("/")} à ${r.moment.slice(11)}`,
                r.delai && `délai de ${r.delai}`,
                r.lieu,
                r.motif,
                r.mesures,
              ]
                .filter(Boolean)
                .join(" ; ") || "Déclarée, sans précision"}
            </dd>
          </div>
        )}
        {etat.commentaire && (
          <div className="donnee">
            <dt>Remarques</dt>
            <dd>{etat.commentaire}</dd>
          </div>
        )}
      </dl>
    </div>
  );
}
