import "@fontsource/atkinson-hyperlegible-next/400.css";
import "@fontsource/atkinson-hyperlegible-next/600.css";
import "@fontsource/atkinson-hyperlegible-next/700.css";
import "@fontsource/atkinson-hyperlegible-mono/400.css";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { App } from "./App";
import { ErreurApi } from "./lib/api";
import { appliquerTheme } from "./lib/theme";
import "./styles.css";

appliquerTheme();

const cache = new QueryClient({
  defaultOptions: {
    queries: {
      // Un refus du serveur ne changera pas en réessayant. Une coupure réseau, si.
      retry: (essais, erreur) =>
        essais < 2 && !(erreur instanceof ErreurApi && erreur.statut >= 400 && erreur.statut < 500),
      // Le serveur est souvent sur le réseau local, sans accès à Internet.
      networkMode: "always",
    },
    mutations: { networkMode: "always" },
  },
});

createRoot(document.getElementById("racine")!).render(
  <StrictMode>
    <QueryClientProvider client={cache}>
      <BrowserRouter>
        <App />
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
