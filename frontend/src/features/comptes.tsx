import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";
import { Case, Champ, Choix, Formulaire } from "../components/Formulaire";
import { Chargement } from "../components/Chargement";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, ErreurApi, type Compte } from "../lib/api";
import { ROLES } from "../lib/libelles";

const AIDE_MOT_DE_PASSE = "12 caractères au moins. Une phrase facile à retenir convient bien.";
const RETOUR = { vers: "/reglages#comptes", nom: "Réglages" };

export const useComptes = () =>
  useQuery({ queryKey: ["comptes"], queryFn: () => api<Compte[]>("GET", "/comptes") });

export function Comptes({ libre }: { libre: boolean }) {
  return (
    <>
      {libre && (
        <Message niveau="avertissement">
          L'authentification est désactivée : chacun entre avec le compte de l'exploitant, et les traitements sont
          enregistrés à son nom. Avant de la remettre, donnez un mot de passe à ce compte : « Modifier », puis « Mot de
          passe oublié ».
        </Message>
      )}
      <Chargement requete={useComptes()}>
        {(liste) => (
          <ul className="fiches">
            {liste.map((c) => (
              <li key={c.id}>
                <div>
                  <strong className="fiche-titre">{c.nom}</strong>
                  <span>
                    {ROLES[c.role].nom}
                    {!c.actif && ", désactivé"}
                  </span>
                </div>
                <span className="mono">{c.identifiant}</span>
                <Link className="bouton" to={`/comptes/${c.id}`} aria-label={`Modifier ${c.nom}`}>
                  Modifier
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Chargement>
      <Link className="bouton" to="/comptes/nouveau">
        Ajouter un compte
      </Link>
    </>
  );
}

export function NouveauCompte() {
  const naviguer = useNavigate();
  return (
    <Page titre="Ajouter un compte" retour={RETOUR}>
      <FormulaireCompte apres={() => naviguer(RETOUR.vers)} />
    </Page>
  );
}

export function FormulaireCompte({ apres }: { apres: () => void | Promise<void> }) {
  const cache = useQueryClient();
  return (
    <Formulaire
      action="Créer le compte"
      enCours="Création…"
      envoyer={async (v) => {
        await api("POST", "/comptes", {
          nom: v("nom"),
          identifiant: v("identifiant"),
          role: v("role"),
          mot_de_passe: v("mot_de_passe"),
        });
        await cache.invalidateQueries({ queryKey: ["comptes"] });
        await apres();
      }}
    >
      <Champ nom="nom" libelle="Nom et prénom" />
      <Champ
        nom="identifiant"
        libelle="Identifiant"
        aide="Pour se connecter. Lettres sans accent, chiffres, point ou tiret."
      />
      <Choix nom="role" libelle="Rôle" options={ROLES} valeur="operateur" />
      <Champ
        nom="mot_de_passe"
        libelle="Mot de passe provisoire"
        aide={`${AIDE_MOT_DE_PASSE} La personne pourra le changer.`}
        type="password"
        autoComplete="new-password"
      />
    </Formulaire>
  );
}

export function FicheCompte() {
  const { id } = useParams();
  const cache = useQueryClient();
  const naviguer = useNavigate();
  return (
    <Page titre="Modifier le compte" retour={RETOUR}>
      <Chargement requete={useComptes()}>
        {(liste) => {
          const compte = liste.find((c) => String(c.id) === id);
          if (!compte) return <Message niveau="erreur">Ce compte n'existe pas.</Message>;
          return (
            <>
              <p>
                Identifiant : <span className="mono">{compte.identifiant}</span>
              </p>
              <Formulaire
                action="Enregistrer le compte"
                envoyer={async (v) => {
                  await api("PUT", `/comptes/${compte.id}`, {
                    nom: v("nom"),
                    role: v("role"),
                    actif: v("actif") === "on",
                  });
                  await cache.invalidateQueries({ queryKey: ["comptes"] });
                  await cache.invalidateQueries({ queryKey: ["session"] });
                  await naviguer(RETOUR.vers);
                }}
              >
                <Champ nom="nom" libelle="Nom et prénom" valeur={compte.nom} />
                <Choix nom="role" libelle="Rôle" options={ROLES} valeur={compte.role} />
                <Case
                  nom="actif"
                  libelle="Compte actif"
                  aide="Décochez pour couper l'accès tout de suite. Le nom reste dans l'historique."
                  coche={compte.actif}
                />
              </Formulaire>
              <details className="repli">
                <summary>Mot de passe oublié</summary>
                <Formulaire
                  action="Changer le mot de passe"
                  succes="Le mot de passe est changé. La personne doit se reconnecter."
                  envoyer={(v) =>
                    api("PUT", `/comptes/${compte.id}/mot-de-passe`, {
                      mot_de_passe: v("mot_de_passe"),
                    })
                  }
                >
                  <Champ
                    nom="mot_de_passe"
                    libelle="Nouveau mot de passe"
                    aide={AIDE_MOT_DE_PASSE}
                    type="password"
                    autoComplete="new-password"
                  />
                </Formulaire>
              </details>
            </>
          );
        }}
      </Chargement>
    </Page>
  );
}

/** Ouvert depuis le menu à son nom, pour tous les rôles (ADM-10). */
export function MonCompte({ compte, libre }: { compte: Compte; libre: boolean }) {
  const cache = useQueryClient();
  return (
    <Page titre="Mon compte">
      <p>
        {ROLES[compte.role].nom}, identifiant <span className="mono">{compte.identifiant}</span>
      </p>
      <Formulaire
        action="Enregistrer mon nom"
        succes="Votre nom est enregistré."
        envoyer={async (v) => {
          await api("PUT", "/session/nom", { nom: v("nom") });
          await Promise.all(["session", "comptes"].map((cle) => cache.invalidateQueries({ queryKey: [cle] })));
        }}
      >
        <Champ
          nom="nom"
          libelle="Nom et prénom"
          aide="Les traitements déjà enregistrés gardent le nom d'alors."
          valeur={compte.nom}
          autoComplete="name"
        />
      </Formulaire>
      {!libre && <MotDePasse />}
    </Page>
  );
}

function MotDePasse() {
  return (
    <>
      <h2>Mot de passe</h2>
      <Formulaire
        action="Changer mon mot de passe"
        succes="Votre mot de passe est changé. Vos autres appareils sont déconnectés."
        envoyer={async (v) => {
          if (v("nouveau") !== v("confirmation")) {
            throw new ErreurApi("Les deux saisies diffèrent.", 422, "confirmation");
          }
          await api("PUT", "/session/mot-de-passe", { ancien: v("ancien"), nouveau: v("nouveau") });
        }}
      >
        <Champ
          nom="ancien"
          libelle="Mot de passe actuel"
          type="password"
          autoComplete="current-password"
        />
        <Champ
          nom="nouveau"
          libelle="Nouveau mot de passe"
          aide={AIDE_MOT_DE_PASSE}
          type="password"
          autoComplete="new-password"
        />
        <Champ
          nom="confirmation"
          libelle="Confirmez le nouveau mot de passe"
          type="password"
          autoComplete="new-password"
        />
      </Formulaire>
    </>
  );
}
