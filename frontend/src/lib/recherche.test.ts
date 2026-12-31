import { expect, test } from "vitest";
import type { Entreprise } from "./api";
import { rechercheUtile, reporter } from "./recherche";

test("ADM-5 : seules les saisies utiles partent vers l'annuaire", () => {
  for (const t of ["dom", "356 000 000", "356 000 000 00048", "cave 68"]) {
    expect(rechercheUtile(t), t).toBe(true);
  }
  for (const t of ["", "do", "356 000", "356 000 000 0004"]) expect(rechercheUtile(t), t).toBe(false);
});

const trouvee: Entreprise = {
  siret: "35600000000048",
  nom: "DOMAINE",
  enseigne: null,
  adresse: null,
  code_postal: "67000",
  commune: "STRASBOURG",
  siege: null,
  forme_juridique: null,
  numero_tva: "FR39356000000",
  code_naf: "01.21Y",
  ouvert: true,
};

test("ADM-6 : une donnée absente de l'annuaire n'efface pas la saisie", () => {
  for (const siret of ["", "356 000 000 00048"]) {
    const valeurs = reporter(trouvee, siret);
    expect(valeurs).toMatchObject({ siret: trouvee.siret, commune: "STRASBOURG" });
    for (const champ of ["adresse", "forme_juridique", "capital"]) expect(valeurs).not.toHaveProperty(champ);
  }
});

test("ADM-6 : changer d'entreprise ne garde rien de la précédente", () => {
  const vides = { adresse: "", forme_juridique: "", capital: "", telephone: "", pacage: "" };
  expect(reporter(trouvee, "73282932000074")).toMatchObject(vides);
  const memeEntreprise = reporter(trouvee, "35600000000001");
  expect(memeEntreprise.adresse).toBe("");
  expect(memeEntreprise).not.toHaveProperty("capital");
});
