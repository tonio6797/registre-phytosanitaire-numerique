import type { Locator, Page } from "@playwright/test";
import { preparer } from "./preparer";
import { expect, test } from "./serveur";

const DOSSIERS = "../backend/tests/fixtures/telepac";
const TUILE = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==",
  "base64",
);

/** Position à l'écran d'un point de la carte cadrée sur la seule parcelle affichée, ou son centre. */
async function centreDeLaCarte(page: Page) {
  const cadre = page.locator(".carte-cadre[data-prete=true]");
  await expect(cadre).toBeVisible();
  await cadre.scrollIntoViewIfNeeded();
  const boite = (await cadre.boundingBox())!;
  return { x: boite.x + boite.width / 2, y: boite.y + boite.height / 2 };
}

const ECRANS = {
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
};

/** Règle l'écran, remplace les tuiles de l'IGN et note ce qui sort ou ce qui casse. */
async function surveiller(page: Page, ecran: keyof typeof ECRANS) {
  const taille = ECRANS[ecran];
  const erreurs: string[] = [];
  page.on("pageerror", (e) => erreurs.push(e.message));
  page.on("console", (m) => {
    if (m.type() === "error" && /Content Security|violates/.test(m.text())) erreurs.push(m.text());
  });
  // Aucune adresse extérieure, sauf le fond de carte de l'IGN, remplacé ici.
  const exterieur = new Set<string>();
  const cadastre = { tuiles: 0, panne: false };
  await page.route(/^https:\/\//, async (route) => {
    exterieur.add(new URL(route.request().url()).host);
    if (route.request().url().includes("CADASTRALPARCELS")) {
      cadastre.tuiles++;
      if (cadastre.panne) return route.abort();
    }
    await route.fulfill({
      contentType: "image/png",
      headers: { "Access-Control-Allow-Origin": "*" },
      body: TUILE,
    });
  });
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
  const verifier = () => {
    expect([...exterieur]).toEqual(["data.geopf.fr"]);
    expect(erreurs).toEqual([]);
  };
  await page.setViewportSize(taille);
  return { photo, aller, cadastre, verifier };
}

