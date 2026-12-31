import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  // Le plus long parcours prend 16 s sur un poste, trois fois plus sur un serveur de CI chargé.
  timeout: 90_000,
  workers: 2,
  use: { locale: "fr-FR", timezoneId: "Europe/Paris" },
});
