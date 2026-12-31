export type Theme = "clair" | "sombre" | "appareil";

const CLE = "theme";
const sombre = window.matchMedia("(prefers-color-scheme: dark)");

export function themeChoisi(): Theme {
  try {
    const valeur = localStorage.getItem(CLE);
    return valeur === "sombre" || valeur === "appareil" ? valeur : "clair";
  } catch {
    return "clair";
  }
}

export function appliquerTheme(theme: Theme = themeChoisi()) {
  const actif = theme === "sombre" || (theme === "appareil" && sombre.matches);
  document.documentElement.dataset.theme = actif ? "sombre" : "clair";
}

export function choisirTheme(theme: Theme) {
  try {
    localStorage.setItem(CLE, theme);
  } catch {
    // Navigation privée : le choix ne vaut que pour cette visite.
  }
  appliquerTheme(theme);
}

sombre.addEventListener("change", () => appliquerTheme());
