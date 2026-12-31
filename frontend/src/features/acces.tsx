import { useQueryClient } from "@tanstack/react-query";
import { Champ, Formulaire } from "../components/Formulaire";
import { Message } from "../components/Message";
import { Page } from "../components/Page";
import { api, ErreurApi, lireSession } from "../lib/api";

function useEntrer() {
  const cache = useQueryClient();
  return async (chemin: string, corps: Record<string, string>) => {
    await api("POST", chemin, corps);
    const session = await lireSession();
    if (!session) {
      throw new ErreurApi(
        "Votre navigateur n'a pas gardé la session. Autorisez les cookies pour cette adresse, ou " +
          "utilisez l'adresse qui commence par https:// si vous en avez une.",
        0,
      );
    }
    cache.setQueryData(["demarrage"], { a_initialiser: false, delai_depasse: true });
    cache.setQueryData(["session"], session);
  };
}

function AlerteSansHttps() {
  if (window.isSecureContext) return null;
  return (
    <Message niveau="information">
      Cette adresse n'est pas chiffrée. Elle convient chez vous, sur votre réseau, jamais depuis
      Internet.
    </Message>
  );
}

export function Connexion() {
  const entrer = useEntrer();
  return (
    <Page titre="Se connecter">
      <AlerteSansHttps />
      <Formulaire
        action="Se connecter"
        enCours="Connexion…"
        envoyer={(v) =>
          entrer("/session", {
            identifiant: v("identifiant"),
            mot_de_passe: v("mot_de_passe"),
          })
        }
      >
        <Champ nom="identifiant" libelle="Identifiant" autoComplete="username" />
        <Champ
          nom="mot_de_passe"
          libelle="Mot de passe"
          type="password"
          autoComplete="current-password"
        />
      </Formulaire>
      <p className="aide">
        Mot de passe oublié ? L'exploitant peut en définir un nouveau dans Réglages, « Comptes ».
      </p>
    </Page>
  );
}

export function Initialisation({ delaiDepasse }: { delaiDepasse: boolean }) {
  const entrer = useEntrer();
  if (delaiDepasse) {
    return (
      <Page titre="Première installation">
        <Message niveau="avertissement">
          Le délai de 15 minutes pour créer le premier compte est dépassé. Redémarrez l'application
          depuis votre NAS, puis rechargez cette page.
        </Message>
      </Page>
    );
  }
  return (
    <Page titre="Première installation">
      <AlerteSansHttps />
      <p>
        Créez le compte de l'exploitant. Il gérera ensuite les autres comptes, les établissements et
        les sauvegardes.
      </p>
      <p>
        <strong>Créez ce compte dans les 15 minutes après le démarrage de l'application.</strong> La suite se fait à
        votre rythme.
      </p>
      <Formulaire
        action="Créer le compte exploitant"
        enCours="Création…"
        envoyer={(v) =>
          entrer("/initialisation", {
            identifiant: v("identifiant"),
            nom: v("nom"),
            mot_de_passe: v("mot_de_passe"),
          })
        }
      >
        <Champ nom="nom" libelle="Nom et prénom" autoComplete="name" />
        <Champ
          nom="identifiant"
          libelle="Identifiant"
          aide="Pour vous connecter. Par exemple votre prénom, sans accent."
          autoComplete="username"
        />
        <Champ
          nom="mot_de_passe"
          libelle="Mot de passe"
          aide="12 caractères au moins. Une phrase facile à retenir convient bien."
          type="password"
          autoComplete="new-password"
        />
      </Formulaire>
    </Page>
  );
}
