import type { Page } from "@playwright/test";
import { readFileSync } from "node:fs";
import { expect } from "./serveur";

const DOSSIER = readFileSync("../backend/tests/fixtures/telepac/dossier_2026.xml").toString("base64");

interface Options {
  /** Noms des parcelles, par référence « îlot-parcelle ». */
  noms?: Record<string, string>;
  pacage?: boolean;
}

/** Compte, établissements, parcelles et favori, par l'API : le parcours testé commence après. */
export async function preparer(page: Page, adresse: string, options: Options = {}) {
  await page.goto(adresse);
  await page.getByLabel("Nom et prénom").fill("Claire Martin");
  await page.getByLabel("Identifiant").fill("claire");
  await page.getByLabel("Mot de passe").fill("vendange tardive 2027");
  await page.getByRole("button", { name: "Créer le compte exploitant" }).click();
  await expect(page.getByRole("heading", { name: "Votre exploitation" })).toBeVisible();
  await page.evaluate(async ({ fichier, noms = {}, pacage = false }) => {
    const { csrf } = await (await fetch("/api/session")).json();
    const appeler = async (methode: string, chemin: string, corps?: unknown) => {
      const r = await fetch(`/api${chemin}`, {
        method: methode,
        headers: { "X-CSRF-Token": csrf, "Content-Type": "application/json" },
        body: corps === undefined ? undefined : JSON.stringify(corps),
      });
      if (!r.ok) throw new Error(`${chemin} : ${await r.text()}`);
      return r.status === 204 ? null : r.json();
    };
    while ((await appeler("GET", "/produits")).autorises === 0) await new Promise((ok) => setTimeout(ok, 100));
    const { id } = await appeler("POST", "/etablissements", {
      siret: "73282932000074", nom: "Domaine d'essai", type: "exploitation",
    });
    await appeler("POST", "/etablissements", { siret: "44306184100047", nom: "ETA d'essai", type: "prestataire" });
    const dossier = { etablissement_id: id, fichier, campagne: null as string | null };
    const vu = await appeler("POST", "/parcellaire/apercu", dossier);
    await appeler("POST", "/parcellaire/import", {
      ...dossier, campagne: vu.campagne, empreinte: vu.empreinte, noms, reprendre_pacage: pacage,
    });
    await appeler("PUT", "/produits/2000018/favori");
  }, { fichier: DOSSIER, ...options });
  await page.goto(`${adresse}/traitements`);
  await expect(page.getByRole("heading", { name: "Traitements" })).toBeVisible();
}
