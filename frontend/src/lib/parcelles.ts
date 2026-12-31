import type { Parcelle } from "./api";
import { ares } from "./format";

const ordre = new Intl.Collator("fr", { numeric: true, sensitivity: "base" });

export function trier<T extends { libelle: string }>(liste: T[]): T[] {
  return [...liste].sort((a, b) => ordre.compare(a.libelle, b.libelle));
}

/** « 4 parcelles, 382,00 a ». Les mètres carrés sont entiers : la somme est exacte. */
export function bilan(parcelles: { surface_m2: number | null }[]): string {
  const total = parcelles.reduce((somme, p) => somme + (p.surface_m2 ?? 0), 0);
  const nombre = parcelles.length;
  return `${nombre} parcelle${nombre > 1 ? "s" : ""}, ${ares(total)}`;
}

export function numeros(p: { ilot: string | null; numero: string | null }): string {
  return p.ilot ? `Îlot ${p.ilot}, parcelle ${p.numero}` : "Hors déclaration PAC";
}

/** Court, pour la carte : le nom, sinon « 12-1 ». */
export function etiquette(p: { nom: string | null; ilot: string | null; numero: string | null }): string {
  return p.nom ?? `${p.ilot}-${p.numero}`;
}

/** Ajoute tout le lot, ou le retire s'il est déjà entièrement choisi. */
export function basculer<T>(selection: ReadonlySet<T>, lot: T[]): Set<T> {
  const suivante = new Set(selection);
  const complet = lot.every((x) => selection.has(x));
  for (const x of lot) {
    if (complet) suivante.delete(x);
    else suivante.add(x);
  }
  return suivante;
}

/** Chaque cépage une fois, dans l'ordre du casier viticole. */
export const nomsCepages = (p: { cepages: { cepage: string }[] }) => [...new Set(p.cepages.map((c) => c.cepage))];

/** Lieux-dits des plantations rattachées. Une parcelle peut en couvrir plusieurs. */
export const lieuxDits = (p: { cepages: { lieu_dit: string | null }[] }) => [
  ...new Set(p.cepages.flatMap((c) => c.lieu_dit ?? [])),
];

/** Plus d'un are d'écart avec la surface de la PAC, comme à l'import, ou avec celle du casier. */
export const ECART_M2 = 100;

type Mesuree = Pick<Parcelle, "surface_m2" | "surface_cvi_m2">;

/**
 * PAR-16 : plus d'un are, ou plus de 5 % sur une petite parcelle. Sans total au casier, rien à comparer.
 * Les 5 % sont notre choix, pas une règle.
 */
export const differeDuCasier = (p: Mesuree): boolean =>
  p.surface_cvi_m2 !== null &&
  (p.surface_m2 === null ||
    Math.abs(p.surface_cvi_m2 - p.surface_m2) > Math.min(ECART_M2, p.surface_m2 / 20));

/** « Beaune - Les Essais ». Le lieu-dit vient du casier viticole : il peut manquer. */
export const situer = (p: Pick<Parcelle, "commune" | "insee" | "cepages">): string =>
  [p.commune ?? (p.insee && `Commune ${p.insee}`), lieuxDits(p).join(", ")].filter(Boolean).join(" - ");
