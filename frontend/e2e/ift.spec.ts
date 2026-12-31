import { readFileSync } from "node:fs";
import { preparer } from "./preparer";
import { expect, test } from "./serveur";

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`IFT-2 à IFT-6 et EXP-7, bilan IFT sur ${ecran}`, async ({ page, instance }) => {
    const erreurs: string[] = [];
    page.on("pageerror", (e) => erreurs.push(e.message));
    await page.setViewportSize(taille);
    await preparer(page, instance.adresse);
    const photo = async (nom: string) => {
      const trop = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(trop, `débordement horizontal, ${nom}`).toBe(0);
      if (process.env.PHOTOS) await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-${nom}.png`, fullPage: true });
    };
    if (taille.width < 720) await page.getByRole("button", { name: "Menu" }).click();
    await page.getByRole("link", { name: "IFT", exact: true }).click();
    await expect(page.getByText("Aucun traitement enregistré pendant cette campagne.")).toBeVisible();

    // Trois campagnes. En 2025, un cuivre passé le 20 septembre.
    await page.evaluate(async () => {
      const { csrf } = await (await fetch("/api/session")).json();
      const lire = async (chemin: string) => (await fetch(`/api${chemin}`)).json();
      const [{ id }] = await lire("/etablissements").then((tous) =>
        tous.filter((e: { type: string }) => e.type === "exploitation"),
      );
      const { parcelles } = await lire(`/parcelles?etablissement_id=${id}`);
      const soufre = { amm: "2000018", nom: "THIOVIT JET MICROBILLES", cible: "Oïdium(s)", mode: "Trt Part.Aer.", dose: "10", unite: "kg/ha" };
      const cuivre = { amm: "9700401", nom: "KOCIDE 2000", cible: "Mildiou(s)", mode: "Trt Part.Aer.", dose: "2,5", unite: "kg/ha" };
      const adjuvant = { amm: "2180438", nom: "POTTOK", cible: null, mode: null, dose: "0,1", unite: "L/ha" };
      const passages = [
        { date: "2023-06-02", produits: [soufre] },
        { date: "2024-06-02", produits: [soufre, cuivre] },
        { date: "2025-06-02", produits: [soufre, cuivre, adjuvant] },
        { date: "2025-09-20", produits: [cuivre] },
      ];
      for (const [n, saisie] of passages.entries()) {
        const r = await fetch("/api/interventions", {
          method: "POST",
          headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
          body: JSON.stringify({
            etablissement_id: id,
            cle: `7d1c2e88-31a4-4a55-8a0f-51b0a6c9e30${n}`,
            saisie: { ...saisie, parcelles: parcelles.slice(0, 2).map((p: { id: number }) => ({ id: p.id })) },
          }),
        });
        if (!r.ok) throw new Error(await r.text());
      }
    });
    await page.reload();

    // ADM-13 : le parcellaire importé est de 2026. Choisir 2025 le dit, et le choix tient d'une page à l'autre.
    const campagne = page.getByLabel("Campagne", { exact: true });
    await expect(campagne).toHaveValue("2026");
    await campagne.selectOption("2025");
    await expect(page.getByText("Campagne passée.")).toBeVisible();
    await expect(page.getByText("Fin de vendange 2024 et 2025 non indiquée")).toBeVisible();
    await expect(page.getByText("Produits qui n'entrent pas dans l'IFT : POTTOK.")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Comparer les campagnes" })).toBeVisible();
    await photo("50-ift");

    // IFT-1 : la vendange finie le 12, le cuivre du 20 septembre compte pour 2026.
    await page.getByLabel("Dernier jour de la vendange 2025").fill("2024-09-12");
    const enregistrer = page.locator("form").filter({ hasText: "vendange 2025" }).getByRole("button");
    await enregistrer.click();
    await expect(page.getByText("Indiquez le dernier jour de la vendange 2025")).toBeVisible();
    await page.getByLabel("Dernier jour de la vendange 2025").fill("2025-09-12");
    await enregistrer.click();
    await expect(page.getByText("au 12/09/2025")).toBeVisible();
    await page.getByRole("button", { name: "Revenir à 2026" }).click();
    await expect(page.getByRole("heading", { name: "Campagne 2026", exact: true })).toBeVisible();
    await expect(page.getByText("Campagne passée.")).toHaveCount(0);
    await campagne.selectOption("2024");
    await expect(page.getByText("Provisoire, doses 2025")).toBeVisible();
    await campagne.selectOption("2025");
    await expect(page.getByText("au 12/09/2025")).toBeVisible();

    // IFT-1 : une parcelle vendangée plus tard garde le cuivre du 20 septembre en 2025.
    await page.getByRole("link", { name: "Choisir des parcelles pour 2025" }).click();
    await expect(page.getByRole("heading", { name: "Vendange 2025 de certaines parcelles" })).toBeVisible();
    await page.getByLabel("Dernier jour de la vendange 2025").fill("2025-10-25");
    await page.getByRole("button", { name: "Enregistrer la date" }).click();
    await expect(page.getByText("Choisissez au moins une parcelle.")).toBeVisible();
    await page.getByRole("checkbox").first().check();
    await photo("53-ift-date-propre");
    await page.getByRole("button", { name: "Enregistrer la date" }).click();
    await expect(page.getByText("Fin de vendange 2025 le 25/10/2025 pour 1 parcelle.")).toBeVisible();
    await expect(page.getByText("Vendange 2025 finie le 25/10/2025")).toBeVisible();
    await photo("54-ift-dates-propres");
    await page.getByRole("link", { name: "Modifier la date du 25/10/2025" }).click();
    await expect(page.getByRole("heading", { name: "Vendange 2025 de certaines parcelles" })).toBeVisible();
    await expect(page.getByLabel("Dernier jour de la vendange 2025")).toHaveValue("2025-10-25");
    await expect(page.getByRole("checkbox", { checked: true })).toHaveCount(1);
    await page.getByRole("button", { name: "Supprimer la date propre" }).click();
    await page.getByRole("button", { name: "Supprimer", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Campagne 2025", exact: true })).toBeVisible();
    await expect(page.getByText("pour 1 parcelle.")).toHaveCount(0);

    // IFT-4 : toucher une valeur ouvre son calcul.
    await page.getByRole("table").first().getByRole("link").first().click();
    await expect(page.getByText("10 kg/ha ÷ 12,5 kg/ha = 0,80")).toBeVisible();
    await expect(page.getByText("Hors IFT")).toBeVisible();
    await photo("51-ift-parcelle");
    await page.getByRole("main").getByRole("link", { name: "IFT" }).click();

    // EXP-7 : un NAS lent. L'attente se voit, et un second appui ne redemande rien.
    let demandes = 0;
    let liberer = () => {};
    const pret = new Promise<void>((ok) => (liberer = ok));
    await page.route("**/api/ift/bilan.pdf*", async (route) => {
      demandes += 1;
      await pret;
      await route.continue();
    });
    const bilan = page.getByRole("listitem").filter({ hasText: "Bilan en PDF" });
    const attente = page.waitForEvent("download");
    await page.getByRole("button", { name: "Télécharger : Bilan en PDF" }).dblclick();
    await expect(bilan.getByRole("button")).toHaveText("Préparation…");
    await expect(bilan.getByRole("status")).toContainText("Le fichier se prépare.");
    await bilan.getByRole("button").click({ force: true });
    await photo("55-ift-preparation");
    liberer();
    const fichier = await attente;
    await expect(bilan.getByRole("status")).toHaveText("Fichier prêt, remis à votre navigateur.");
    await expect(bilan.getByRole("button")).toHaveText("Télécharger");
    expect(demandes).toBe(1);
    expect(fichier.suggestedFilename()).toBe("ift_73282932000074_2025.pdf");
    expect(readFileSync(await fichier.path()).subarray(0, 4).toString()).toBe("%PDF");
    await photo("52-ift-avec-vendange");
    expect(erreurs).toEqual([]);

    // Une panne s'explique, au lieu d'un fichier illisible.
    await page.route("**/api/ift/bilan.csv*", (route) => route.abort());
    await page.getByRole("button", { name: "Télécharger : Bilan en CSV" }).click();
    await expect(page.getByRole("alert")).toContainText("L'application ne répond pas.");
    await expect(page.getByRole("button", { name: "Télécharger : Bilan en CSV" })).toBeVisible();
  });
}