for (const ecran of ["telephone", "ordinateur"] as const) {
  test(`PAR-1 à PAR-4 et PAR-11, importer et choisir sur ${ecran}`, async ({ page, instance }) => {
    const { photo, aller, cadastre: ign, verifier } = await surveiller(page, ecran);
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

    // Mauvais fichier : le message dit lequel prendre.
    await aller("Parcelles");
    await page.getByRole("link", { name: "Importer un dossier Telepac" }).click();
    const fichier = page.getByLabel("Fichier XML de Telepac");
    await fichier.setInputFiles({ name: "x.zip", mimeType: "application/zip", buffer: Buffer.from("PK\x03\x04") });
    await expect(page.getByRole("alert")).toContainText("Export dossier complet (XML)");

    // Premier import : aperçu, nom, validation.
    await fichier.setInputFiles(`${DOSSIERS}/dossier_2026.xml`);
    await expect(page.getByText("4 parcelles, 146,20 a")).toBeVisible();
    await expect(page.getByText("La PAC retient 35,00 a")).toBeVisible();
    await page.getByText("Non importées (1)").click();
    await expect(page.getByText("culture BTH, hors vigne")).toBeVisible();
    await page.getByRole("listitem").filter({ hasText: "Îlot 12, parcelle 1" }).getByRole("textbox").fill("Clos du Haut");
    await page.getByRole("listitem").filter({ hasText: "Îlot 14, parcelle 1" }).getByRole("textbox").fill("Bande");
    // PACAGE du dossier : proposé, repris seulement si on le coche.
    const pacage = page.getByRole("checkbox", { name: /numéro PACAGE.*021000001/ });
    await expect(pacage).not.toBeChecked();
    await pacage.check();
    await photo("20-import");
    // Le bouton est avant la liste. Il reste visible avec la carte en bas de page.
    const importer = page.getByRole("button", { name: "Importer 4 parcelles" });
    const haut = async (l: Locator) => (await l.boundingBox())!.y;
    await page.evaluate(() => window.scrollTo(0, 0));
    expect(await haut(importer)).toBeLessThan(await haut(page.getByText("Îlot 12, parcelle 1", { exact: true })));
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await page.getByText("Non importées (1)").scrollIntoViewIfNeeded();
    await page.mouse.wheel(0, 5000);
    await expect(importer).toBeInViewport({ ratio: 0.99 });
    await expect(page.locator(".carte-cadre")).toBeInViewport({ ratio: 0.99 });
    if (process.env.PHOTOS) await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-20-bas.png` });
    await importer.click();
    await expect(page.getByRole("status").filter({ hasText: "4 parcelles, 146,20 a" })).toBeVisible();
    await expect(page.getByText("Clos du Haut")).toBeVisible();

    // Choisir dans la liste cadre la carte dessus. Toucher la carte ne la déplace pas.
    const bande = page.getByRole("checkbox", { name: /Bande/ });
    await expect(page.locator(".carte-cadre[data-prete=true]")).toBeVisible();
    await bande.check();
    await page.waitForTimeout(1000);
    const cible = await centreDeLaCarte(page);
    await photo("21-zoom");
    await page.mouse.click(cible.x, cible.y);
    await expect(bande).not.toBeChecked();
    await page.waitForTimeout(1000);
    await page.mouse.click(cible.x, cible.y);
    await expect(bande).toBeChecked();

    // PAR-4 : le cadastre se pose sur la photo ou le plan, seulement à la demande.
    const cadastre = page.getByRole("button", { name: "Cadastre" });
    expect(ign.tuiles).toBe(0);
    await cadastre.click();
    await expect(cadastre).toHaveAttribute("aria-pressed", "true");
    await expect.poll(() => ign.tuiles).toBeGreaterThan(0);
    await photo("21-cadastre");
    await page.getByRole("button", { name: "Plan" }).click();
    await expect(cadastre).toHaveAttribute("aria-pressed", "true");
    // Sa panne se dit, sans faire croire que le fond manque.
    ign.panne = true;
    await page.getByRole("button", { name: "Agrandir" }).click();
    await expect(page.getByText("Carte fournie par l'IGN. Pour l'afficher, l'application lui envoie la position de la zone affichée, rien d'autre de votre registre. Cadastre indisponible.")).toBeVisible();
    await cadastre.click();
    await page.getByRole("button", { name: "Photo" }).click();
    await bande.uncheck();

    // PAR-11 : filtrer agit sur la liste et le compteur, sans perdre la sélection.
    await bande.check();
    await page.getByText("Filtrer les parcelles").click();
    await page.getByLabel("Culture", { exact: true }).selectOption({ label: "Raisin de table (1)" });
    await expect(page.locator(".parcelles input[type=checkbox]")).toHaveCount(1);
    await expect(page.getByText("Sélection : 1 parcelle, 7,20 a, dont 1 hors du filtre")).toBeVisible();
    await page.getByRole("button", { name: "Tout sélectionner (1)" }).click();
    await expect(page.getByText("Sélection : 2 parcelles, 27,20 a, dont 1 hors du filtre")).toBeVisible();
    await photo("21-filtres");
    // Les autres listes ne proposent plus que ce qui reste possible.
    await expect(page.getByLabel("Commune", { exact: true }).locator("option")).toHaveText([
      "Toutes (1)",
      /\(1\)$/,
    ]);
    await expect(page.getByLabel("Culture", { exact: true }).locator("option").first()).toHaveText("Toutes (4)");
    await page.getByRole("button", { name: "Tout désélectionner" }).click();
    await page.getByLabel("Surface minimale, en ares").fill("900");
    await expect(page.getByText("Aucune parcelle ne correspond.")).toBeVisible();
    await page.getByRole("button", { name: "Effacer les filtres" }).click();
    await expect(page.locator(".parcelles input[type=checkbox]")).toHaveCount(4);
    await page.getByText("Filtrer les parcelles").click();

    verifier();
  });

  test(`PAR-3 à PAR-10, modifier et réimporter sur ${ecran}`, async ({ page, instance }) => {
    const { photo, verifier } = await surveiller(page, ecran);
    await preparer(page, instance.adresse, { noms: { "12-1": "Clos du Haut", "14-1": "Bande" }, pacage: true });
    await page.goto(`${instance.adresse}/parcelles`);

    const ligne = (nom: string) => page.locator("ul.parcelles > li").filter({ hasText: nom });
    await expect(ligne("Clos du Haut")).toContainText("Agriculture biologique");
    // Un groupe depuis la liste, puis en un geste.
    await page.getByRole("checkbox", { name: /Clos du Haut/ }).check();
    await page.getByRole("checkbox", { name: /Bande/ }).check();
    await expect(page.getByText("Sélection : 2 parcelles, 87,20 a")).toBeVisible();
    await page.getByRole("link", { name: "Créer un groupe" }).click();
    await page.getByLabel("Nom du groupe").fill("Riesling");
    await page.getByRole("button", { name: "Enregistrer le groupe" }).click();
    await page.getByRole("button", { name: "Riesling (2)" }).click();
    await expect(page.getByText("Sélection : 2 parcelles")).toBeVisible();
    await expect(page.locator(".carte-cadre[data-prete=true]")).toBeVisible();
    await photo("21-parcelles");

    // PAR-9, PAR-11 : le groupe limite aussi la liste et les filtres. Tout réafficher garde la sélection.
    const riesling = page.getByRole("button", { name: "Riesling (2)" });
    const lignes = page.locator(".parcelles input[type=checkbox]");
    await expect(riesling).toHaveAttribute("aria-pressed", "true");
    await expect(lignes).toHaveCount(2);
    await page.getByText("Filtrer les parcelles").click();
    await expect(page.getByLabel("Conduite", { exact: true }).locator("option").first()).toHaveText("Toutes (2)");
    await page.getByRole("button", { name: "Effacer les filtres" }).click();
    await page.getByText("Filtrer les parcelles").click();
    await expect(lignes).toHaveCount(4);
    await expect(page.getByText("Sélection : 2 parcelles, 87,20 a")).toBeVisible();
    await riesling.click();
    await riesling.click();
    await expect(page.getByText("4 parcelles, 146,20 a")).toBeVisible();

    // Correction d'une surface, sur la fiche d'une parcelle déclarée.
    await page.getByRole("link", { name: "Modifier Îlot 12, parcelle 2" }).click();
    // PAR-3 : les surfaces sont ensemble, et celle qui sert est cochée.
    await expect(page.getByRole("radio", { name: /Contour Telepac 39,00\sa/ })).toBeChecked();
    await expect(page.getByText(/la PAC retient 35,00\sa pour les aides/)).toBeVisible();
    await page.getByRole("radio", { name: /Autre surface/ }).check();
    await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
    await expect(page.getByText("Indiquez la surface en ares.")).toBeVisible();
    await page.getByLabel("Surface plantée, en ares").fill("35");
    await page.getByRole("radio", { name: /Vigne sans production/ }).check();
    await page.getByRole("checkbox", { name: /agriculture biologique/ }).uncheck();
    await photo("22-fiche");
    await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
    await expect(page.getByText("4 parcelles, 142,20 a")).toBeVisible();
    await expect(ligne("Îlot 12, parcelle 2")).toContainText("35,00 a");

    // Plusieurs parcelles d'un coup : seule la conduite change.
    await page.getByRole("button", { name: "Riesling (2)" }).click();
    await page.getByRole("link", { name: "Modifier la sélection" }).click();
    await page.getByRole("button", { name: "Modifier 2 parcelles" }).click();
    await expect(page.getByRole("alert")).toContainText("Choisissez ce qu'il faut changer");
    await page.getByRole("radio", { name: "Non bio" }).check();
    await photo("22-selection");
    await page.getByRole("button", { name: "Modifier 2 parcelles" }).click();
    await expect(ligne("Clos du Haut")).toContainText("80,00 a");
    await expect(ligne("Bande")).toContainText("7,20 a");
    await expect(page.locator("ul.parcelles").getByText("Agriculture biologique")).toHaveCount(0);

    // Parcelle hors PAC, placée en touchant la carte.
    await page.getByRole("link", { name: "Ajouter une parcelle à la main" }).click();
    await page.getByLabel("Nom", { exact: true }).fill("Vigne de la gare");
    await page.getByLabel("Surface plantée, en ares").fill("12");
    const centre = await centreDeLaCarte(page);
    await page.mouse.click(centre.x, centre.y);
    await expect(page.getByLabel("Latitude")).toHaveValue(/^47\.02\d+$/);
    await expect(page.getByLabel("Longitude")).toHaveValue(/^4\.84\d+$/);
    // 21200 est le code postal de Beaune, et le code INSEE d'une autre commune.
    const commune = page.getByRole("combobox", { name: "Commune" });
    await commune.fill("21200");
    await expect(page.getByText("mais aussi un code postal. Choisissez la commune.")).toBeVisible();
    await photo("23-commune");
    await page.getByRole("option", { name: /^Beaune/ }).click();
    await expect(commune).toHaveValue("21054");
    await expect(page.getByText("Commune : Beaune.")).toBeVisible();
    await photo("23-hors-pac");
    await page.getByRole("button", { name: "Enregistrer la parcelle" }).click();
    await expect(page.getByText("5 parcelles, 154,20 a")).toBeVisible();

    // La carte et la liste partagent la même sélection.
    const milieu = await centreDeLaCarte(page);
    await page.waitForTimeout(500);
    await page.mouse.click(milieu.x, milieu.y);
    await expect(page.getByRole("checkbox", { name: /Vigne de la gare/ })).toBeChecked();

    // Campagne suivante : doute à trancher, parcelle absente gardée.
    await page.getByRole("link", { name: "Importer un dossier Telepac" }).click();
    await page.getByLabel("Fichier XML de Telepac").setInputFiles(`${DOSSIERS}/dossier_2027.xml`);
    await expect(page.getByText("Modifiée : était l'îlot 12, parcelle 1.")).toBeVisible();
    await expect(page.getByRole("checkbox", { name: /numéro PACAGE/ })).toHaveCount(0);
    await page.getByRole("button", { name: "Importer 5 parcelles" }).click();
    await expect(page.getByRole("alert")).toContainText("Dites d'abord");
    await page.getByRole("listitem").filter({ hasText: "Îlot 14, parcelle 1" }).getByLabel("Non, c'est une nouvelle").check();
    await page.getByRole("listitem").filter({ hasText: "Îlot 14, parcelle 2" }).getByLabel("Oui, c'est « Bande »").check();
    await expect(page.getByLabel("Garder « Bande »")).toHaveCount(0);
    await expect(page.getByRole("alert")).toHaveCount(0);
    const coupee = page.getByRole("listitem").filter({ hasText: "Îlot 14, parcelle 2" });
    await expect(coupee.getByRole("textbox")).toHaveValue("Bande");
    await photo("24-import-suivant");
    await page.getByRole("button", { name: "Importer 5 parcelles" }).click();
    await expect(page.getByLabel("Campagne", { exact: true })).toHaveValue("2027");
    // PAR-6 : le nom suit la parcelle reconnue.
    await page.getByRole("link", { name: "Modifier Bande" }).click();
    await expect(page.getByText("Îlot 14, parcelle 2").first()).toBeVisible();
    await page.goBack();
    await expect(ligne("Bande")).toBeVisible();
    await page.getByText("Parcelles retirées (1)").click();
    await expect(page.getByText("Îlot 20, parcelle 1").first()).toBeVisible();
    await page.getByLabel("Campagne", { exact: true }).selectOption("2026");
    await expect(page.getByText("5 parcelles, 154,20 a")).toBeVisible();

    // PAR-9 : changer de campagne libère le groupe, qui pourrait n'y avoir aucune parcelle.
    const groupe = page.getByRole("button", { name: /^Riesling/ });
    // ADM-13 : une campagne passée se voit, et ce qu'on y corrige vaut pour la suite.
    await expect(page.getByText("Campagne passée.")).toBeVisible();
    await page.getByRole("link", { name: "Modifier Bande" }).click();
    await expect(page.getByText("Vous modifiez une campagne passée, 2026.")).toBeVisible();
    await photo("25-campagne-passee");
    await page.goBack();
    await groupe.click();
    await expect(page.getByText("Sélection : 2 parcelles")).toBeVisible();
    await page.getByLabel("Campagne", { exact: true }).selectOption("2027");
    await expect(groupe).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByRole("button", { name: "Effacer les filtres" })).toHaveCount(0);
    await page.getByLabel("Campagne", { exact: true }).selectOption("2026");
    await expect(page.getByText("5 parcelles, 154,20 a")).toBeVisible();

    // PAR-13 : supprimer une parcelle créée par erreur, puis un groupe.
    await page.getByRole("link", { name: "Modifier Vigne de la gare" }).click();
    await page.getByRole("button", { name: "Supprimer la parcelle" }).click();
    await photo("25-suppression");
    await page.getByRole("button", { name: "Supprimer", exact: true }).click();
    await expect(page.getByText("4 parcelles, 142,20 a")).toBeVisible();
    await page.getByText("Modifier ou supprimer un groupe (1)").click();
    await page.getByRole("link", { name: "Riesling" }).click();
    await page.getByRole("button", { name: "Supprimer le groupe" }).click();
    await page.getByRole("button", { name: "Supprimer", exact: true }).click();
    await expect(page.getByText("4 parcelles, 142,20 a")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Riesling/ })).toHaveCount(0);

    verifier();
  });
}
