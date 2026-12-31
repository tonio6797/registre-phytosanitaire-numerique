import { preparer } from "./preparer";
import { expect, test } from "./serveur";

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`ADM-11, accueil sur ${ecran}`, async ({ page, instance }) => {
    const erreurs: string[] = [];
    page.on("pageerror", (e) => erreurs.push(e.message));
    await page.route(/^https:\/\//, (route) => route.abort());
    const photo = async (nom: string) => {
      const trop = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(trop, `débordement horizontal sur ${page.url()}`).toBe(0);
      if (process.env.PHOTOS)
        await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-${nom}.png`, fullPage: true });
    };
    const tuile = (nom: string) =>
      page.locator(".tuile").filter({ has: page.getByRole("heading", { level: 2, name: nom }) });
    await page.setViewportSize(taille);
    await preparer(page, instance.adresse);

    // Registre vide : chaque tuile le dit.
    await page.goto(instance.adresse);
    await expect(page.getByRole("heading", { level: 1, name: "Accueil" })).toBeVisible();
    await expect(tuile("Rentrée dans les vignes")).toContainText("Aucun délai de rentrée en cours");
    await expect(tuile("Derniers traitements")).toContainText("Aucun traitement enregistré.");
    await expect(tuile("Parcelles")).toContainText("4 parcelles, 146,20 a");
    await expect(tuile("Export")).toContainText("Rien à exporter");
    await photo("50-accueil-vide");

    // Un traitement du jour, sans heure de fin.
    await page.evaluate(async () => {
      const { csrf } = await (await fetch("/api/session")).json();
      const { parcelles } = await (await fetch("/api/parcelles?etablissement_id=1")).json();
      const r = await fetch("/api/interventions", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
        body: JSON.stringify({
          etablissement_id: 1,
          cle: "6f1c1c0e-6f0a-4a52-9d53-0d8a1f6f2b11",
          saisie: {
            date: new Date().toLocaleDateString("sv", { timeZone: "Europe/Paris" }),
            produits: [
              { amm: "2000018", nom: "THIOVIT JET MICROBILLES", cible: "Oïdium(s)", mode: "Trt Part.Aer.", dose: "10", unite: "kg/ha" },
            ],
            parcelles: [{ id: parcelles[0].id }],
          },
        }),
      });
      if (!r.ok) throw new Error(await r.text());
    });
    await page.reload();
    await expect(tuile("Rentrée dans les vignes")).toContainText("Délai de rentrée : 6 heures");
    await expect(tuile("Rentrée dans les vignes")).toContainText("comptez depuis la fin du traitement");
    await expect(tuile("Derniers traitements")).toContainText("THIOVIT JET MICROBILLES, 10 kg/ha");
    await expect(tuile("Mes produits")).toContainText("Autorisé");
    await expect(tuile("IFT").locator(".chiffre")).toBeVisible();
    await expect(tuile("Export")).toContainText("1 intervention");
    await expect(tuile("Sauvegarde")).toContainText("Dernière le");
    await photo("51-accueil");

    // ADM-13 : les tuiles suivent la campagne de l'en-tête, pas les délais de rentrée. Un ancien favori aussi.
    await page.goto(`${instance.adresse}/?campagne=2026`);
    await expect(page.getByLabel("Campagne", { exact: true })).toHaveValue("2026");
    await expect(page).toHaveURL(`${instance.adresse}/`);
    await expect(tuile("Derniers traitements")).toContainText("Aucun traitement enregistré pour la campagne 2026.");
    await expect(tuile("Parcelles")).toContainText("4 parcelles");
    await expect(tuile("IFT")).toContainText("Aucun traitement pendant la campagne 2026.");
    await expect(tuile("Export")).toContainText("Rien à exporter pour la campagne 2026.");
    await expect(tuile("Rentrée dans les vignes")).toContainText("Délai de rentrée : 6 heures");
    await photo("52-accueil-campagne-passee");
    // La saisie suit sa date, et dit que ce n'est pas la campagne affichée.
    await page.getByRole("link", { name: "Nouveau traitement" }).click();
    await expect(page.getByText(/^Campagne \d{4}, et non 2026 affichée en haut\.$/)).toBeVisible();
    await photo("53-saisie-autre-campagne");
    await page.getByRole("button", { name: /^Revenir à / }).click();
    await expect(page.getByText(/affichée en haut/)).toHaveCount(0);
    await page.goto(instance.adresse);

    // L'ordre du menu, et le retour d'une fiche ouverte depuis l'accueil.
    await expect(page.locator("#menu a")).toHaveText([
      "Accueil", "Traitements", "Produits", "Parcelles", "IFT", "Export", "Réglages",
    ]);
    await expect(page.locator("#menu a.active")).toHaveText(["Accueil"]);
    await tuile("Mes produits").getByRole("link", { name: "THIOVIT JET MICROBILLES" }).click();
    await page.getByRole("main").getByRole("link", { name: "Accueil" }).click();
    await tuile("Derniers traitements").getByRole("link", { name: "Derniers traitements" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Traitements" })).toBeVisible();
    await expect(page.locator("#menu a.active")).toHaveText(["Traitements"]);

    // ADM-13 : sur un traitement, l'en-tête suit son exploitation, même si une autre passe devant.
    await page.evaluate(async () => {
      const { csrf } = await (await fetch("/api/session")).json();
      const r = await fetch("/api/etablissements", {
        method: "POST",
        headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
        body: JSON.stringify({ siret: "35600000000048", nom: "Autre domaine", type: "exploitation" }),
      });
      if (!r.ok) throw new Error(await r.text());
    });
    const campagne = page.getByLabel("Campagne", { exact: true });
    await page.goto(`${instance.adresse}/traitements`);
    await expect(page.getByLabel("Exploitation")).toHaveValue(/^(?!1$)\d+$/);
    await expect(campagne.locator("option")).toHaveCount(1);
    await page.goto(`${instance.adresse}/traitements?exploitation=1`);
    await page.getByRole("main").getByRole("link", { name: /THIOVIT/ }).click();
    await expect(page.getByRole("link", { name: "Corriger" })).toBeVisible();
    await campagne.selectOption("2026");
    await page.getByRole("link", { name: "Corriger" }).click();
    await expect(page.getByLabel("Date du traitement")).toBeVisible();
    await expect(campagne).toHaveValue("2026");
    expect(erreurs).toEqual([]);
  });
}
