import { expect, test } from "vitest";
import type { Parcelle } from "./api";
import { ares } from "./format";
import { actifs, choixRestants, choixUtiles, enM2, filtrer } from "./filtres";
import { basculer, bilan, differeDuCasier, situer, trier } from "./parcelles";

test("les surfaces restent exactes", () => {
  expect(ares(812)).toBe("8,12\u00a0a");
  expect(ares(1_123_401)).toBe("11\u00a0234,01\u00a0a");
  expect(bilan([{ surface_m2: 1000 }, { surface_m2: 2000 }, { surface_m2: null }])).toBe(
    "3 parcelles, 30,00\u00a0a",
  );
});

test("PAR-9 : un groupe se choisit et se retire d'un geste", () => {
  expect([...basculer(new Set([1, 5]), [1, 2])]).toEqual([1, 5, 2]);
  expect([...basculer(new Set([1, 2, 5]), [1, 2])]).toEqual([5]);
});

const parcelle = (valeurs: Partial<Parcelle>): Parcelle => ({
  id: 1, nom: "Clos", libelle: "Clos", campagne: "2026", ilot: "1", numero: "1", insee: "21054", commune: "Beaune",
  culture: "Raisin de cuve", precision: "001", bio: true, corrections: [], cepages: [], surface_m2: 2500, surface_cvi_m2: null, surface_saisie: false,
  surface_admissible_ares: 25, surface_contour_m2: 2500, contour: null, longitude: null, latitude: null, retiree: false, ...valeurs,
});

test("PAR-14 : une parcelle répond à chacun de ses cépages", () => {
  const plante = (cepage: string) => ({ cepage, surface_m2: 100, annee: null, lieu_dit: null });
  const liste = [
    parcelle({ id: 1, cepages: [plante("Pinot noir N"), plante("Chardonnay B"), plante("Pinot noir N")] }),
    parcelle({ id: 2, cepages: [plante("Pinot noir N")] }),
    parcelle({ id: 3 }),
  ];
  const ids = (f: Record<string, string>) => filtrer(liste, f).map((p) => p.id);
  expect(ids({ cepage: "Pinot noir N" })).toEqual([1, 2]);
  expect(ids({ cepage: "Chardonnay B" })).toEqual([1]);
  expect(ids({ cepage: "inconnu" })).toEqual([3]);
  expect(ids({ texte: "chardo" })).toEqual([1]);
  const cepage = choixUtiles(liste).find((c) => c.cle === "cepage")!;
  expect(cepage.options.map((o) => [o.nom, o.nombre])).toEqual([
    ["Cépage non renseigné", 1], ["Chardonnay B", 1], ["Pinot noir N", 2],
  ]);
  expect(choixUtiles([parcelle({ id: 3 }), parcelle({ id: 4 })]).some((c) => c.cle === "cepage")).toBe(false);
});

test("PAR-14 : une parcelle répond à chacun de ses lieux-dits", () => {
  const plante = (lieu_dit: string | null) => ({ cepage: "Pinot noir N", surface_m2: 100, annee: null, lieu_dit });
  const liste = [
    parcelle({ id: 1, cepages: [plante("Les Essais"), plante("Clos du Test"), plante("Les Essais")] }),
    parcelle({ id: 2, commune: "Pommard", insee: "21492", cepages: [plante("Les Essais"), plante(null)] }),
    parcelle({ id: 3, cepages: [plante(null)] }),
    parcelle({ id: 4 }),
  ];
  const ids = (f: Record<string, string>) => filtrer(liste, f).map((p) => p.id);
  expect(ids({ lieu_dit: "Les Essais" })).toEqual([1, 2]);
  expect(ids({ lieu_dit: "Clos du Test" })).toEqual([1]);
  expect(ids({ lieu_dit: "inconnu" })).toEqual([3, 4]);
  // Un même nom dans deux communes : la commune les sépare.
  expect(ids({ lieu_dit: "Les Essais", commune: "21492" })).toEqual([2]);
  expect(ids({ texte: "clos test" })).toEqual([1]);
  expect(choixUtiles(liste).find((c) => c.cle === "lieu_dit")!.options.map((o) => [o.nom, o.nombre])).toEqual([
    ["Clos du Test", 1], ["Les Essais", 2], ["Lieu-dit non renseigné", 2],
  ]);
  expect(choixUtiles([parcelle({ id: 3 }), parcelle({ id: 4 })]).some((c) => c.cle === "lieu_dit")).toBe(false);
});

test("tri naturel", () => {
  const liste = ["Îlot 10", "Îlot 2", "Clos Été"].map((libelle) => ({ libelle }));
  expect(trier(liste).map((x) => x.libelle)).toEqual(["Clos Été", "Îlot 2", "Îlot 10"]);
});

