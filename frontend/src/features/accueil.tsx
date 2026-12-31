import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { Link, Navigate } from "react-router";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import {
  api,
  type Campagnes,
  type Etablissement,
  type RentreeEnCours,
} from "../lib/api";
import { dateHeure, ift, jour, pluriel, taille } from "../lib/format";
import type { Compte } from "../lib/api";
import { bilan, nomsCepages } from "../lib/parcelles";
import { useEtablissements } from "./etablissements";
import { ESPACE_FAIBLE, useEtat } from "./etat";
import { AvecCampagne } from "./campagne";
import { AvecExploitation } from "./exploitation";
import { useApercuExport } from "./exports";
import { useBilanIft } from "./ift";
import { enBref, Resume, useRegistre } from "./interventions";
import { parcellaireDe, useParcellaire } from "./parcelles";
import { EtatProduit, useFavoris } from "./produits";

/** Première page : l'essentiel de chaque rubrique (ADM-11), ou la configuration s'il n'y a pas d'exploitation (ADM-9). */
export function Accueil({ compte }: { compte: Compte }) {
  const exploitant = compte.role === "exploitant";
  return (
    <Chargement requete={useEtablissements()}>
      {(tous) =>
        tous.some((e) => e.type === "exploitation" && e.actif) ? (
          <Page titre="Accueil" large>
            <AvecExploitation>
              {(e) => (
                <Tuiles key={e.id} exploitation={e} exploitant={exploitant} modifiable={compte.role !== "lecteur"} />
              )}
            </AvecExploitation>
          </Page>
        ) : (
          <Navigate to={exploitant ? "/demarrer" : "/reglages"} replace />
        )
      }
    </Chargement>
  );
}

interface Props {
  exploitation: Etablissement;
}

function Tuiles({ exploitation, exploitant, modifiable }: Props & { exploitant: boolean; modifiable: boolean }) {
  return (
    <>
      {modifiable && (
        <Link className="bouton bouton-principal debut" to={`/traitements/nouveau?exploitation=${exploitation.id}`}>
          Nouveau traitement
        </Link>
      )}
      <div className="tuiles">
        <Rentrees exploitation={exploitation} />
        <Traitements exploitation={exploitation} />
        <Produits />
        <Parcelles exploitation={exploitation} exploitant={exploitant} />
        <Ift exploitation={exploitation} />
        <Export exploitation={exploitation} />
        {exploitant && <Sauvegarde />}
      </div>
    </>
  );
}

/** Le titre mène à la page entière. Chaque tuile charge seule : une panne n'en masque pas une autre. */
function Tuile({ titre, vers, children }: { titre: string; vers?: string; children: ReactNode }) {
  return (
    <section className="tuile">
      <h2>
        {vers ? (
          <Link to={vers}>
            {titre} <span aria-hidden="true">→</span>
          </Link>
        ) : (
          titre
        )}
      </h2>
      {children}
    </section>
  );
}

function Rentrees({ exploitation }: Props) {
  const requete = useQuery({
    queryKey: ["registre", exploitation.id, "rentrees"],
    queryFn: () => api<RentreeEnCours[]>("GET", `/interventions/rentrees?etablissement_id=${exploitation.id}`),
    // Un délai se termine pendant que la page reste ouverte.
    refetchInterval: 60_000,
  });
  return (
    <Tuile titre="Rentrée dans les vignes">
      <Chargement requete={requete}>
        {(liste) =>
          liste.length === 0 ? (
            <p>Aucun délai de rentrée en cours, d'après les traitements enregistrés.</p>
          ) : (
            <ul className="tuile-liste">
              {liste.map((r) => (
                <li key={r.id}>
                  <Link to={`/traitements/${r.id}`}>
                    {jour(r.date)}, {enBref(r.parcelles)}
                  </Link>
                  <span className="ligne">{r.message}</span>
                </li>
              ))}
            </ul>
          )
        }
      </Chargement>
    </Tuile>
  );
}

function Traitements({ exploitation }: Props) {
  const vers = `/traitements?exploitation=${exploitation.id}`;
  return (
    <Tuile titre="Derniers traitements" vers={vers}>
      <AvecCampagne exploitation={exploitation}>
        {(annee) => <TraitementsDe exploitation={exploitation} annee={annee} vers={vers} />}
      </AvecCampagne>
    </Tuile>
  );
}

function TraitementsDe({ exploitation, annee, vers }: Props & { annee: number; vers: string }) {
  return (
    <Chargement requete={useRegistre(exploitation, annee)}>
      {(r) => {
        const derniers = r.interventions.filter((i) => i.statut === "enregistre").slice(0, 3);
        return (
          <>
            {derniers.length === 0 ? (
              <p>Aucun traitement enregistré{r.campagnes.length > 0 && ` pour la campagne ${annee}`}.</p>
            ) : (
              <ul className="registre">
                {derniers.map((i) => (
                  <li key={i.id}>
                    <Resume intervention={i} />
                  </li>
                ))}
              </ul>
            )}
            {r.brouillons.length > 0 && (
              <p>
                <Link to={vers}>{pluriel(r.brouillons.length, "brouillon")} à terminer</Link>
              </p>
            )}
          </>
        );
      }}
    </Chargement>
  );
}

