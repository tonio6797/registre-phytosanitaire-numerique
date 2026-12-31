import type { Page } from "@playwright/test";
import { expect, test } from "./serveur";

const DOSSIER = "../backend/tests/fixtures/telepac/dossier_2026.xml";
const PHRASE = "vendange tardive 2027";

const etape = (page: Page, numero: number) =>
  page.getByRole("navigation", { name: "Étapes" }).getByRole("link", { name: `Étape ${numero}` });

for (const [ecran, taille] of Object.entries({
  telephone: { width: 360, height: 740 },
  ordinateur: { width: 1280, height: 800 },
})) {
  test(`ADM-9, configuration pas à pas sur ${ecran}`, async ({ page, instance }) => {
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
    const titre = (nom: string) => expect(page.getByRole("heading", { level: 1, name: nom })).toBeVisible();
    await page.setViewportSize(taille);
    await page.goto(instance.adresse);
    await page.getByLabel("Nom et prénom").fill("Claire Martin");
    await page.getByLabel("Identifiant").fill("claire");
    await page.getByLabel("Mot de passe").fill(PHRASE);
    await page.getByRole("button", { name: "Créer le compte exploitant" }).click();

    // 1. Il commence seul, et rien d'autre n'est possible sans exploitation.
    await titre("Votre exploitation");
    await expect(etape(page, 2)).toHaveCount(0);
    await page.goto(`${instance.adresse}/demarrer/parcelles`);
    await titre("Votre exploitation");
    await page.getByLabel("Nom", { exact: true }).fill("Domaine d'essai");
    await page.getByLabel("SIRET", { exact: true }).fill("732 829 320 00074");
    // ADM-6 : les coordonnées et mentions légales se voient sans rien déplier.
    await expect(page.getByLabel("Numéro de TVA")).toBeVisible();
    await page.getByLabel("Code postal").fill("67000");
    await photo("40-demarrer-exploitation");
    await page.getByRole("button", { name: "Enregistrer et continuer" }).click();

    // 2. L'import se fait sur place, puis l'étape montre le bilan.
    await titre("Vos parcelles");
    await expect(etape(page, 1)).toHaveAccessibleName(/faite$/);
    await expect(page.getByRole("link", { name: "Passer cette étape" })).toBeVisible();
    await photo("41-demarrer-parcelles");
    await page.getByLabel("Fichier XML de Telepac").setInputFiles(DOSSIER);
    await page.getByRole("button", { name: "Importer 4 parcelles" }).click();
    await expect(page.getByText("4 parcelles, 146,20 a dans votre registre.")).toBeVisible();
    await expect(etape(page, 2)).toHaveAccessibleName(/faite$/);
    // Les cépages sont proposés sur place, sans être imposés.
    const casier = page.getByLabel("Fichier CSV du parcellaire planté");
    await expect(casier).toBeHidden();
    await photo("42-demarrer-parcelles-faites");
    await page.getByText("Importer le casier viticole (CVI)").click();
    await casier.setInputFiles("../backend/tests/fixtures/cvi/parcellaire.csv");
    await page.getByLabel("Proposer les rattachements d'après le cadastre").uncheck();
    await page.getByRole("button", { name: "Importer 4 plantations" }).click();
    await expect(page.getByText("4 plantations à rattacher sur 4.")).toBeVisible();
    // Les îlots sont sur la carte, à côté des lignes à rattacher.
    await expect(page.locator(".carte-cadre[data-prete=true]")).toBeVisible();
    await expect(page.getByRole("button", { name: /^Choisir sur la carte/ }).first()).toBeVisible();
    await titre("Vos parcelles");
    await photo("48-demarrer-cepages");
    await page.getByRole("link", { name: "Continuer" }).click();

    // 3. Une étape passée reste à faire.
    await titre("Vos produits habituels");
    await page.getByRole("link", { name: "Passer cette étape" }).click();
    await titre("Qui d'autre traite ?");
    await expect(etape(page, 3)).not.toHaveAccessibleName(/faite$/);
    await page.getByRole("link", { name: "Passer cette étape" }).click();
    await page.getByRole("link", { name: "Vos produits habituels" }).click();
    await page.getByRole("searchbox", { name: "Rechercher un produit" }).fill("thiovit");
    // Lire une fiche ne fait pas sortir du parcours et garde la recherche.
    await page.getByRole("link", { name: /^THIOVIT/ }).first().click();
    await titre("THIOVIT JET MICROBILLES");
    await page.getByRole("link", { name: "Configuration pas à pas" }).click();
    await titre("Vos produits habituels");
    await expect(page.getByRole("searchbox", { name: "Rechercher un produit" })).toHaveValue("thiovit");
    await page.getByRole("button", { name: /^Ajouter THIOVIT/ }).first().click();
    await expect(page.getByRole("link", { name: "Continuer" })).toBeVisible();
    await photo("43-demarrer-produits");
    await page.getByRole("link", { name: "Continuer" }).click();

    // 4. Personnes et prestataires : le bloc se referme et la liste montre l'ajout.
    await titre("Qui d'autre traite ?");
    await page.getByText("Ajouter une personne").click();
    await page.getByLabel("Nom et prénom").fill("Paul Durand");
    await page.getByLabel("Identifiant").fill("paul");
    await page.getByLabel("Mot de passe provisoire").fill(PHRASE);
    await photo("44-demarrer-equipe");
    await page.getByRole("button", { name: "Créer le compte" }).click();
    await expect(page.getByText("Paul Durand")).toBeVisible();
    await expect(page.getByLabel("Identifiant")).toBeHidden();
    await page.getByText("Ajouter un prestataire").click();
    await page.getByLabel("Nom", { exact: true }).fill("ETA d'essai");
    await page.getByLabel("SIRET", { exact: true }).fill("44306184100047");
    // Une erreur dans le bloc replié l'ouvre.
    await page.getByText("Coordonnées et mentions légales").click();
    await page.getByLabel("Code postal").fill("67");
    await page.getByText("Coordonnées et mentions légales").click();
    await expect(page.getByLabel("Code postal")).toBeHidden();
    await page.getByRole("button", { name: "Ajouter le prestataire" }).click();
    await expect(page.getByLabel("Code postal")).toBeFocused();
    await page.getByLabel("Code postal").fill("67000");
    await page.getByRole("button", { name: "Ajouter le prestataire" }).click();
    await expect(page.getByText("ETA d'essai")).toBeVisible();
    await photo("45-demarrer-equipe-faite");
    await page.getByRole("link", { name: "Continuer" }).click();

    await titre("Votre registre est prêt");
    await expect(page.getByText("À faire quand vous voulez")).toHaveCount(0);
    await photo("47-demarrer-fin");

    // On y revient depuis le registre vide ou Réglages. L'exploitation se corrige sans la doubler.
    await page.goto(`${instance.adresse}/traitements`);
    await page.getByRole("link", { name: "Reprendre la configuration" }).click();
    await titre("Votre exploitation");
    await expect(page.getByLabel("Nom", { exact: true })).toHaveValue("Domaine d'essai");
    await page.getByLabel("Nom", { exact: true }).fill("Domaine corrigé");
    await page.getByRole("button", { name: "Enregistrer et continuer" }).click();
    await titre("Vos parcelles");
    await page.goto(`${instance.adresse}/reglages`);
    await expect(page.getByRole("link", { name: "Configuration pas à pas" })).toBeVisible();
    await expect(page.getByText("Domaine corrigé")).toBeVisible();
    await expect(page.getByText("Domaine d'essai")).toHaveCount(0);

    // ADM-1 : une réponse « session expirée » arrivée après la déconnexion ne bloque pas l'écran de connexion.
    let partie = () => {};
    const deconnecte = new Promise<void>((ok) => (partie = ok));
    await page.route("**/api/sauvegardes", async (route) => {
      await deconnecte;
      await route.continue();
    });
    await page.route("**/api/demarrage", async (route) => {
      const tardive = page.waitForResponse((r) => r.url().endsWith("/api/sauvegardes") && r.status() === 401);
      partie();
      await tardive;
      await page.waitForTimeout(100);
      await route.continue();
    });
    await page.reload();

    // Réservé à l'exploitant.
    await page.getByRole("banner").getByRole("button", { name: "Claire Martin" }).click();
    await page.getByRole("button", { name: "Se déconnecter" }).click();
    await page.getByLabel("Identifiant").fill("paul");
    await page.getByLabel("Mot de passe").fill(PHRASE);
    await page.getByRole("button", { name: "Se connecter" }).click();
    await titre("Accueil");
    await page.goto(`${instance.adresse}/demarrer`);
    await titre("Page introuvable");
    expect(erreurs).toEqual([]);
  });
}
