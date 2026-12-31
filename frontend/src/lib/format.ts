const INSECABLE = "\u00a0";
const PARIS = "Europe/Paris";

const formatDate = new Intl.DateTimeFormat("fr-FR", {
  timeZone: PARIS,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});
const formatHeure = new Intl.DateTimeFormat("fr-FR", {
  timeZone: PARIS,
  hour: "2-digit",
  minute: "2-digit",
});

export function dateHeure(iso: string): string {
  const date = new Date(iso);
  return `${formatDate.format(date)} à ${formatHeure.format(date)}`;
}

/** Une date civile, sans heure : 2027-01-15 devient 15/01/2027. */
export function jour(iso: string): string {
  return iso.split("-").reverse().join("/");
}

/** Une quantité reçue en texte, sans passer par un nombre flottant. */
export function quantite(valeur: string, unite: string | null): string {
  return [valeur.replace(".", ","), unite].filter(Boolean).join(INSECABLE);
}

/** Des mètres carrés entiers en ares : 812 devient 8,12 a. */
export function ares(m2: number): string {
  return `${aresSaisis(m2).replace(/\B(?=(\d{3})+,)/g, INSECABLE)}${INSECABLE}a`;
}

export function entier(valeur: number): string {
  return valeur.toLocaleString("fr-FR");
}

/** 73282932000074 devient 732 829 320 00074, comme sur les documents officiels. */
export function siret(valeur: string): string {
  return valeur.replace(/^(\d{3})(\d{3})(\d{3})(\d{5})$/, `$1 $2 $3 $4`).replaceAll(" ", INSECABLE);
}

/** « 1 rue du Pressoir, 67000 Strasbourg », sans les parties absentes. */
export function adresse(lieu: {
  adresse: string | null;
  code_postal: string | null;
  commune: string | null;
}): string {
  const ville = [lieu.code_postal, lieu.commune].filter(Boolean).join(INSECABLE);
  return [lieu.adresse, ville].filter(Boolean).join(", ");
}

export function taille(octets: number): string {
  const unites = ["octets", "ko", "Mo", "Go", "To"];
  let rang = 0;
  let valeur = octets;
  while (valeur >= 1000 && rang < unites.length - 1) {
    valeur /= 1000;
    rang += 1;
  }
  const nombre = valeur.toLocaleString("fr-FR", { maximumFractionDigits: valeur < 10 ? 1 : 0 });
  return `${nombre}${INSECABLE}${unites[rang]}`;
}

/** Pour un champ : « 8,12 », sans unité ni séparateur de milliers. Inconnue : vide. */
export function aresSaisis(m2: number | null): string {
  if (m2 === null) return "";
  const chiffres = String(m2).padStart(3, "0");
  return `${chiffres.slice(0, -2)},${chiffres.slice(-2)}`;
}

/** « 0.8333 » devient « 0,83 », sans flottant. Une valeur trop petite ne s'affiche pas comme nulle. */
export function ift(valeur: string): string {
  const [entiere = "0", decimales = ""] = valeur.split(".");
  const dixMilliemes = Number(entiere + decimales.padEnd(4, "0").slice(0, 4));
  if (dixMilliemes > 0 && dixMilliemes < 50) return `<${INSECABLE}0,01`;
  const chiffres = String(Math.floor((dixMilliemes + 50) / 100)).padStart(3, "0");
  return `${chiffres.slice(0, -2)},${chiffres.slice(-2)}`;
}

/** « Traitement n° 12 » (INT-13). */
export const traitementNumero = (n: number) => `Traitement n°${INSECABLE}${n}`;

/** « 1 passage », « 2 passages ». */
export const pluriel = (n: number, mot: string) => `${entier(n)} ${mot}${n > 1 ? "s" : ""}`;
