import { useIsFetching } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router";
import { Page } from "../components/Page";
import { Rubrique } from "../components/Rubrique";
import type { Compte } from "../lib/api";
import { APropos } from "./apropos";
import { Comptes } from "./comptes";
import { Etablissements } from "./etablissements";
import { DonneesOfficielles, Sauvegardes } from "./etat";

/** Vrai aussi dans les fiches ouvertes depuis Réglages : le menu doit dire où l'on est. */
export const dansReglages = (chemin: string) => /^\/(reglages|demarrer|etablissements|comptes)(\/|$)/.test(chemin);

/** Ce qu'on règle de temps en temps, réuni sur une page (ADM-7). */
export function Reglages({ compte, libre }: { compte: Compte; libre: boolean }) {
  const exploitant = compte.role === "exploitant";
  const rubriques = [
    { id: "etablissements", titre: "Établissements", contenu: <Etablissements modifiable={exploitant} /> },
    ...(exploitant
      ? [
          { id: "comptes", titre: "Comptes", contenu: <Comptes libre={libre} /> },
          { id: "sauvegardes", titre: "Sauvegardes", contenu: <Sauvegardes /> },
          { id: "donnees", titre: "Données officielles", contenu: <DonneesOfficielles /> },
        ]
      : []),
    { id: "a-propos", titre: "À propos", contenu: <APropos /> },
  ];
  useAncre();
  return (
    <Page titre="Réglages" large>
      {exploitant && (
        <p>
          Besoin d'aide pour tout mettre en place ? <Link to="/demarrer">Configuration pas à pas</Link>
        </p>
      )}
      <div className={exploitant ? "reglages" : undefined}>
        {exploitant && (
          <nav className="sommaire" aria-label="Rubriques des réglages">
            {rubriques.map((r) => (
              <Link key={r.id} to={`#${r.id}`}>
                {r.titre}
              </Link>
            ))}
          </nav>
        )}
        <div className="rubriques">
          {rubriques.map((r) => (
            <Rubrique key={r.id} id={r.id} titre={r.titre}>
              {r.contenu}
            </Rubrique>
          ))}
        </div>
      </div>
    </Page>
  );
}

/** Va à la rubrique de l'adresse, et s'y recale une fois les rubriques du dessus chargées. */
function useAncre() {
  const { hash, key } = useLocation();
  const charge = useIsFetching() === 0;
  const calee = useRef("");
  useEffect(() => {
    const rubrique = hash ? document.getElementById(hash.slice(1)) : null;
    if (!rubrique || calee.current === key) return;
    rubrique.scrollIntoView();
    rubrique.querySelector("h2")?.focus({ preventScroll: true });
    if (charge) calee.current = key;
  }, [hash, key, charge]);
}