function Produits() {
  const montres = 4;
  return (
    <Tuile titre="Mes produits" vers="/produits">
      <Chargement requete={useFavoris()}>
        {(liste) => {
          // Ceux dont l'emploi est limité d'abord.
          const tries = [...liste].sort(
            (a, b) => Number(a.produit?.situation === "autorise") - Number(b.produit?.situation === "autorise"),
          );
          return liste.length === 0 ? (
            <p>Aucun produit gardé. Cherchez-en un, puis touchez « Ajouter ».</p>
          ) : (
            <>
              <ul className="tuile-liste">
                {tries.slice(0, montres).map(({ amm, nom, produit }) => (
                  <li key={amm}>
                    {produit ? <Link to={`/produits/${amm}`} state={{ retour: "/" }}>{nom}</Link> : nom}
                    {produit ? (
                      <EtatProduit produit={produit} />
                    ) : (
                      <span className="situation situation-fermee">N'est plus dans le catalogue</span>
                    )}
                  </li>
                ))}
              </ul>
              {liste.length > montres && <p className="aide">Et {pluriel(liste.length - montres, "autre")}.</p>}
            </>
          );
        }}
      </Chargement>
    </Tuile>
  );
}

function Parcelles({ exploitation, exploitant }: Props & { exploitant: boolean }) {
  return (
    <Tuile titre="Parcelles" vers={`/parcelles?exploitation=${exploitation.id}`}>
      <AvecCampagne exploitation={exploitation}>
        {(annee) => <ParcellesDe exploitation={exploitation} exploitant={exploitant} annee={annee} />}
      </AvecCampagne>
    </Tuile>
  );
}

function ParcellesDe({ exploitation, exploitant, annee }: Props & { exploitant: boolean; annee: number }) {
  return (
    <Chargement requete={useParcellaire(exploitation, annee)}>
      {(p) => {
        const actives = p.parcelles.filter((x) => !x.retiree);
        const cepages = [...new Set(actives.flatMap(nomsCepages))];
        if (actives.length === 0 && p.campagnes.length > 0) {
          return <p>Aucune parcelle connue pour la campagne {annee}.</p>;
        }
        if (actives.length === 0) {
          return (
            <p>
              Aucune parcelle. {exploitant && <Link to="/demarrer/parcelles">Importer votre dossier Telepac</Link>}
            </p>
          );
        }
        return (
          <>
            <p className="tuile-fort">{bilan(actives)}</p>
            <p className="aide">Parcellaire {parcellaireDe(p)}</p>
            {cepages.length > 0 && <p>{enBref(cepages)}</p>}
          </>
        );
      }}
    </Chargement>
  );
}

function Ift({ exploitation }: Props) {
  return (
    <Tuile titre="IFT" vers={`/ift?exploitation=${exploitation.id}`}>
      <AvecCampagne exploitation={exploitation}>
        {(annee) => <IftDe exploitation={exploitation} annee={annee} />}
      </AvecCampagne>
    </Tuile>
  );
}

function IftDe({ exploitation, annee }: Props & { annee: number }) {
  return (
    <Chargement requete={useBilanIft(exploitation, annee)}>
      {(b) =>
        b.traitements === 0 ? (
          <p>Aucun traitement pendant la campagne {b.annee}.</p>
        ) : b.ift === null ? (
          <p>Pas de calcul : aucune parcelle n'a de surface.</p>
        ) : (
          <>
            <p>
              <span className="chiffre">{ift(b.ift.total)}</span> pour la campagne {b.annee}
            </p>
            {b.campagne_doses !== b.annee && (
              <p className="situation situation-limitee">Provisoire, doses {b.campagne_doses}</p>
            )}
          </>
        )
      }
    </Chargement>
  );
}

function Export({ exploitation }: Props) {
  return (
    <Tuile titre="Export" vers={`/export?exploitation=${exploitation.id}`}>
      <AvecCampagne exploitation={exploitation}>
        {(_annee, _passee, c) => <ExportDe exploitation={exploitation} campagne={c} />}
      </AvecCampagne>
    </Tuile>
  );
}

function ExportDe({ exploitation, campagne }: Props & { campagne: Campagnes["campagnes"][number] }) {
  return (
    <Chargement requete={useApercuExport(exploitation, campagne.debut, campagne.fin)}>
      {(a) =>
        a.interventions === 0 ? (
          <p>Rien à exporter pour la campagne {campagne.annee}.</p>
        ) : (
          <>
            <p>
              Campagne {campagne.annee} : {pluriel(a.interventions, "intervention")}.
            </p>
            {a.incompletes.length > 0 ? (
              <p className="situation situation-limitee">
                {pluriel(a.incompletes.length, "intervention")} à compléter
              </p>
            ) : (
              <p className="situation situation-ouverte">Rien à compléter</p>
            )}
          </>
        )
      }
    </Chargement>
  );
}

function Sauvegarde() {
  return (
    <Tuile titre="Sauvegarde" vers="/reglages#sauvegardes">
      <Chargement requete={useEtat()}>
        {(e) => (
          <>
            {(e.erreur_sauvegarde || e.sauvegarde_ancienne) && (
              <Message niveau="avertissement">
                {e.erreur_sauvegarde
                  ? "La dernière sauvegarde automatique a échoué."
                  : "Aucune sauvegarde depuis plus de 48 heures."}
              </Message>
            )}
            {e.espace_libre < ESPACE_FAIBLE && (
              <Message niveau="avertissement">Il ne reste que {taille(e.espace_libre)} sur le disque.</Message>
            )}
            <p>{e.derniere_sauvegarde ? `Dernière le ${dateHeure(e.derniere_sauvegarde.date)}` : "Aucune sauvegarde."}</p>
          </>
        )}
      </Chargement>
    </Tuile>
  );
}
