import type { Locator, Page } from "@playwright/test";
import { preparer } from "./preparer";
import { expect, test } from "./serveur";

async function photo(page: Page, nom: string) {
  const trop = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(trop, `débordement horizontal sur ${page.url()}`).toBe(0);
  if (process.env.PHOTOS) await page.screenshot({ path: `${process.env.PHOTOS}/${nom}.png`, fullPage: true });
}

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`INT-1 à INT-9, saisie sur ${ecran}`, async ({ page, instance }) => {
    const erreurs: string[] = [];
    page.on("pageerror", (e) => erreurs.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error" && !/Failed to load resource/.test(m.text())) erreurs.push(m.text());
    });
    await page.setViewportSize(taille);
    await preparer(page, instance.adresse);
    await photo(page, `${ecran}-30-vide`);

    // Premier traitement : rien n'est encore mémorisé.
    await page.getByRole("link", { name: "Nouveau traitement" }).click();
    // INT-13 : la saisie annonce son numéro.
    await expect(page.getByRole("heading", { level: 1, name: "Traitement n° 1", exact: true })).toBeVisible();
    const enregistrer = page.getByRole("button", { name: "Enregistrer le traitement" });
    await enregistrer.click();
    await expect(page.getByText("Choisissez au moins une parcelle.").first()).toBeVisible();
    await page.getByRole("button", { name: "Toutes (4)" }).click();
    await expect(page.getByText("4 parcelles, 146,20 a")).toBeVisible();
    await page.getByText("Ajuster les surfaces").click();
    await page.getByLabel("Îlot 12, parcelle 1", { exact: true }).fill("50");
    await page.getByLabel("Unité pour Îlot 12, parcelle 1").selectOption("%");
    await expect(page.getByText("dont 1 traitée en partie")).toBeVisible();

    // PRO-4 et PRO-8 : favori en un geste, puis l'usage donne l'unité et la cible.
    await page.getByRole("button", { name: "THIOVIT JET MICROBILLES" }).click();
    const usage = page.getByLabel("Contre quoi ?");
    await usage.selectOption({ label: "Oïdium(s), 12,5\u00a0kg/ha au plus" });
    await expect(page.getByLabel("Unité", { exact: true })).toHaveValue("kg/ha");
    await expect(page.getByText("Unité de l'AMM")).toBeVisible();
    await page.getByLabel("Dose appliquée").fill("13,5");
    // INT-5 : à l'hectare, le volume de bouillie n'est pas demandé.
    const bouillie = page.getByLabel("Volume de bouillie");
    await expect(bouillie).toHaveCount(0);
    await photo(page, `${ecran}-31-hectare`);
    // Un deuxième produit dans la cuve, dosé par hectolitre.
    await page.getByRole("button", { name: "Ajouter un produit à la cuve" }).click();
    const chercher = page.getByRole("searchbox", { name: "Chercher un produit" });
    // PRO-2, PRO-3 : une ligne par nom commercial, comptée comme telle, et la même situation que la page Produits.
    await chercher.fill("kocide");
    await expect(page.getByText("1 produit, sous 2 noms commerciaux.")).toBeVisible();
    const kocide = page.locator(".propositions button");
    await expect(kocide).toHaveCount(2);
    await expect(kocide.last()).toContainText("Autre nom de KOCIDE 2000");
    await expect(kocide.last().locator(".situation")).toContainText("Usages sur vigne retirés");
    await photo(page, `${ecran}-39-recherche`);
    await chercher.fill("spotlight");
    await page.getByRole("button", { name: /^SPOTLIGHT PLUS/ }).click();
    const spotlight = page.getByRole("listitem").filter({ hasText: "SPOTLIGHT PLUS" });
    await spotlight.getByLabel("Contre quoi ?").selectOption({ label: "Epamprage, 0,3\u00a0L/hL au plus" });
    await spotlight.getByLabel("Dose appliquée").fill("0.3");
    // Dose par hectare, autorisée par hectolitre : le volume sert à comparer.
    await spotlight.getByLabel("Unité", { exact: true }).selectOption("L/ha");
    await expect(page.getByText("Il permet de comparer votre dose à celle autorisée")).toBeVisible();
    await spotlight.getByLabel("Unité", { exact: true }).selectOption("L/hL");
    // INT-5 : le volume manque, l'erreur est à son champ.
    await enregistrer.click();
    await expect(bouillie).toBeFocused();
    await expect(page.getByRole("alert").first()).toContainText("demande le volume de bouillie");
    await bouillie.fill("150");

    // INT-3 : étape, vignette, libellé officiel.
    await page.getByRole("radio", { name: "Floraison" }).check({ force: true });
    await photo(page, `${ecran}-31-floraison`);
    await page.getByRole("radio", { name: /^65/ }).check({ force: true });
    await expect(page.getByText("65, mi-floraison : 50% des capuchons floraux sont tombés").last()).toBeVisible();

    // PRO-6 : averti, jamais empêché.
    await expect(page.getByText("dépasse la dose autorisée de 12,5 kg/ha")).toBeVisible();
    await photo(page, `${ecran}-32-saisie`);
    await enregistrer.click();
    await expect(page.getByText("Traitement enregistré.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: /^Traitement n° 1 du / })).toBeVisible();
    await expect(page.getByText("2 produits en mélange")).toBeVisible();
    await expect(page.getByText("Complet pour l'export")).toBeVisible();
    await expect(page.getByText("40,00 a sur 80,00 a")).toBeVisible();
    await photo(page, `${ecran}-33-fiche`);

    // INT-8 : corriger garde l'ancienne version.
    await page.getByRole("link", { name: "Corriger" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Corriger le traitement n° 1" })).toBeVisible();
    const thiovit = page.getByRole("listitem").filter({ hasText: "THIOVIT" });
    await expect(thiovit.getByLabel("Dose appliquée")).toHaveValue("13,5");
    await thiovit.getByLabel("Dose appliquée").fill("12");
    await page.getByLabel("Pourquoi cette correction ?").fill("Erreur de pesée");
    await page.reload();
    await expect(page.getByLabel("Pourquoi cette correction ?")).toHaveValue("Erreur de pesée");
    await expect(thiovit.getByLabel("Dose appliquée")).toHaveValue("12");
    await page.getByRole("button", { name: "Enregistrer la correction" }).click();
    await expect(page.getByText("Correction enregistrée.")).toBeVisible();
    await expect(page.getByText("Par Claire Martin : Erreur de pesée")).toBeVisible();
    await page.getByText("Voir cette version").click();
    await expect(page.getByText("THIOVIT JET MICROBILLES, 13,5 kg/ha")).toBeVisible();
    await photo(page, `${ecran}-34-corrige`);

    // INT-9 : dupliquer, sans reprendre le stade.
    await page.getByRole("link", { name: "Dupliquer" }).click();
    await expect(page.getByText("Copie d'un traitement passé.")).toBeVisible();
    await expect(page.getByRole("heading", { level: 1, name: "Traitement n° 2", exact: true })).toBeVisible();
    // INT-13 : une autre campagne, une autre suite.
    const quand = page.getByLabel("Date du traitement");
    const prevu = await quand.inputValue();
    await quand.fill(`${Number(prevu.slice(0, 4)) - 1}${prevu.slice(4)}`);
    await expect(page.getByRole("heading", { level: 1, name: "Traitement n° 1", exact: true })).toBeVisible();
    await quand.fill(prevu);
    await expect(thiovit.getByLabel("Dose appliquée")).toHaveValue("12");
    await expect(page.getByText("Stade choisi")).toHaveCount(0);
    await page.getByRole("button", { name: "Garder en brouillon" }).click();
    await expect(page.getByRole("heading", { name: "Brouillons" })).toBeVisible();
    await photo(page, `${ecran}-35-liste`);
    await page.getByRole("link", { name: "Reprendre" }).click();
    await page.getByText("Heures, prestataire, rentrée anticipée, remarques").click();
    await page.getByLabel("Qui a traité ?").selectOption({ label: "ETA d'essai, prestataire" });
    // Vider le bloc ne le referme pas.
    await page.getByLabel("Qui a traité ?").selectOption("");
    const rentre = page.getByRole("checkbox", { name: /Quelqu'un est rentré/ });
    await rentre.check();
    await expect(page.getByLabel("Lieu")).toBeVisible();
    await rentre.uncheck();
    await expect(page.getByLabel("Lieu")).toHaveCount(0);
    await expect(rentre).toBeVisible();
    await page.getByLabel("Qui a traité ?").selectOption({ label: "ETA d'essai, prestataire" });
    await rentre.check();
    await expect(page.getByText("À compléter pour l'export : délai de la rentrée anticipée")).toBeVisible();
    await page.getByLabel("Lieu").fill("Bas de la parcelle");
    await photo(page, `${ecran}-36-prestataire`);
    await enregistrer.click();
    await expect(page.getByText(/ETA d'essai, SIRET/)).toBeVisible();

    // Annuler : la ligne reste, barrée.
    await page.getByRole("button", { name: "Annuler ce traitement" }).click();
    await page.getByLabel("Pourquoi l'annuler ?").fill("Saisi deux fois");
    await page.getByRole("button", { name: "Annuler définitivement ce traitement" }).click();
    await expect(page.getByText("Traitement annulé : Saisi deux fois.")).toBeVisible();
    await page.getByRole("link", { name: "Traitements", exact: true }).first().click({ force: true });
    await expect(page.locator(".registre li")).toHaveCount(2);
    await expect(page.locator(".registre li").first()).toContainText(/n°\s2, .*Annulé/);
    await photo(page, `${ecran}-38-numeros`);
    await expect(page.getByText("Annulé", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Brouillons" })).toHaveCount(0);

    // PRO-9 : les produits de la campagne, sans le traitement annulé, face au maximum autorisé.
    await page.goto(`${instance.adresse}/produits`);
    await expect(page.getByRole("heading", { name: /^Utilisés pendant la campagne \d{4}$/ })).toBeVisible();
    const utilise = page.getByRole("listitem").filter({ hasText: "THIOVIT JET MICROBILLES" });
    await expect(utilise).toHaveCount(1);
    await expect(utilise).toContainText("1 passage, le ");
    await expect(utilise).toContainText(/Oïdium\(s\) : 1 application sur \d+ autorisées/);
    await expect(utilise.getByRole("button", { name: "Retirer THIOVIT JET MICROBILLES de mes produits" })).toBeVisible();
    await photo(page, `${ecran}-37-produits-utilises`);
    expect(erreurs).toEqual([]);
  });
}

test("INT-1, traitement courant : moins de 60 secondes et 12 interactions à 360 px", async ({ page, instance }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await preparer(page, instance.adresse);
  let gestes = 0;
  const toucher = async (cible: Locator) => {
    gestes++;
    await cible.click();
  };
  // Un champ rempli compte pour deux : le toucher, puis taper.
  const taper = async (cible: Locator, texte: string) => {
    gestes += 2;
    await cible.fill(texte);
  };
  const bouton = (nom: string | RegExp) => page.getByRole("button", { name: nom });
  const saisir = async (parcelles: string | RegExp) => {
    await toucher(page.getByRole("link", { name: "Nouveau traitement" }));
    await toucher(bouton(parcelles));
    await toucher(bouton("THIOVIT JET MICROBILLES"));
  };

  // Une première fois, sans rien en mémoire, tient déjà dans la limite.
  await saisir("Toutes (4)");
  gestes++;
  await page.getByLabel("Contre quoi ?").selectOption({ label: "Oïdium(s), 12,5\u00a0kg/ha au plus" });
  await taper(page.getByLabel("Dose appliquée"), "10");
  await toucher(page.locator("label", { hasText: /^Grappes$/ }));
  await toucher(page.locator(".vignette", { hasText: "Boutons séparés" }));
  await toucher(bouton("Enregistrer le traitement"));
  await expect(page.getByText("Traitement enregistré.")).toBeVisible();
  expect(gestes, "première saisie").toBeLessThanOrEqual(12);

  // Ensuite : dernières parcelles, produit favori, même dose, stade.
  await page.goto(`${instance.adresse}/traitements`);
  gestes = 0;
  const debut = Date.now();
  await saisir(/Les mêmes que la dernière fois/);
  await toucher(bouton(/Même dose que la dernière fois/));
  await toucher(page.locator(".vignette", { hasText: "Boutons séparés" }));
  await toucher(bouton("Enregistrer le traitement"));
  await expect(page.getByText("Traitement enregistré.")).toBeVisible();
  expect(gestes, "traitement courant").toBeLessThanOrEqual(12);
  expect(Date.now() - debut).toBeLessThan(60_000);
  console.log(`Traitement courant : ${gestes} interactions`);
});

test("INT-10, la saisie survit à l'onglet fermé et à la coupure", async ({ page, instance, context }) => {
  await page.setViewportSize({ width: 360, height: 740 });
  await preparer(page, instance.adresse);
  await page.getByRole("link", { name: "Nouveau traitement" }).click();
  await page.getByRole("button", { name: "Choisir sur la carte ou dans la liste" }).click();
  await page.getByRole("checkbox", { name: /Îlot 14/ }).check();
  await page.getByRole("button", { name: "Garder ces parcelles" }).click();
  await page.getByRole("button", { name: "THIOVIT JET MICROBILLES" }).click();
  await page.getByLabel("Contre quoi ?").selectOption({ label: "Oïdium(s), 12,5\u00a0kg/ha au plus" });
  await page.getByLabel("Dose appliquée").fill("7,5");

  // L'onglet se ferme, un autre s'ouvre.
  await page.close();
  const autre = await context.newPage();
  await autre.setViewportSize({ width: 360, height: 740 });
  await autre.goto(`${instance.adresse}/traitements/nouveau`);
  await expect(autre.getByText("Votre saisie non enregistrée est toujours là.")).toBeVisible();
  await expect(autre.getByLabel("Dose appliquée")).toHaveValue("7,5");
  await expect(autre.getByText("1 parcelle, 7,20 a")).toBeVisible();

  // Le serveur reçoit l'envoi, mais sa réponse se perd. Renvoyer ne crée pas de doublon.
  let coupure = true;
  let couper = () => {};
  const attente = new Promise<void>((ok) => (couper = ok));
  await autre.route("**/api/interventions", async (route) => {
    if (route.request().method() !== "POST" || !coupure) return route.continue();
    coupure = false;
    await route.fetch();
    await attente;
    await route.abort();
  });
  const enregistrer = autre.getByRole("button", { name: "Enregistrer le traitement" });
  await enregistrer.click();
  // Pendant l'envoi, rien ne se modifie : une frappe serait perdue avec la saisie effacée.
  await expect(autre.locator("form.saisie[inert]")).toBeVisible();
  await autre.keyboard.type("9");
  couper();
  await expect(autre.getByRole("alert")).toContainText("L'application ne répond pas");
  await expect(autre.getByLabel("Dose appliquée")).toHaveValue("7,5");
  await expect(enregistrer).toBeFocused();
  await photo(autre, "telephone-37-coupure");
  await enregistrer.click();
  await expect(autre.getByText("Traitement enregistré.")).toBeVisible();
  await autre.goto(`${instance.adresse}/traitements`);
  await expect(autre.locator(".registre li")).toHaveCount(1);
  await autre.getByRole("link", { name: "Nouveau traitement" }).click();
  await expect(autre.getByText("Votre saisie non enregistrée")).toHaveCount(0);
});
