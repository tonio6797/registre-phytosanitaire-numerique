import react from "@vitejs/plugin-react";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";
import type { Plugin } from "vite";
import { defineConfig } from "vitest/config";

/** Pose une copie compressée à côté de chaque fichier : le serveur l'envoie telle quelle. */
const compresser: Plugin = {
  name: "compresser",
  apply: "build",
  writeBundle({ dir }) {
    for (const nom of readdirSync(dir!, { recursive: true, encoding: "utf-8" })) {
      if (!/\.(m?js|css|html|svg)$/.test(nom)) continue;
      const chemin = join(dir!, nom);
      writeFileSync(`${chemin}.gz`, gzipSync(readFileSync(chemin), { level: 9 }));
    }
  },
};

export default defineConfig({
  plugins: [react(), compresser],
  // Pas de police intégrée en « data: » : la politique de sécurité du serveur la refuserait.
  build: { assetsInlineLimit: 0 },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  test: { include: ["src/**/*.test.ts"] },
});
