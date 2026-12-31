import type { Page } from "@playwright/test";
import { expect, test } from "./serveur";

/** Le temps d'une animation de la carte, et du délai qui suit un toucher. */
const POSE = 1000;

/** Touche le milieu de la carte, puis annule : dit combien de parcelles étaient alors choisies. */
async function choisiesAuMilieu(page: Page) {
  await page.waitForTimeout(POSE);
  const boite = (await page.locator(".carte-cadre[data-prete=true]").boundingBox())!;
  const toucher = () => page.mouse.click(boite.x + boite.width / 2, boite.y + boite.height / 2);
  const compteur = page.getByRole("status").filter({ hasText: "parcelle" });
  const avant = await compteur.textContent();
  await toucher();
  await expect(compteur).not.toHaveText(avant!);
  const nombre = Number(/^Sélection : (\d+)/.exec((await compteur.textContent())!)?.[1] ?? 0);
  await toucher();
  await expect(compteur).toHaveText(avant!);
  return nombre;
}

// « Bande » est choisie, seule. Si la carte est cadrée sur elle, toucher le milieu la retire : zéro.
// Si elle est cadrée sur le résultat du filtre, le milieu est sur une autre parcelle : deux.
test("PAR-11 : filtrer recentre la carte sur toutes les parcelles trouvées", async ({ page, instance }) => {
  await page.route(/^https:\/\//, (route) => route.abort());
  await page.setViewportSize({ width: 360, height: 740 });
  await page.goto(instance.adresse);
  await page.getByLabel("Nom et prénom").fill("Claire Martin");
  await page.getByLabel("Identifiant").fill("claire");
  await page.getByLabel("Mot de passe").fill("vendange tardive 2027");
  await page.getByRole("button", { name: "Créer le compte exploitant" }).click();
  await expect(page.getByRole("heading", { name: "Votre exploitation" })).toBeVisible();
  await page.goto(`${instance.adresse}/reglages`);
  await page.getByRole("link", { name: "Ajouter un établissement" }).click();
  await page.getByLabel("Nom", { exact: true }).fill("Domaine d'essai");
  await page.getByLabel("SIRET", { exact: true }).fill("732 829 320 00074");
  await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
  await expect(page.getByRole("link", { name: "Modifier Domaine d'essai" })).toBeVisible();
  await page.goto(`${instance.adresse}/parcelles`);
  await page.getByRole("link", { name: "Importer un dossier Telepac" }).click();
  await page.getByLabel("Fichier XML de Telepac").setInputFiles("../backend/tests/fixtures/telepac/dossier_2026.xml");
  await page.getByRole("button", { name: "Importer 4 parcelles" }).click();

  const bande = page.getByRole("checkbox", { name: /Îlot 14, parcelle 1/ });
  const culture = page.getByLabel("Culture", { exact: true });
  const commune = page.getByLabel("Commune", { exact: true });
  await expect(page.locator(".carte-cadre[data-prete=true]")).toBeVisible();
  await page.getByText("Filtrer les parcelles").click();
  await bande.check();
  expect(await choisiesAuMilieu(page)).toBe(0);

  // Le résultat compte trois parcelles. La carte les montre toutes, pas seulement celle choisie.
  await culture.selectOption({ label: "Raisin de cuve (3)" });
  expect(await choisiesAuMilieu(page)).toBe(2);

  // Choisir dans la liste cadre sur la sélection. Un filtre qui garde les mêmes parcelles recentre.
  await page.waitForTimeout(POSE);
  await bande.uncheck();
  await bande.check();
  expect(await choisiesAuMilieu(page)).toBe(0);
  await commune.selectOption({ index: 1 });
  expect(await choisiesAuMilieu(page)).toBe(2);

  // Filtrer juste après un toucher recentre aussi : le milieu est sur la seule parcelle trouvée.
  await culture.selectOption("");
  await commune.selectOption("");
  await choisiesAuMilieu(page);
  await culture.selectOption({ label: "Raisin de table (1)" });
  expect(await choisiesAuMilieu(page)).toBe(2);

  // Filtrer avant que la carte soit chargée n'est pas oublié.
  let charger = () => {};
  const attente = new Promise<void>((ok) => (charger = ok));
  await page.route(/\/Carte-[^/]*\.js$/, async (route) => {
    await attente;
    await route.continue();
  });
  await page.reload();
  await page.getByText("Filtrer les parcelles").click();
  await bande.check();
  await culture.selectOption({ label: "Raisin de cuve (3)" });
  await expect(page.getByText("Chargement de la carte…")).toBeVisible();
  charger();
  await expect(page.locator(".carte-cadre[data-prete=true]")).toBeVisible();
  expect(await choisiesAuMilieu(page)).toBe(2);
});
