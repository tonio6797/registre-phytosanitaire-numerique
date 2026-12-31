import type { Stade } from "./api";

/** Étapes montrées à l'écran. Chacune est un stade principal de l'échelle BBCH. */
export const ETAPES = [
  { chiffre: "0", nom: "Repos et bourgeons" },
  { chiffre: "1", nom: "Feuilles" },
  { chiffre: "5", nom: "Grappes" },
  { chiffre: "6", nom: "Floraison" },
  { chiffre: "7", nom: "Fruits" },
  { chiffre: "8", nom: "Maturation" },
  { chiffre: "9", nom: "Fin de saison" },
];

/** Stades dessinés, avec un nom court. Le libellé officiel s'affiche une fois choisi. */
export const DESSINES: Record<string, string> = {
  "00": "Repos",
  "03": "Bourgeon gonflé",
  "05": "Bourre",
  "08": "Pointe verte",
  "11": "1 feuille",
  "13": "3 feuilles",
  "15": "5 feuilles",
  "53": "Grappes visibles",
  "55": "Boutons groupés",
  "57": "Boutons séparés",
  "61": "Début floraison",
  "65": "Mi-floraison",
  "69": "Fin floraison",
  "71": "Nouaison",
  "75": "Petit pois",
  "77": "Baies serrées",
  "81": "Début maturation",
  "85": "Véraison",
  "89": "Raisin mûr",
  "93": "Chute des feuilles",
};

/** « 65 » et « Stade 6 » sont tous deux de l'étape 6. */
export function etapeDe(code: string | null): string | null {
  if (!code) return null;
  return code.startsWith("Stade ") ? code.slice(6) : code[0]!;
}

/** « 65, mi-floraison : 50% des capuchons floraux sont tombés ». */
export function libelleStade(code: string, stades: Stade[]): string {
  const trouve = stades.find((s) => s.code === code);
  return trouve ? `${code}, ${trouve.libelle}` : code;
}
