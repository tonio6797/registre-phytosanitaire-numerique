import type { Page } from "@playwright/test";
import { expect, test } from "./serveur";

const PHRASE = "vendange tardive 2027";

async function sansDebordement(page: Page) {
  const trop = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  );
  expect(trop, `débordement horizontal sur ${page.url()}`).toBe(0);
}

async function menu(page: Page, nom: string) {
  const bouton = page.getByRole("button", { name: "Menu" });
  if (await bouton.isVisible()) await bouton.click();
  await page.getByRole("navigation", { name: "Principale" }).getByRole("link", { name: nom }).click();
}

async function reglages(page: Page, nom: string) {
  await menu(page, "Réglages");
  await page.getByRole("navigation", { name: "Rubriques" }).getByRole("link", { name: nom }).click();
  await expect(page.getByRole("heading", { name: nom, exact: true })).toBeInViewport();
}

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`ADM-1 à ADM-8 et ADM-10, installation sur ${ecran}`, async ({ page, instance }) => {
    const erreurs: string[] = [];
    page.on("console", (m) => {
      if (m.type() === "error" && !/status of (4\d\d|503)/.test(m.text())) erreurs.push(m.text());
    });
    page.on("pageerror", (e) => erreurs.push(e.message));
    const photo = async (nom: string) => {
      await sansDebordement(page);
      if (process.env.PHOTOS)
        await page.screenshot({ path: `${process.env.PHOTOS}/${ecran}-${nom}.png`, fullPage: true });
    };
    await page.setViewportSize(taille);
    await page.goto(instance.adresse);

    // Première installation
    await expect(page.getByRole("heading", { name: "Première installation" })).toBeVisible();
    await expect(page.getByText("dans les 15 minutes après le démarrage")).toBeVisible();
    await page.getByLabel("Nom et prénom").fill("Claire Martin");
    await page.getByLabel("Identifiant").fill("claire");
    await page.getByLabel("Mot de passe").fill("court");
    await page.getByRole("button", { name: "Créer le compte exploitant" }).click();
    await expect(page.getByLabel("Mot de passe")).toBeFocused();
    await expect(page.getByRole("alert")).toContainText("au moins 12 caractères");
    await photo("1-installation");
    await page.getByLabel("Mot de passe").fill(PHRASE);
    await page.getByRole("button", { name: "Créer le compte exploitant" }).click();

    // Établissement : une erreur ne vide pas la saisie
    await expect(page.getByRole("heading", { name: "Votre exploitation" })).toBeVisible();
    await menu(page, "Réglages");
    await expect(page.getByText("Aucun établissement")).toBeVisible();
    await photo("2-vide");
    await page.getByRole("link", { name: "Ajouter un établissement" }).click();
    await page.getByLabel("Nom", { exact: true }).fill("Domaine des Essais");
    await page.getByLabel("SIRET", { exact: true }).fill("732 829 320 000");
    await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
    await expect(page.getByRole("alert")).toContainText("Il en manque 2.");
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue("Domaine des Essais");
    const [message, barre] = await Promise.all([
      page.getByRole("alert").boundingBox(),
      page.locator(".barre-action").boundingBox(),
    ]);
    if (taille.width < 720) expect(message!.y + message!.height).toBeLessThanOrEqual(barre!.y);
    await photo("3-erreur");
    await page.getByLabel("SIRET", { exact: true }).fill("732 829 320 00074");
    await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
    await expect(page.getByText("732 829 320 00074")).toBeVisible();
    await photo("4-etablissements");

    // ADM-5 : recherche au fil de la frappe, au clavier puis au toucher
    const demandes: string[] = [];
    let repondre = () => {};
    await page.route("**/api/entreprises?*", async (route) => {
      const q = new URL(route.request().url()).searchParams.get("q")!;
      demandes.push(q);
      if (q === "panne") {
        const message = "L'annuaire des entreprises ne répond pas. Remplissez les champs à la main.";
        await route.fulfill({ status: 503, json: { message, champ: null } });
        return;
      }
      if (q === "eta des lents") await new Promise<void>((ok) => (repondre = ok));
      const commun = {
        enseigne: null,
        adresse: "1 RUE DU PRESSOIR",
        code_postal: "67000",
        commune: "STRASBOURG",
        siege: null,
        forme_juridique: "EARL",
        numero_tva: "FR39356000000",
        code_naf: "01.21Y",
        ouvert: true,
      };
      await route.fulfill({
        json: [
          { siret: "35600000000048", nom: "ETA DES COTEAUX", ...commun },
          { siret: "35600000000001", nom: "ETA DU VIGNOBLE", ...commun },
        ],
      });
    });
    await page.getByRole("link", { name: "Ajouter un établissement" }).click();
    const recherche = page.getByRole("combobox", { name: "Rechercher l'entreprise" });
    await recherche.pressSequentially("panne", { delay: 30 });
    await expect(page.getByText("Remplissez les champs à la main")).toBeVisible();
    expect(demandes, "une seule demande après la frappe").toEqual(["panne"]);
    await recherche.fill("eta des");
    await expect(page.getByRole("main").getByRole("option")).toHaveCount(2);
    await photo("8-recherche");
    // Pendant une nouvelle recherche, les anciennes propositions ne peuvent plus être choisies.
    await recherche.fill("eta des lents");
    await expect(page.getByText("Recherche…")).toBeVisible();
    expect(await page.getByRole("main").getByRole("option").count()).toBe(0);
    await expect.poll(() => demandes.at(-1)).toBe("eta des lents");
    expect(await page.getByRole("main").getByRole("option").count()).toBe(0);
    repondre();
    await expect(page.getByRole("main").getByRole("option")).toHaveCount(2);
    await recherche.press("ArrowDown");
    await recherche.press("ArrowDown");
    await recherche.press("Enter");
    await expect(page.getByLabel("SIRET", { exact: true })).toHaveValue(/00001$/);
    await recherche.fill("eta des");
    await page.getByRole("option", { name: /COTEAUX/ }).click();
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue("ETA DES COTEAUX");
    await expect(page.getByRole("main").getByRole("option")).toHaveCount(0);
    await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
    await expect(page.getByText("356 000 000 00048")).toBeVisible();

    // ADM-6 : coordonnées remplies par la recherche, puis complétées à la main
    await expect(page.getByText("1 RUE DU PRESSOIR, 67000 STRASBOURG")).toBeVisible();
    await page.getByRole("link", { name: "Modifier ETA DES COTEAUX" }).click();
    await expect(page.getByLabel("Forme juridique")).toHaveValue("EARL");
    await expect(page.getByLabel("Numéro de TVA")).toHaveValue("FR39356000000");
    await expect(page.getByLabel("Code NAF (APE)")).toHaveValue("01.21Y");
    await page.getByLabel("Capital social").fill("7 500 €");
    await page.getByLabel("Numéro de TVA").fill("FR40356000000");
    await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
    await expect(page.getByRole("alert")).toContainText("La clé de ce numéro de TVA est fausse");
    await expect(page.getByLabel("Capital social")).toHaveValue("7 500 €");
    await photo("9-coordonnees");
    await page.getByLabel("Numéro de TVA").fill("");
    await page.getByRole("button", { name: "Enregistrer l'établissement" }).click();
    await page.getByRole("link", { name: "Modifier ETA DES COTEAUX" }).click();
    await expect(page.getByLabel("Capital social")).toHaveValue("7 500 €");
    await expect(page.getByLabel("Numéro de TVA")).toHaveValue("");

    // Compte opérateur
    // ADM-7 : tout ce qui se règle est sur la même page
    await menu(page, "Réglages");
    const rubriques = page.getByRole("main").getByRole("region");
    await expect(rubriques).toHaveCount(5);
    await expect(page.getByRole("button", { name: "Sauvegarder maintenant" })).toBeVisible();
    await photo("5-reglages");
    // ADM-8 : supprimer un établissement ajouté par erreur
    await page.getByRole("link", { name: "Modifier ETA DES COTEAUX" }).click();
    await page.getByRole("button", { name: "Supprimer l'établissement" }).click();
    await expect(page.getByText("Supprimer « ETA DES COTEAUX » définitivement ?")).toBeVisible();
    await photo("15-supprimer-etablissement");
    await page.getByRole("button", { name: "Supprimer", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Réglages" })).toBeVisible();
    await expect(page.getByText("ETA DES COTEAUX")).toHaveCount(0);
    await reglages(page, "Comptes");
    // Au clavier, le titre atteint porte l'anneau de focus ; à la souris, non.
    const titre = page.getByRole("heading", { name: "Comptes", exact: true });
    await expect(titre).toBeFocused();
    await expect(titre).toHaveCSS("outline-style", "none");
    await page.getByRole("navigation", { name: "Rubriques" }).getByRole("link", { name: "Comptes" }).press("Enter");
    await expect(titre).toBeFocused();
    await expect(titre).toHaveCSS("outline-style", "solid");
    await page.getByRole("link", { name: "Ajouter un compte" }).click();
    await page.getByLabel("Nom et prénom").fill("Paul Durand");
    await page.getByLabel("Identifiant").fill("paul");
    await page.getByLabel("Mot de passe provisoire").fill(PHRASE);
    await photo("5-compte");
    await page.getByRole("button", { name: "Créer le compte" }).click();
    await expect(page.getByText("Paul Durand")).toBeVisible();

    // Sauvegarde et téléchargement
    await reglages(page, "Sauvegardes");
    await page.getByRole("button", { name: "Sauvegarder maintenant" }).click();
    await expect(page.getByText("La sauvegarde est créée")).toBeVisible();
    const attente = page.waitForEvent("download");
    await page.getByRole("link", { name: "Télécharger" }).first().click();
    expect((await attente).suggestedFilename()).toMatch(/^registre_.*_manuelle\.db$/);
    await photo("6-etat");

    // Thème sombre, puis changement de compte
    // ADM-10 : le thème et le compte sont dans l'en-tête, sur toutes les pages.
    await expect(page.getByRole("button", { name: /^(Menu|Fermer)$/ })).toBeVisible({ visible: ecran === "telephone" });
    const theme = page.getByRole("button", { name: "Thème : clair" });
    await theme.click();
    await expect(page.getByRole("button", { name: /^Clair / })).toHaveAttribute("aria-pressed", "true");
    await photo("7-theme");
    await page.keyboard.press("Escape");
    await expect(theme).toBeFocused();
    await expect(page.getByRole("button", { name: "Sombre" })).toHaveCount(0);
    await theme.click();
    await page.getByRole("button", { name: "Sombre" }).click();
    await expect(page.locator("html")).toHaveAttribute("data-theme", "sombre");
    const personne = page.getByRole("banner").getByRole("button", { name: "Claire Martin" });
    // Tout tient sur une ligne, même avec un nom long. Sur téléphone, la campagne passe dessous (ADM-13).
    for (const width of [360, 480, 719, 720, 1024, 1120, 1247, 1248]) {
      await page.setViewportSize({ width, height: taille.height });
      const hauteur = await page.locator(".compte-nom").evaluate((nom) => {
        const avant = nom.textContent;
        nom.textContent = "Marie-Christine de La Rochefoucauld";
        const entete = nom.closest("header")!;
        const campagne = entete.querySelector<HTMLElement>(".entete-campagne")!;
        const h =
          innerWidth < 480
            ? campagne.getBoundingClientRect().top - entete.getBoundingClientRect().top
            : entete.offsetHeight;
        nom.textContent = avant;
        return h;
      });
      expect(hauteur, `en-tête à ${width} px`).toBeLessThanOrEqual(66);
    }
    await page.setViewportSize(taille);
    await personne.click();
    await expect(page.getByText("Exploitant, identifiant claire")).toBeVisible();
    await photo("7-sombre");
    await page.mouse.click(4, taille.height - 4);
    await expect(page.getByRole("button", { name: "Se déconnecter" })).toHaveCount(0);
    await personne.click();
    await page.getByRole("link", { name: "Mon compte" }).click();
    await expect(page.getByRole("heading", { level: 1, name: "Mon compte" })).toBeVisible();
    await page.getByLabel("Mot de passe actuel").fill(PHRASE);
    await page.getByLabel("Nouveau mot de passe", { exact: true }).fill(`${PHRASE} bis`);
    await page.getByLabel("Confirmez le nouveau mot de passe").fill(`${PHRASE} bis`);
    await page.getByRole("button", { name: "Changer mon mot de passe" }).click();
    await expect(page.getByText("Votre mot de passe est changé.")).toBeVisible();
    await photo("7-mon-compte");
    await personne.click();
    await page.getByRole("button", { name: "Se déconnecter" }).click();
    await page.getByLabel("Identifiant").fill("paul");
    await page.getByLabel("Mot de passe").fill(PHRASE);
    await page.getByRole("button", { name: "Se connecter" }).click();
    // L'opérateur saisit, sans toucher au reste : pas de tuile de sauvegarde.
    await expect(page.getByRole("heading", { name: "Derniers traitements" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Sauvegarde" })).toHaveCount(0);
    await expect(page.getByText("Aucun traitement enregistré.")).toBeVisible();
    await expect(page.getByRole("link", { name: "Nouveau traitement" })).toBeVisible();
    // ADM-10 : chacun change son nom, qui suit aussitôt dans l'en-tête et le champ.
    await page.getByRole("banner").getByRole("button", { name: /^Paul/ }).click();
    await page.getByRole("link", { name: "Mon compte" }).click();
    await expect(page.getByText("Opérateur, identifiant paul")).toBeVisible();
    await page.getByLabel("Nom et prénom").fill("Paul Durand-Weber");
    await page.getByRole("button", { name: "Enregistrer mon nom" }).click();
    await expect(page.getByText("Votre nom est enregistré.")).toBeVisible();
    await expect(page.getByLabel("Nom et prénom")).toHaveValue("Paul Durand-Weber");
    await expect(page.getByRole("banner").getByRole("button", { name: "Paul Durand-Weber" })).toBeVisible();
    // Aucun bouton ne recouvre les champs du second formulaire.
    const boite = async (l: ReturnType<typeof page.getByLabel>) => (await l.boundingBox())!;
    expect((await boite(page.getByRole("button", { name: "Changer mon mot de passe" }))).y).toBeGreaterThan(
      (await boite(page.getByLabel("Confirmez le nouveau mot de passe"))).y,
    );
    await photo("7-nom-operateur");
    await menu(page, "Réglages");
    // ADM-14 : la version se lit avec tous les rôles.
    await expect(rubriques).toHaveCount(2);
    await expect(page.getByRole("region", { name: "À propos" }).getByText(/^\d+\.\d+\.\d+$/)).toBeVisible();
    await photo("16-a-propos");
    await page.goto(`${instance.adresse}/etablissements`);
    await expect(page.getByText("Domaine des Essais")).toBeVisible();
    await expect(page.getByRole("link", { name: /Modifier|Ajouter/ })).toHaveCount(0);
    await page.goto(`${instance.adresse}/comptes`);
    await expect(page.getByRole("heading", { name: "Page introuvable" })).toBeVisible();

    expect(erreurs).toEqual([]);
  });
}
