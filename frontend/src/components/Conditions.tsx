import type { ConditionEmploi } from "../lib/api";
import { Points } from "./Points";

/** Catégories d'E-Phy, dans l'ordre d'affichage (PRO-7). */
export const PERSONNES = [
  ["Protection de l'opérateur", "Pendant le traitement"],
  ["Protection du travailleur", "En revenant dans la parcelle"],
  ["Autres mesures de protection", "Autres mesures"],
  ["Conditions d'emploi du matériel utilisé", "Matériel"],
  ["Utilisation", "Utilisation"],
  ["Résistances", "Résistances"],
] as const;
export const MILIEUX = [
  ["Riverains", "Riverains"],
  ["Environnement faune", "Faune et milieux aquatiques"],
  ["Environnement flore", "Flore"],
  ["Environnement milieu", "Eau et sol"],
] as const;

type Groupe = typeof PERSONNES | typeof MILIEUX;

export function Conditions({ groupe, conditions }: { groupe: Groupe; conditions: ConditionEmploi[] }) {
  return groupe.map(([categorie, nom]) => {
    // E-Phy met une liste entière dans une phrase, avec une puce par étape.
    const textes = conditions
      .filter((c) => c.categorie === categorie)
      .flatMap((c) => c.texte.split("●"))
      .map((t) => t.trim())
      .filter(Boolean);
    return (
      textes.length > 0 && (
        <div key={categorie} className="donnee">
          <dt>{nom}</dt>
          <dd className="phrases">
            <Points liste={[...new Set(textes)]} />
          </dd>
        </div>
      )
    );
  });
}

/** Replié : ces consignes sont longues. */
export function ConditionsRepliees({ titre, ...reste }: { titre: string; groupe: Groupe; conditions: ConditionEmploi[] }) {
  if (!reste.groupe.some(([categorie]) => reste.conditions.some((c) => c.categorie === categorie))) return null;
  return (
    <details className="repli">
      <summary>{titre}</summary>
      <dl className="donnees">
        <Conditions {...reste} />
      </dl>
    </details>
  );
}
