import { expect, test } from "vitest";
import type { Usage } from "./api";
import { aresSaisis } from "./format";
import { enAres, dupliquer, identifiant, parVolume, rangement, saisieVide, verifiable, volumeRequis, volumeUtile } from "./saisie";
import { DESSINES, ETAPES, etapeDe } from "./stades";

const produit = { ligne: 3, amm: "2000018", nom: "THIOVIT", dose: "10", unite: "kg/ha", cible: "Oïdium(s)", mode: null };

test("INT-10 : la saisie se garde et se retrouve, sans jamais planter", () => {
  const contenu = new Map<string, string>();
  const stockage = {
    getItem: (c: string) => contenu.get(c) ?? null,
    setItem: (c: string, v: string) => void contenu.set(c, v),
    removeItem: (c: string) => void contenu.delete(c),
  } as unknown as Storage;
  const place = rangement("1.1", stockage);
  expect(place.lire()).toBeNull();
  const enCours = { cle: identifiant(), brouillon: identifiant(), saisie: { ...saisieVide(), commentaire: "vent" } };
  expect(place.garder(enCours)).toBe(true);
  expect(rangement("1.1", stockage).lire()).toEqual(enCours);
  expect(rangement("2.1", stockage).lire()).toBeNull();
  place.oublier();
  expect(place.lire()).toBeNull();
  contenu.set("saisie.1.1", "{abîmé");
  expect(place.lire()).toBeNull();
  const plein = { setItem: () => { throw new Error("plein"); } } as unknown as Storage;
  expect(rangement("1.1", plein).garder(enCours)).toBe(false);
});

test("l'identifiant est un UUID, même sans https", () => {
  expect(identifiant()).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
  expect(identifiant()).not.toBe(identifiant());
});

test("INT-9 : dupliquer ne reprend ni la date, ni le stade, ni les remarques", () => {
  const avant = {
    ...saisieVide(), date: "2020-05-01", stade: "65", commentaire: "vent", heure_debut: "08:00", volume: "150",
    produits: [produit], parcelles: [{ id: 1, surface: "50", unite: "%" as const }],
  };
  const copie = dupliquer(avant);
  expect(copie.date).not.toBe("2020-05-01");
  expect([copie.stade, copie.heure_debut, copie.commentaire]).toEqual([null, null, ""]);
  expect([copie.volume, copie.parcelles, copie.produits[0]!.dose, copie.produits[0]!.ligne]).toEqual([
    "150", avant.parcelles, "10", null,
  ]);
});

test("INT-5 : une dose par hectolitre attend le volume de bouillie", () => {
  expect(["L/hL", "kg/hL", "g/L", "kg/10 L", "%"].every(parVolume)).toBe(true);
  expect(["L/ha", "kg/ha", "mL/10 m²"].some(parVolume)).toBe(false);
  const s = { ...saisieVide(), parcelles: [{ id: 1, surface: "", unite: "a" as const }], produits: [produit] };
  expect(verifiable(s)).toBe(true);
  expect(verifiable({ ...s, produits: [{ ...produit, unite: "kg/hL" }] })).toBe(false);
});

test("INT-5 : le volume ne sert, par hectare, que face à une dose autorisée par hectolitre", () => {
  const usage = { cible: "Oïdium(s)", mode: null, unite: "kg/ha" } as Usage;
  const lu = (unite: string, cible = "Oïdium(s)") => [undefined, { amm: "2000018", usages: [{ ...usage, unite, cible }] }];
  expect(volumeRequis([produit])).toBe(false);
  expect(volumeUtile([produit], lu("kg/ha"))).toBe(false);
  expect(volumeUtile([produit], lu("kg/hL"))).toBe(true);
  expect(volumeUtile([produit], lu("kg/hL", "Excoriose"))).toBe(false);
  expect(volumeUtile([{ ...produit, amm: null }], lu("kg/hL"))).toBe(false);
  expect(volumeUtile([produit], [undefined])).toBe(false);
});

test("INT-3 : chaque dessin appartient à une étape", () => {
  expect(Object.keys(DESSINES)).toHaveLength(20);
  const chiffres = ETAPES.map((e) => e.chiffre);
  for (const code of Object.keys(DESSINES)) expect(chiffres).toContain(etapeDe(code));
  expect(etapeDe("Stade 6")).toBe("6");
});

test("des mètres carrés en ares, sans flottant", () => {
  expect(aresSaisis(null)).toBe("");
  expect(aresSaisis(812)).toBe("8,12");
});

test("INT-4 : une saisie gardée en hectares passe aux ares sans changer de surface", () => {
  const convertir = (surface: string, unite: "a" | "ha" | "%" = "ha") =>
    enAres({ ...saisieVide(), parcelles: [{ id: 1, surface, unite }] }).parcelles[0];
  expect(convertir("0,4")).toEqual({ id: 1, surface: "40,00", unite: "a" });
  expect(convertir("0.0812 ha")).toEqual({ id: 1, surface: "8,12", unite: "a" });
  expect(convertir(" 0,4 HA")).toEqual({ id: 1, surface: "40,00", unite: "a" });
  expect(convertir("0,1234567 Ha")).toEqual({ id: 1, surface: "0,1234567 Ha", unite: "a" });
  expect(convertir("")).toEqual({ id: 1, surface: "", unite: "a" });
  expect(convertir("0,1234567")).toEqual({ id: 1, surface: "0,1234567 ha", unite: "a" });
  expect(convertir("50", "%")).toEqual({ id: 1, surface: "50", unite: "%" });
});
