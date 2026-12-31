import { execFileSync } from "node:child_process";
import { resolve } from "node:path";
import { preparer } from "./preparer";
import { expect, test } from "./serveur";

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`PAR-14, cépages du casier viticole sur ${ecran}`, async ({ page, instance }) => {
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
    await page.setViewportSize(taille);
    await preparer(page, instance.adresse);
    await page.goto(`${instance.adresse}/parcelles`);
    await page.getByRole("link", { name: "Cépages" }).click();

    // Le fichier est lu et montré, rien n'est écrit.
    const fichier = page.getByLabel("Fichier CSV du parcellaire planté");
    await fichier.setInputFiles({ name: "x.xlsx", mimeType: "application/zip", buffer: Buffer.from("PK\x03\x04") });
    await expect(page.getByRole("alert")).toContainText("classeur Excel");
    await fichier.setInputFiles("../backend/tests/fixtures/cvi/parcellaire.csv");
    await expect(page.getByText(/^Première ligne lue : Beaune, section 0A, n° 0012, Pinot noir N/)).toBeVisible();
    await expect(page.getByLabel("Cépage", { exact: true })).toHaveValue("5");
    await expect(page.getByText(/^4 plantations, 65,12\sa au total\.$/)).toBeVisible();
    await expect(page.getByText("1 ligne sans cépage : ignorée.")).toBeVisible();
    await expect(page.getByText(/resteront vides : abc/)).toBeVisible();
    await photo("40-cepages-colonnes");
    await page.getByLabel("Unité des surfaces").selectOption("a");
    await expect(page.getByText(/^4 plantations, 0,65\sa au total\.$/)).toBeVisible();
    await page.getByLabel("Unité des surfaces").selectOption("ha");
    await page.getByLabel("Cépage", { exact: true }).selectOption("");
    await expect(page.getByText("Aucun cépage lu.")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Importer \d/ })).toHaveCount(0);
    await page.getByLabel("Cépage", { exact: true }).selectOption("5");
    await page.getByRole("button", { name: "Importer 4 plantations" }).click();
    await expect(page.getByText("4 plantations importées, dont 0 déjà rattachées.")).toBeVisible();

    // Deux cépages sur la même référence : ensemble, puis un par un.
    await expect(page.getByText("4 plantations à rattacher sur 4.")).toBeVisible();
    const ensemble = page.getByLabel("Parcelle, Beaune, section 0A, n° 0012");
    const choisie = await ensemble.locator("option").nth(1).getAttribute("value");
    const nom = (await ensemble.locator("option").nth(1).innerText()).replace(/ \(.*/, "");
    await ensemble.selectOption(choisie);
    await expect(page.getByText("2 plantations à rattacher sur 4.")).toBeVisible();
    await photo("41-cepages-rattacher");
    // La carte ne vise plus le groupe une fois les cépages séparés.
    await page.getByRole("button", { name: "Voir sur la carte, Beaune, section 0A, n° 0012" }).click();
    const etat = page.getByRole("status").filter({ hasText: "section 0A, n° 0012 : " });
    await expect(etat).toBeVisible();
    await page.getByRole("button", { name: "Rattacher chaque cépage à part" }).click();
    await expect(etat).toHaveCount(0);
    await page.getByLabel(/^Chardonnay B,/).selectOption("");
    await expect(page.getByText("3 plantations à rattacher sur 4.")).toBeVisible();
    await page.getByLabel(/^Chardonnay B,/).selectOption(choisie);
    await expect(page.getByText("2 plantations à rattacher sur 4.")).toBeVisible();

    // La parcelle porte ses cépages, et le filtre les connaît.
    await page.getByRole("link", { name: "Parcelles" }).last().click();
    await page.getByText("Filtrer les parcelles").click();
    await page.getByLabel("Cépage").selectOption("Chardonnay B");
    await expect(page.locator("ul.parcelles > li label")).toHaveCount(1);
    await expect(page.locator("ul.parcelles > li")).toContainText("Pinot noir N, Chardonnay B");
    // Le lieu-dit du casier filtre aussi, à côté des cépages.
    await page.getByLabel("Cépage").selectOption("");
    await page.getByLabel("Lieu-dit", { exact: true }).selectOption("Les Essais");
    await expect(page.locator("ul.parcelles > li label")).toHaveCount(1);
    // PAR-14 : une donnée par ligne, la commune et le lieu-dit d'abord.
    const lignes = page.locator("ul.parcelles > li .aide .ligne");
    await expect(lignes.first()).toHaveText("Commune 21999 - Les Essais");
    await expect(lignes.nth(1)).toHaveText(/^\d+,\d\d\sa$/);
    await expect(lignes.nth(2)).toHaveText("Pinot noir N, Chardonnay B");
    await photo("42-parcelles-cepage");
    await page.getByRole("link", { name: `Modifier ${nom}` }).click();
    await expect(page.getByText(/Chardonnay B, 10,00\sa, planté en 2004\/2005, Les Essais/)).toBeVisible();

    // PAR-16 : l'écart avec le casier se voit, et sa surface se reprend d'un geste.
    await page.goBack();
    await expect(page.getByText("1 parcelle : la surface diffère de celle du casier viticole.")).toBeVisible();
    await page.getByRole("link", { name: "Comparer les surfaces" }).click();
    await expect(page.getByText(/Casier viticole : 35,12\sa, soit/)).toBeVisible();
    const reprise = page.getByRole("button", { name: "Reprendre 1 surface du casier" });
    await expect(reprise).toHaveCount(0);
    await page.getByRole("button", { name: "Tout sélectionner (1)" }).click();
    await photo("47-surfaces-casier");
    await reprise.click();
    await expect(page.locator("ul.parcelles > li").filter({ hasText: "Les Essais" })).toContainText(/35,12\sa/);
    await expect(page.getByRole("link", { name: "Comparer les surfaces" })).toHaveCount(0);

    // PAR-16 : la fiche dit d'où vient la surface, et permet de revenir au contour.
    await page.getByRole("link", { name: `Modifier ${nom}` }).click();
    await expect(page.getByRole("radio", { name: /Casier viticole 35,12\sa/ })).toBeChecked();
    await photo("48-fiche-surfaces");
    await page.getByRole("radio", { name: /Contour Telepac/ }).check();
    await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
    await expect(page.getByRole("link", { name: "Comparer les surfaces" })).toBeVisible();
    await page.getByRole("link", { name: `Modifier ${nom}` }).click();
    await expect(page.getByRole("radio", { name: /Contour Telepac/ })).toBeChecked();
    await page.getByRole("radio", { name: /Casier viticole/ }).check();
    await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
    await expect(page.locator("ul.parcelles > li").filter({ hasText: "Les Essais" })).toContainText(/35,12\sa/);
    expect(erreurs).toEqual([]);
  });

  test(`PAR-15, rattacher d'après le cadastre sur ${ecran}`, async ({ page, instance }) => {
    const casier = execFileSync(resolve("../backend/.venv/bin/python"), ["-m", "tests.faux_ministere", "casier"], {
      cwd: "../backend",
    });
    await page.route(/^https:\/\//, (route) => route.abort());
    await page.setViewportSize(taille);
    await preparer(page, instance.adresse);
    await page.goto(`${instance.adresse}/parcelles/cepages`);
    await page
      .getByLabel("Fichier CSV du parcellaire planté")
      .setInputFiles({ name: "casier.csv", mimeType: "text/csv", buffer: casier });
    // La méthode, ses limites et ce qui part sont dits avant l'import.
    const avertissement = page.getByRole("status").filter({ hasText: "des erreurs sont possibles" });
    await expect(avertissement).toContainText("cadastre.data.gouv.fr");
    await expect(page.getByLabel("Proposer les rattachements d'après le cadastre")).toBeChecked();
    if (process.env.PHOTOS)
      await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-43-cadastre-import.png`, fullPage: true });
    await page.getByRole("button", { name: "Importer 6 plantations" }).click();

    await expect(page.getByText(/3 rattachements proposés d'après le cadastre, dont 1 à vérifier/)).toBeVisible();
    await expect(page.getByText("Plan cadastral indisponible pour : COMMUNE SANS PLAN")).toBeVisible();
    await expect(page.getByText("6 plantations à rattacher sur 6.")).toBeVisible();
    // La douteuse passe en tête.
    await expect(page.locator(".fiches li").first()).toContainText("À vérifier.");
    const trop = await page.evaluate(
      () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
    );
    expect(trop).toBe(0);
    if (process.env.PHOTOS)
      await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-44-cadastre-propositions.png`, fullPage: true });

    // La carte montre la parcelle de la ligne choisie. La toucher permet aussi de rattacher.
    const cadre = page.locator(".carte-cadre[data-prete=true]");
    await expect(cadre).toBeVisible();
    const etat = page.getByRole("status").filter({ hasText: /n° 000\d : / });
    await page.getByRole("button", { name: "Choisir sur la carte, BEAUNE, section 0A, n° 0003" }).click();
    await expect(etat).toContainText("touchez sa parcelle sur la carte");
    // La consigne se voit sans faire défiler, et rien ne s'enregistre avant d'avoir touché une parcelle.
    await expect(etat).toBeInViewport({ ratio: 1 });
    const confirmer = page.getByRole("button", { name: "Rattacher à cette parcelle" });
    await expect(confirmer).toBeInViewport({ ratio: 1 });
    await expect(confirmer).toHaveAttribute("aria-disabled", "true");
    // PAR-15 : son contour au cadastre est tracé, même sans proposition. À défaut, c'est dit.
    await expect(page.getByText("En pointillés : son contour au cadastre.")).toBeVisible();
    await page.getByRole("button", { name: "Choisir sur la carte, BEAUNE, section 0A, n° 0004" }).click();
    await expect(page.getByText("Son contour n'a pas été trouvé au cadastre.")).toBeVisible();
    const voir = page.getByRole("button", { name: "Voir sur la carte, BEAUNE, section 0A, n° 0002" });
    await voir.click();
    await expect(voir).toHaveAttribute("aria-pressed", "true");
    await expect(etat).toContainText("(proposée)");
    await page.waitForTimeout(1000);
    if (process.env.PHOTOS)
      await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-45-cadastre-carte.png` });
    const boite = (await cadre.boundingBox())!;
    await page.mouse.click(boite.x + boite.width / 2, boite.y + boite.height / 2);
    await confirmer.click();
    await expect(page.getByText("5 plantations à rattacher sur 6.")).toBeVisible();
    await expect(confirmer).toHaveAttribute("aria-disabled", "true");

    // Écarter une proposition, puis valider les autres.
    const douteuse = page.getByLabel("Parcelle, BEAUNE, section 0A, n° 0002");
    await expect(douteuse).not.toHaveValue("");
    await douteuse.selectOption("");
    // PAR-15 : une référence sans proposition, choisie à la main, compte aussi et se dit déjà enregistrée.
    await expect(page.getByRole("button", { name: "Valider les 2 rattachements" })).toBeVisible();
    const sansProposition = page.getByLabel("Parcelle, BEAUNE, section 0A, n° 0003");
    await sansProposition.selectOption(await sansProposition.locator("option").nth(1).getAttribute("value"));
    const aLaMain = page.locator(".fiches li").filter({ hasText: "section 0A, n° 0003" });
    await expect(aLaMain.getByText("Enregistré.", { exact: true })).toBeVisible();
    await expect(page.getByText("2 proposés d'après le cadastre, 1 déjà enregistré.")).toBeVisible();
    const validation = page.getByRole("button", { name: "Valider les 3 rattachements" });
    await validation.scrollIntoViewIfNeeded();
    if (process.env.PHOTOS) await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-46-cadastre-valider.png` });
    await validation.click();
    await expect(page.getByText("3 plantations à rattacher sur 6.")).toBeVisible();
    // Après validation, chaque choix se change encore.
    const nette = page.getByLabel("Parcelle, BEAUNE, section 0A, n° 0001");
    const autre = await nette.locator("option").nth(2).getAttribute("value");
    await nette.selectOption(autre);
    await page.reload();
    await expect(nette).toHaveValue(autre!);
    await expect(page.getByRole("button", { name: "Proposer d'après le cadastre" })).toBeVisible();
  });
}
