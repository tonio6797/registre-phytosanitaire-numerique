import { test as base } from "@playwright/test";
import { spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

interface Instance {
  adresse: string;
}

/** Chaque test démarre une vraie instance vide, avec le front construit. */
export const test = base.extend<{ instance: Instance; variables: Record<string, string> }>({
  // Variables d'environnement propres à un test.
  variables: [{}, { option: true }],
  instance: async ({ variables }, utiliser) => {
    const python = resolve("../backend/.venv/bin/python");
    // Les parcours ne dépendent ni d'Internet ni du ministère.
    const ministere = spawn(python, ["-m", "tests.faux_ministere"], { cwd: resolve("../backend") });
    const officiel = await new Promise<string>((ok, echec) => {
      ministere.stdout.once("data", (port) => ok(`http://127.0.0.1:${String(port).trim()}`));
      ministere.once("exit", () => echec(new Error("Le faux ministère ne démarre pas")));
    });
    const donnees = await mkdtemp(join(tmpdir(), "registre-"));
    const serveur = spawn(python, ["-m", "app.cli", "servir"], {
      cwd: resolve("../backend"),
      env: {
        ...process.env,
        REGISTRE_DONNEES: donnees,
        REGISTRE_FRONT: resolve("dist"),
        // Le système choisit le port : en réserver un puis le rendre le laissait prendre par un autre.
        REGISTRE_PORT: "0",
        REGISTRE_ADRESSE_EPHY: `${officiel}/ephy`,
        REGISTRE_ADRESSE_IFT: `${officiel}/ift`,
        REGISTRE_ADRESSE_COMMUNES: `${officiel}/communes`,
        REGISTRE_ADRESSE_CADASTRE: `${officiel}/cadastre`,
        ...variables,
      },
    });
    let journal = "";
    const port = await new Promise<string>((ok, echec) => {
      serveur.stderr.on("data", (morceau) => {
        journal += morceau;
        const demarre = /Uvicorn running on \S+:(\d+) /.exec(journal);
        if (demarre) ok(demarre[1]!);
      });
      serveur.on("exit", () => echec(new Error(journal)));
    });
    await utiliser({ adresse: `http://localhost:${port}` });
    const fini = new Promise((ok) => serveur.on("exit", ok));
    serveur.kill();
    ministere.kill();
    await fini;
    await rm(donnees, { recursive: true });
  },
});

export { expect } from "@playwright/test";
