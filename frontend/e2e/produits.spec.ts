import { expect, test } from "./serveur";

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`PRO-1 à PRO-5, ADM-4, produits sur ${ecran}`, async ({ page, instance }) => {
    const erreurs: string[] = [];
    page.on("pageerror", (e) => erreurs.push(e.message));
    const photo = async (nom: string) => {
      const trop = await page.evaluate(
        () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
      );
      expect(trop, `débordement horizontal sur ${page.url()}`).toBe(0);
      if (process.env.PHOTOS)
        await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-${nom}.png`, fullPage: true });
    };
    const aller = async (nom: string) => {
      const bouton = page.getByRole("button", { name: "Menu" });
      if (await bouton.isVisible()) await bouton.click();
      await page.getByRole("navigation").getByRole("link", { name: nom }).click();
    };
    await page.setViewportSize(taille);
    await page.goto(instance.adresse);
    await page.getByLabel("Nom et prénom").fill("Claire Martin");
    await page.getByLabel("Identifiant").fill("claire");
    await page.getByLabel("Mot de passe").fill("vendange tardive 2027");
    await page.getByRole("button", { name: "Créer le compte exploitant" }).click();

    await expect(page.getByRole("heading", { name: "Votre exploitation" })).toBeVisible();

    // Le catalogue s'est chargé seul au démarrage ; la mise à jour manuelle aboutit aussi.
    await aller("Réglages");
    await page.getByRole("link", { name: "Données officielles" }).click();
    await expect(page.getByText("13 produits, données du 23/12/2026, 1 mélange écarté")).toBeVisible();
    await page.getByRole("button", { name: "Mettre à jour les données" }).click();
    await expect(page.getByText(/campagnes 2026, 2025/)).toBeVisible();
    await expect(page.getByText("43 stades BBCH")).toBeVisible();
    await expect(page.getByText(/^34\s969 communes$/)).toBeVisible();
    await photo("10-referentiels");

    await aller("Produits");
    await expect(page.getByText(/produits professionnels autorisés sur vigne/)).toBeVisible();
    const recherche = page.getByRole("searchbox", { name: "Rechercher un produit" });
    await recherche.fill("koside");
    await expect(page.getByText("Aucun nom exact. Noms ressemblants")).toBeVisible();
    await recherche.fill("nemasol");
    // PRO-3 : tout le catalogue est cherché, sans case à cocher.
    await expect(page.getByRole("checkbox")).toHaveCount(0);
    await expect(page.getByText("Retiré le 21/11/2018")).toBeVisible();
    await recherche.fill("20");
    await expect(page.getByRole("link", { name: /NATIVO/ })).toBeVisible();
    await photo("11-produits");
    await recherche.fill("kocide");
    await expect(page.getByRole("link", { name: /KOCIDE/ })).toBeVisible();

    // PRO-2 : pendant une recherche, les résultats précédents ne sont plus proposés.
    let repondre = () => {};
    const attente = new Promise<void>((ok) => (repondre = ok));
    await page.route("**/api/produits?*", async (route) => {
      await attente;
      await route.continue();
    });
    await recherche.fill("thiovit");
    await expect(page.getByRole("link", { name: /KOCIDE/ })).toHaveCount(0);
    await expect(page.getByRole("status")).toHaveText("Recherche…");
    repondre();
    await page.getByRole("link", { name: /THIOVIT JET/ }).click();

    await expect(page.getByRole("heading", { name: "THIOVIT JET MICROBILLES" })).toBeVisible();
    await expect(page.getByRole("row", { name: /Excoriose 12,5\skg\/ha Biocontrôle/ })).toBeVisible();
    await expect(page.getByText("vérifiez l'étiquette")).toBeVisible();
    // PRO-7 : délai de rentrée et ZNT.
    await expect(page.getByText("6 heures", { exact: true })).toBeVisible();
    await expect(page.getByText(/ZNT de 5 m aux points d'eau/).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "arrêté du 4 mai 2017" })).toBeVisible();
    await photo("12-fiche");
    // PRO-8 : gardé depuis la fiche ou la recherche, retrouvé sans rien taper.
    await page.getByRole("button", { name: "Ajouter THIOVIT JET MICROBILLES à mes produits" }).click();
    await expect(page.getByRole("button", { name: "Retirer THIOVIT JET MICROBILLES de mes produits" })).toBeVisible();
    await page.goBack();
    await expect(recherche).toHaveValue("thiovit");
    await recherche.fill("kocide");
    await page.getByRole("button", { name: "Ajouter KOCIDE 2000 à mes produits" }).click();
    await expect(page.getByRole("button", { name: "Retirer KOCIDE 2000 de mes produits" })).toBeVisible();
    await photo("13-recherche-favori");
    await recherche.fill("");
    await expect(page.locator(".resultats a strong")).toHaveText(["KOCIDE 2000", "THIOVIT JET MICROBILLES"]);
    await photo("13-mes-produits");
    await page.getByRole("button", { name: "Retirer KOCIDE 2000 de mes produits" }).click();
    await expect(page.locator(".resultats a strong")).toHaveText(["THIOVIT JET MICROBILLES"]);
    await recherche.fill("cazoflinma");
    await page.getByRole("link", { name: /CAZOFLINMA/ }).click();
    await page.getByRole("link", { name: "AMM 2090063" }).click();
    await expect(page.getByRole("heading", { name: "NATIVO" })).toBeVisible();
    await expect(page.getByText("48 heures", { exact: true })).toBeVisible();
    await expect(page.getByText(/gardez en vigne 20 m si une de ses substances est un perturbateur/)).toBeVisible();
    // PRO-7 : les consignes de protection des personnes sont repliées, mais accessibles.
    await page.getByText("Équipements de protection et emploi").click();
    await expect(page.getByText(/Gants en nitrile/).first()).toBeVisible();
    await expect(page.getByText("En revenant dans la parcelle")).toBeVisible();
    await photo("14-fiche-48-heures");
    expect(erreurs).toEqual([]);
  });
}
