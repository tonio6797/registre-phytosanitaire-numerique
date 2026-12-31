import type { Parcelle } from "./api";
import { differeDuCasier, ECART_M2, lieuxDits, nomsCepages, numeros } from "./parcelles";

interface Critere {
  cle: string;
  libelle: string;
  /** Valeurs de la parcelle, chacune avec son nom à l'écran. */
  lire: (p: Parcelle) => [valeur: string, nom: string][];
}

const CRITERES: Critere[] = [
  {
    cle: "commune",
    libelle: "Commune",
    // « inconnue » et non « » : la valeur vide est celle de « Toutes ».
    lire: (p) => [[p.insee ?? "inconnue", p.commune ? `${p.commune}, ${p.insee}` : (p.insee ?? "Commune inconnue")]],
  },
  {
    cle: "lieu_dit",
    libelle: "Lieu-dit",
    // Il vient du casier viticole : une parcelle non rattachée n'en a pas.
    lire: (p) => {
      const lieux = lieuxDits(p);
      return lieux.length > 0 ? lieux.map((l) => [l, l]) : [["inconnu", "Lieu-dit non renseigné"]];
    },
  },
  { cle: "culture", libelle: "Culture", lire: (p) => [[p.culture, p.culture]] },
  {
    cle: "cepage",
    libelle: "Cépage",
    // Rien à filtrer tant que le casier viticole n'est pas repris.
    lire: (p) => (p.cepages.length > 0 ? nomsCepages(p).map((c) => [c, c]) : [["inconnu", "Cépage non renseigné"]]),
  },
  { cle: "bio", libelle: "Conduite", lire: (p) => [p.bio ? ["oui", "Agriculture biologique"] : ["non", "Non bio"]] },
  {
    cle: "origine",
    libelle: "Déclaration PAC",
    lire: (p) => [p.ilot ? ["pac", "Déclarée"] : ["main", "Hors déclaration"]],
  },
  {
    cle: "verifier",
    libelle: "À vérifier",
    lire: (p) => {
      const cas: [string, string][] = [];
      if (
        p.surface_m2 !== null &&
        p.surface_admissible_ares !== null &&
        Math.abs(p.surface_m2 - p.surface_admissible_ares * 100) > ECART_M2
      )
        cas.push(["ecart", "Surface différente de la PAC"]);
      if (differeDuCasier(p)) cas.push(["casier", "Surface différente du casier viticole"]);
      if (p.surface_saisie || p.corrections.length > 0) cas.push(["corrigee", "Corrigée à la main"]);
      if (!p.nom) cas.push(["sans-nom", "Sans nom"]);
      return cas;
    },
  },
];

export interface Choix {
  cle: string;
  libelle: string;
  options: { valeur: string; nom: string; nombre: number }[];
}

/** Les critères qui partagent ces parcelles. Un critère identique pour toutes ne sert à rien. */
export function choixUtiles(parcelles: Parcelle[]): Choix[] {
  return CRITERES.map(({ cle, libelle, lire }) => {
    const options = new Map<string, { valeur: string; nom: string; nombre: number }>();
    for (const p of parcelles) {
      for (const [valeur, nom] of lire(p)) {
        const option = options.get(valeur) ?? { valeur, nom, nombre: 0 };
        option.nombre++;
        options.set(valeur, option);
      }
    }
    const tries = [...options.values()].sort((a, b) => a.nom.localeCompare(b.nom, "fr"));
    return { cle, libelle, options: tries };
  }).filter((c) => c.options.some((o) => o.nombre < parcelles.length));
}

/**
 * Les choix qui restent possibles, comptés avec tous les autres filtres posés : choisir une commune
 * ne laisse que ses cultures. Le critère lui-même est ignoré, pour pouvoir changer d'avis.
 * Un choix déjà fait reste affiché, même à zéro.
 */
export function choixRestants(
  parcelles: Parcelle[],
  filtres: Filtres,
  membres?: Membres,
): (Choix & { total: number })[] {
  const enCours = actifs(parcelles, filtres);
  return choixUtiles(parcelles).map((choix) => {
    const { [choix.cle]: choisi, ...autres } = enCours;
    const restantes = filtrer(parcelles, autres, membres);
    const { lire } = CRITERES.find((c) => c.cle === choix.cle)!;
    const options = choix.options
      .map((o) => ({ ...o, nombre: restantes.filter((p) => lire(p).some(([v]) => v === o.valeur)).length }))
      .filter((o) => o.nombre > 0 || o.valeur === choisi);
    return { ...choix, options, total: restantes.length };
  });
}

/** « 25,5 » ares deviennent 2550 m², sans nombre flottant. Vide : null. Illisible : undefined. */
export function enM2(texte: string): number | null | undefined {
  const propre = texte.trim();
  if (!propre) return null;
  const lu = /^(\d{1,6})(?:[.,](\d{1,2}))?$/.exec(propre);
  return lu ? Number(lu[1]! + (lu[2] ?? "").padEnd(2, "0")) : undefined;
}

export type Filtres = Readonly<Record<string, string>>;

/** Parcelles des groupes choisis. Absent : tous les groupes, et les parcelles sans groupe. */
export type Membres = ReadonlySet<number> | undefined;

/** Sans les critères vides, ni ceux qui ne s'appliquent plus à ces parcelles. */
export function actifs(parcelles: Parcelle[], filtres: Filtres): Filtres {
  const utiles = new Map(choixUtiles(parcelles).map((c) => [c.cle, c]));
  return Object.fromEntries(
    Object.entries(filtres).filter(([cle, valeur]) => {
      if (cle === "texte") return valeur.trim() !== "";
      if (cle === "min" || cle === "max") return typeof enM2(valeur) === "number";
      return valeur !== "" && utiles.get(cle)?.options.some((o) => o.valeur === valeur);
    }),
  );
}

export const simple = (t: string) => t.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

export function filtrer(parcelles: Parcelle[], filtres: Filtres, membres?: Membres): Parcelle[] {
  const { texte = "", min = "", max = "", ...choisis } = actifs(parcelles, filtres);
  const mots = simple(texte).split(/\s+/).filter(Boolean);
  const [bas, haut] = [enM2(min) ?? null, enM2(max) ?? null];
  const criteres = CRITERES.filter((c) => choisis[c.cle] !== undefined);
  return parcelles.filter((p) => {
    if (membres && !membres.has(p.id)) return false;
    if ((bas !== null || haut !== null) && p.surface_m2 === null) return false;
    if (bas !== null && p.surface_m2! < bas) return false;
    if (haut !== null && p.surface_m2! > haut) return false;
    if (!criteres.every((c) => c.lire(p).some(([valeur]) => valeur === choisis[c.cle]))) return false;
    const lus = [p.libelle, numeros(p), p.insee, p.commune, ...nomsCepages(p), ...lieuxDits(p)];
    const contenu = simple(lus.filter(Boolean).join(" "));
    return mots.every((mot) => contenu.includes(mot));
  });
}
