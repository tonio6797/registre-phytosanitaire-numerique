import { expect, test } from "./serveur";

test.use({ variables: { REGISTRE_SANS_AUTHENTIFICATION: "oui" } });

test("ADM-12, sans authentification", async ({ page, instance }) => {
  await page.route(/^https:\/\//, (route) => route.abort());
  await page.setViewportSize({ width: 360, height: 740 });
  // Ni compte à créer, ni connexion : on arrive sur la configuration.
  await page.goto(instance.adresse);
  await expect(page).toHaveURL(/\/demarrer/);
  await page.getByRole("banner").getByRole("button", { name: "Exploitant" }).click();
  await expect(page.getByText("Authentification désactivée.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Se déconnecter" })).toHaveCount(0);
  await page.getByRole("link", { name: "Mon compte" }).click();
  await expect(page.getByRole("heading", { name: "Mot de passe" })).toHaveCount(0);
  await page.getByLabel("Nom et prénom").fill("Claire Muller");
  await page.getByRole("button", { name: "Enregistrer mon nom" }).click();
  await expect(page.getByRole("banner").getByRole("button", { name: "Claire Muller" })).toBeVisible();
  await page.goto(`${instance.adresse}/reglages#comptes`);
  await expect(page.getByText("L'authentification est désactivée")).toBeVisible();
  if (process.env.PHOTOS) await page.screenshot({ path: `${process.env.PHOTOS}/telephone-60-libre.png` });
});
