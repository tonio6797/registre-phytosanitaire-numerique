import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { Case, Champ, Choix, Formulaire } from "../components/Formulaire";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { RechercheEntreprise } from "../components/RechercheEntreprise";
import { Page } from "../components/Page";
import { Suppression } from "../components/Suppression";
import { api, type Coordonnees, type Entreprise, type Etablissement } from "../lib/api";
import { adresse, siret } from "../lib/format";
import { TYPES } from "../lib/libelles";
import { reporter } from "../lib/recherche";

const RETOUR = "/reglages#etablissements";
const COORDONNEES = [
  "adresse",
  "code_postal",
  "commune",
  "siege",
  "forme_juridique",
  "capital",
  "numero_tva",
  "code_naf",
  "ville_rcs",
  "telephone",
  "courriel",
] as const satisfies readonly (keyof Coordonnees)[];

export const useEtablissements = () =>
  useQuery({
    queryKey: ["etablissements"],
    queryFn: () => api<Etablissement[]>("GET", "/etablissements"),
  });

export function Etablissements({ modifiable }: { modifiable: boolean }) {
  const requete = useEtablissements();
  return (
    <>
      <Chargement requete={requete}>
        {(liste) =>
          liste.length === 0 ? (
            <p className="vide">
              Aucun établissement.{" "}
              {modifiable
                ? "Ajoutez d'abord votre exploitation : son SIRET identifie le registre."
                : "L'exploitant doit d'abord ajouter son exploitation."}
            </p>
          ) : (
            <ul className="fiches">
              {liste.map((e) => (
                <li key={e.id}>
                  <Contenu etablissement={e} modifiable={modifiable} />
                </li>
              ))}
            </ul>
          )
        }
      </Chargement>
      {modifiable && (
        <Link className="bouton" to="/etablissements/nouveau">
          Ajouter un établissement
        </Link>
      )}
    </>
  );
}

function Contenu({ etablissement: e, modifiable }: { etablissement: Etablissement; modifiable: boolean }) {
  return (
    <>
      <div>
        <strong className="fiche-titre">{e.nom}</strong>
        <span>
          {TYPES[e.type].nom}
          {!e.actif && ", archivé"}
        </span>
        {adresse(e) && <span className="fiche-adresse">{adresse(e)}</span>}
      </div>
      <span className="mono">
        <span className="aide">SIRET</span> {siret(e.siret)}
      </span>
      {modifiable && (
        <Link className="bouton" to={`/etablissements/${e.id}`} aria-label={`Modifier ${e.nom}`}>
          Modifier
        </Link>
      )}
    </>
  );
}

export function FicheEtablissement() {
  const { id } = useParams();
  const naviguer = useNavigate();
  const requete = useEtablissements();
  const titre = id ? "Modifier l'établissement" : "Ajouter un établissement";
  return (
    <Page titre={titre} retour={{ vers: RETOUR, nom: "Réglages" }}>
      <Chargement requete={requete}>
        {(liste) => {
          const existant = liste.find((e) => String(e.id) === id);
          if (id && !existant) {
            return <Message niveau="erreur">Cet établissement n'existe pas.</Message>;
          }
          const parDefaut = liste.some((e) => e.type === "exploitation")
            ? "prestataire"
            : "exploitation";
          return (
            <>
              <FormulaireEtablissement existant={existant} typeParDefaut={parDefaut} apres={() => naviguer(RETOUR)} />
              {existant && <Supprimer etablissement={existant} />}
            </>
          );
        }}
      </Chargement>
    </Page>
  );
}

/** Seulement pour une erreur : le serveur refuse si le registre cite l'établissement (ADM-8). */
function Supprimer({ etablissement: e }: { etablissement: Etablissement }) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  return (
    <Suppression
      objet="l'établissement"
      question={
        `Supprimer « ${e.nom} » définitivement ?` +
        (e.type === "exploitation"
          ? " Ses parcelles, ses groupes, ses cépages et ses dates de vendange seront supprimés aussi."
          : "") +
        " Faites-le seulement s'il a été créé par erreur." +
        (e.actif ? " S'il ne vous sert plus, décochez plutôt « Établissement utilisé »." : "")
      }
      supprimer={async () => {
        await api("DELETE", `/etablissements/${e.id}`);
        await naviguer(RETOUR);
        await cache.invalidateQueries();
      }}
    />
  );
}

interface FormulaireProps {
  existant?: Etablissement;
  typeParDefaut?: string;
  /** Imposé par la configuration pas à pas, qui ne montre alors que l'essentiel (ADM-9). */
  type?: "exploitation" | "prestataire";
  action?: string;
  apres: () => void | Promise<void>;
}

