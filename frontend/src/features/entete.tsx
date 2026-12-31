import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { Deroulant } from "../components/Deroulant";
import { Message } from "../components/Message";
import { api, ErreurApi, type Compte } from "../lib/api";
import { oublierSession } from "../lib/deconnexion";
import { ROLES } from "../lib/libelles";
import { choisirTheme, themeChoisi, type Theme } from "../lib/theme";

const RAYONS = "M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1";
const THEMES: { cle: Theme; nom: string; aide?: string; dessin: React.ReactNode }[] = [
  {
    cle: "clair",
    nom: "Clair",
    aide: "Conseillé en plein soleil",
    dessin: (
      <>
        <circle cx="12" cy="12" r="4" />
        <path d={RAYONS} />
      </>
    ),
  },
  { cle: "sombre", nom: "Sombre", dessin: <path d="M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z" /> },
  {
    cle: "appareil",
    nom: "Comme l'appareil",
    dessin: (
      <>
        <circle cx="12" cy="12" r="9" />
        <path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor" />
      </>
    ),
  },
];

const Icone = ({ children }: { children: React.ReactNode }) => (
  <svg className="icone" viewBox="0 0 24 24" aria-hidden="true">
    {children}
  </svg>
);

/** Choix gardé sur l'appareil, pas dans le compte (ADM-10). */
export function MenuTheme() {
  const [theme, setTheme] = useState(themeChoisi);
  const actuel = THEMES.find((t) => t.cle === theme)!;
  return (
    <Deroulant nom={`Thème : ${actuel.nom.toLowerCase()}`} bouton={<Icone>{actuel.dessin}</Icone>}>
      {(fermer) =>
        THEMES.map((t) => (
          <button
            key={t.cle}
            type="button"
            aria-pressed={t.cle === theme}
            onClick={() => {
              choisirTheme(t.cle);
              setTheme(t.cle);
              fermer();
            }}
          >
            <Icone>{t.dessin}</Icone>
            <span>
              {t.nom}
              {t.aide && <span className="aide">{t.aide}</span>}
            </span>
            {t.cle === theme && <span aria-hidden="true">✓</span>}
          </button>
        ))
      }
    </Deroulant>
  );
}

export function MenuCompte({ compte, libre }: { compte: Compte; libre: boolean }) {
  const cache = useQueryClient();
  const naviguer = useNavigate();
  const [erreur, setErreur] = useState("");

  async function deconnecter() {
    setErreur("");
    try {
      await api("DELETE", "/session");
    } catch (e) {
      if (!(e instanceof ErreurApi && e.statut === 401)) {
        setErreur((e as Error).message);
        return;
      }
    }
    oublierSession(cache);
    await naviguer("/");
  }

  return (
    <Deroulant bouton={<span className="compte-nom">{compte.nom}</span>}>
      {(fermer) => (
        <>
          <p className="aide">
            {ROLES[compte.role].nom}, identifiant <span className="mono">{compte.identifiant}</span>
          </p>
          {erreur && <Message niveau="erreur">{erreur}</Message>}
          <Link to="/mon-compte" onClick={fermer}>
            Mon compte
          </Link>
          {libre ? (
            <p className="aide">Authentification désactivée.</p>
          ) : (
            <button type="button" onClick={() => void deconnecter()}>
              Se déconnecter
            </button>
          )}
        </>
      )}
    </Deroulant>
  );
}
