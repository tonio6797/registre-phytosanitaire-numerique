import { readFileSync } from "node:fs";
import { preparer } from "./preparer";
import { expect, test } from "./serveur";

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`EXP-1, EXP-4 et EXP-5, export sur ${ecran}`, async ({ page, instance }) => {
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
    await page.getByRole("link", { name: "Export", exact: true }).click();
    await expect(page.getByText("Aucun traitement enregistré sur cette période.")).toBeVisible();

    // Un traitement complet en 2024, et un autre en 2025 dont une mention manque.
    await page.evaluate(async () => {
      const { csrf } = await (await fetch("/api/session")).json();
      const lire = async (chemin: string) => (await fetch(`/api${chemin}`)).json();
      const [{ id }] = await lire("/etablissements").then((tous) =>
        tous.filter((e: { type: string }) => e.type === "exploitation"),
      );
      const { parcelles } = await lire(`/parcelles?etablissement_id=${id}`);
      const produit = { amm: "2000018", nom: "THIOVIT JET MICROBILLES", cible: "Oïdium(s)", mode: "Trt Part.Aer.", dose: "10", unite: "kg/ha" };
      const rentree = { delai: "04:30", moment: "2025-06-02T14:00", lieu: "Rang 3", motif: "Palissage", mesures: "" };
      for (const [n, saisie] of [{ date: "2024-06-02" }, { date: "2025-06-02", rentree }].entries()) {
        const r = await fetch("/api/interventions", {
          method: "POST",
          headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
          body: JSON.stringify({
            etablissement_id: id,
            cle: `7d1c2e88-31a4-4a55-8a0f-51b0a6c9e20${n}`,
            saisie: { ...saisie, produits: [produit], parcelles: parcelles.map((p: { id: number }) => ({ id: p.id })) },
          }),
        });
        if (!r.ok) throw new Error(await r.text());
      }
    });
    await page.reload();

    // ADM-13 : la campagne de l'en-tête est déjà choisie, la seule proposée. Un geste pour exporter, malgré la lacune.
    const campagne = page.getByLabel("Campagne", { exact: true });
    await campagne.selectOption("2025");
    await expect(page.getByRole("group", { name: "Période" }).getByRole("button")).toHaveText(["Campagne 2025"]);
    await expect(page.getByLabel("Du", { exact: true })).toHaveValue("2024-11-01");
    await expect(page.getByLabel("Au", { exact: true })).toHaveValue("2025-10-31");
    await expect(page.getByText("4 traitements sont incomplets")).toBeVisible();
    await expect(page.getByText("mesures de protection de la rentrée anticipée")).toBeVisible();
    await photo("40-export-incomplet");
    const attente = page.waitForEvent("download");
    await page.getByRole("button", { name: "Télécharger l'export" }).click();
    const fichier = await attente;
    expect(fichier.suggestedFilename()).toBe("registre_73282932000074_2024-11-01_2025-10-31.zip");
    expect(readFileSync(await fichier.path()).subarray(0, 2).toString()).toBe("PK");

    // EXP-4 : le lien mène à la correction, et le retour garde la période.
    await campagne.selectOption("2024");
    await expect(page.getByText("Complet pour l'export")).toBeVisible();
    await page.getByLabel("Au", { exact: true }).fill("2025-12-31");
    await expect(page.getByText("8 traitements", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Corriger le traitement du 02/06/2025, THIOVIT JET MICROBILLES" }).click();
    await page.getByLabel(/^Mesures/).fill("Gants et combinaison");
    await page.getByRole("button", { name: "Enregistrer la correction" }).click();
    await expect(page.getByText("Correction enregistrée.")).toBeVisible();
    await page.goBack();
    await expect(page.getByText("Complet pour l'export")).toBeVisible();
    await expect(page.getByLabel("Du", { exact: true })).toHaveValue("2023-11-01");
    await photo("41-export-complet");

    // Après d'autres dates, un bouton revient à la campagne.
    await page.getByRole("button", { name: "Campagne 2024" }).click();
    await expect(page.getByLabel("Du", { exact: true })).toHaveValue("2023-11-01");
    await expect(page.getByLabel("Au", { exact: true })).toHaveValue("2024-10-31");
    await expect(page.getByText("4 traitements", { exact: true })).toBeVisible();

    // Une période à l'envers est expliquée, sans perdre les champs.
    await page.getByLabel("Au", { exact: true }).fill("2023-10-31");
    await expect(page.getByText("La fin de la période précède son début.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Télécharger l'export" })).toHaveCount(0);
    expect(erreurs).toEqual([]);
  });
}