export function FormulaireEtablissement({
  existant,
  typeParDefaut = "exploitation",
  type,
  action = "Enregistrer l'établissement",
  apres,
}: FormulaireProps) {
  const cache = useQueryClient();
  const recherche = useRef<HTMLDivElement>(null);

  function remplir(entreprise: Entreprise) {
    const champs = recherche.current?.closest("form")?.elements;
    const saisi = champs?.namedItem("siret");
    const avant = saisi instanceof HTMLInputElement ? saisi.value : "";
    for (const [nom, valeur] of Object.entries(reporter(entreprise, avant))) {
      const champ = champs?.namedItem(nom);
      if (champ instanceof HTMLInputElement) champ.value = nom === "siret" ? siret(valeur) : valeur;
    }
  }

  return (
    <Formulaire
      action={action}
      envoyer={async (v) => {
        const corps = {
          siret: v("siret"),
          nom: v("nom"),
          type: type ?? v("type"),
          pacage: v("pacage") || null,
          ...Object.fromEntries(COORDONNEES.map((nom) => [nom, v(nom) || null])),
          actif: existant && !type ? v("actif") === "on" : true,
        };
        if (existant) await api("PUT", `/etablissements/${existant.id}`, corps);
        else await api("POST", "/etablissements", corps);
        await cache.invalidateQueries({ queryKey: ["etablissements"] });
        await apres();
      }}
    >
      <div ref={recherche}>
        <RechercheEntreprise choisir={remplir} />
      </div>
      {!type && (
        <Choix
          nom="type"
          libelle="Type d'établissement"
          options={TYPES}
          valeur={existant?.type ?? typeParDefaut}
        />
      )}
      <Champ nom="nom" libelle="Nom" valeur={existant?.nom} autoComplete="organization" />
      <Champ
        nom="siret"
        libelle="SIRET"
        aide="14 chiffres. Les espaces sont acceptés."
        valeur={existant && siret(existant.siret)}
        chiffres
      />
      {type !== "prestataire" && (
        <Champ
          nom="pacage"
          libelle="Numéro PACAGE (facultatif)"
          aide="9 chiffres, sur votre déclaration PAC. Ce numéro est demandé en cas d'enquête statistique."
          valeur={existant?.pacage}
          chiffres
        />
      )}
      {type === "prestataire" ? (
        <details className="repli">
          <summary>Coordonnées et mentions légales (facultatif)</summary>
          <div className="formulaire">
            <Mentions existant={existant} />
          </div>
        </details>
      ) : (
        <Mentions existant={existant} />
      )}
      {existant && !type && (
        <Case
          nom="actif"
          libelle="Établissement utilisé"
          aide="Décochez pour l'archiver. Il restera dans le registre, sans être proposé à la saisie."
          coche={existant.actif}
        />
      )}
    </Formulaire>
  );
}

function Mentions({ existant }: { existant?: Etablissement }) {
  return (
    <>
      <h2>Coordonnées</h2>
      <p className="aide">
        Tout est facultatif. Ces informations sont prévues pour l'en-tête des rapports PDF.
      </p>
      <Champ nom="adresse" libelle="Adresse" valeur={existant?.adresse} />
      <Champ nom="code_postal" libelle="Code postal" valeur={existant?.code_postal} chiffres />
      <Champ nom="commune" libelle="Ville" valeur={existant?.commune} />
      <Champ nom="telephone" libelle="Téléphone" type="tel" valeur={existant?.telephone} />
      <Champ nom="courriel" libelle="Courriel" type="email" valeur={existant?.courriel} />
      <h2>Mentions légales</h2>
      <p className="aide">Le SIREN est repris du SIRET : ce sont ses 9 premiers chiffres.</p>
      <Champ
        nom="forme_juridique"
        libelle="Forme juridique"
        aide="EARL, SCEA, GAEC, entrepreneur individuel…"
        valeur={existant?.forme_juridique}
      />
      <Champ
        nom="capital"
        libelle="Capital social"
        aide="Pour une société, avec la devise : 7 500 €. L'annuaire ne le fournit pas."
        valeur={existant?.capital}
      />
      <Champ
        nom="siege"
        libelle="Siège social"
        aide="Seulement s'il est à une autre adresse."
        valeur={existant?.siege}
      />
      <Champ
        nom="ville_rcs"
        libelle="Ville du RCS"
        aide="Ville du greffe où l'entreprise est immatriculée, sur votre Kbis. L'annuaire ne la fournit pas."
        valeur={existant?.ville_rcs}
      />
      <Champ
        nom="numero_tva"
        libelle="Numéro de TVA"
        aide="La recherche le calcule d'après le SIREN. Effacez-le si l'entreprise n'en a pas."
        valeur={existant?.numero_tva}
      />
      <Champ
        nom="code_naf"
        libelle="Code NAF (APE)"
        aide="La recherche donne le nouveau code, valable à partir du 1er janvier 2027."
        valeur={existant?.code_naf}
      />
    </>
  );
}