test("PAR-11 : chaque donnée de l'import filtre, et les filtres se cumulent", () => {
  const liste = [
    parcelle({ id: 1 }),
    parcelle({ id: 2, insee: "2A004", commune: null, bio: false }),
    parcelle({ id: 3, culture: "Vigne sans production", surface_m2: 2601 }),
    parcelle({ id: 4, nom: null, libelle: "Été", surface_m2: null, corrections: ["bio"], ilot: null }),
  ];
  const ids = (f: Record<string, string>) => filtrer(liste, f).map((p) => p.id);
  expect(ids({ commune: "2A004" })).toEqual([2]);
  expect(ids({ culture: "Vigne sans production" })).toEqual([3]);
  expect(ids({ bio: "non" })).toEqual([2]);
  expect(ids({ bio: "oui", commune: "21054", origine: "pac" })).toEqual([1, 3]);
  expect(ids({ origine: "main" })).toEqual([4]);
  expect(ids({ verifier: "ecart" })).toEqual([3]);
  expect(ids({ verifier: "corrigee" })).toEqual([4]);
  expect(ids({ verifier: "sans-nom" })).toEqual([4]);
  expect(ids({ texte: "ETE beaune" })).toEqual([4]);
  expect(ids({ texte: "2a004" })).toEqual([2]);
  // Bornes comprises. Une surface inconnue n'entre dans aucun intervalle.
  expect(ids({ min: "25", max: "26" })).toEqual([1, 2]);
  expect(ids({ min: "abc" })).toEqual([1, 2, 3, 4]);
});

test("PAR-11 : seuls les critères utiles sont proposés", () => {
  const liste = [parcelle({ id: 1 }), parcelle({ id: 2, bio: false })];
  expect(choixUtiles(liste).map((c) => c.cle)).toEqual(["bio"]);
  // Un choix devenu sans objet ne vide pas la liste.
  expect(actifs(liste, { commune: "67000", bio: "oui", texte: " " })).toEqual({ bio: "oui" });
  expect(filtrer(liste, { commune: "67000" })).toHaveLength(2);
});

test("PAR-11 : une commune inconnue se choisit, sans se confondre avec « Toutes »", () => {
  const liste = [parcelle({ id: 1 }), parcelle({ id: 2, insee: null, commune: null })];
  const { valeur } = choixUtiles(liste)[0]!.options.find((o) => o.nom === "Commune inconnue")!;
  expect(filtrer(liste, { commune: valeur }).map((p) => p.id)).toEqual([2]);
  expect(filtrer(liste, { commune: "" })).toHaveLength(2);
});

test("PAR-11 : les choix proposés suivent les autres filtres", () => {
  const liste = [
    parcelle({ id: 1 }),
    parcelle({ id: 2, bio: false }),
    parcelle({ id: 3, insee: "2A004", commune: "Ajaccio", culture: "Raisin de table", surface_m2: 9000 }),
  ];
  const vus = (f: Record<string, string>, cle: string) => {
    const { options, total } = choixRestants(liste, f).find((c) => c.cle === cle)!;
    return [total, ...options.map((o) => `${o.valeur} ${o.nombre}`)];
  };
  expect(vus({}, "commune")).toEqual([3, "2A004 1", "21054 2"]);
  // Ajaccio n'a que du bio. Sa propre liste garde les autres communes.
  expect(vus({ commune: "2A004" }, "bio")).toEqual([1, "oui 1"]);
  expect(vus({ commune: "2A004" }, "commune")).toEqual([3, "2A004 1", "21054 2"]);
  // La surface et le texte comptent aussi.
  expect(vus({ min: "50" }, "commune")).toEqual([1, "2A004 1"]);
  expect(vus({ texte: "beaune" }, "culture")).toHaveLength(2);
  // Un groupe choisi limite tous les choix, y compris le critère déjà posé.
  const groupe = (f: Record<string, string>, cle: string) => {
    const { options, total } = choixRestants(liste, f, new Set([1, 2])).find((c) => c.cle === cle)!;
    return [total, ...options.map((o) => `${o.valeur} ${o.nombre}`)];
  };
  expect(groupe({}, "commune")).toEqual([2, "21054 2"]);
  expect(groupe({ bio: "oui" }, "commune")).toEqual([1, "21054 1"]);
  expect(filtrer(liste, { bio: "oui" }, new Set([1, 2])).map((p) => p.id)).toEqual([1]);
  // Un choix sans résultat reste visible, pour pouvoir l'enlever.
  expect(vus({ commune: "2A004", bio: "non" }, "bio")).toEqual([1, "oui 1", "non 0"]);
});

test("PAR-11 : surface tapée en ares, sans flottant", () => {
  expect([enM2("25"), enM2("100,5"), enM2("8.12"), enM2(" "), enM2("0,123")]).toEqual([2500, 10050, 812, null, undefined]);
});

test("PAR-16 : plus d'un are ou de 5 % d'écart avec le casier viticole se signale et se filtre", () => {
  const liste = [
    parcelle({ id: 1, surface_cvi_m2: 2600 }),
    parcelle({ id: 2, surface_cvi_m2: 2399 }),
    parcelle({ id: 3 }),
    parcelle({ id: 4, surface_m2: null, surface_cvi_m2: 900 }),
    parcelle({ id: 5, surface_m2: 836, surface_cvi_m2: 769 }),
    parcelle({ id: 6, surface_m2: 800, surface_cvi_m2: 760 }),
  ];
  expect(liste.filter(differeDuCasier).map((p) => p.id)).toEqual([2, 4, 5]);
  expect(filtrer(liste, { verifier: "casier" }).map((p) => p.id)).toEqual([2, 4, 5]);
});

test("PAR-14 : la commune, puis le lieu-dit s'il est connu", () => {
  const plante = (lieu_dit: string | null) => ({ cepage: "Pinot noir N", surface_m2: 100, annee: null, lieu_dit });
  expect(situer(parcelle({ cepages: [plante("Les Essais"), plante(null)] }))).toBe("Beaune - Les Essais");
  expect(situer(parcelle({}))).toBe("Beaune");
  expect(situer(parcelle({ commune: null }))).toBe("Commune 21054");
  expect(situer(parcelle({ commune: null, insee: null }))).toBe("");
});
