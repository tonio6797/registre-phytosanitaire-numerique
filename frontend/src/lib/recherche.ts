import type { Entreprise } from "./api";

/** Un numéro incomplet ne donne rien d'utile : on attend 9 chiffres (SIREN) ou 14 (SIRET). */
export function rechercheUtile(texte: string): boolean {
  const compact = texte.replace(/[\s.-]/g, "");
  if (/^\d+$/.test(compact)) return compact.length === 9 || compact.length === 14;
  return texte.length >= 3;
}

const chiffres = (texte: string) => texte.replace(/\D/g, "");

/**
 * Champs à écrire dans le formulaire. Une donnée absente de l'annuaire garde la saisie en place,
 * sauf si le formulaire décrivait un autre établissement : ses coordonnées seraient fausses.
 */
export function reporter(entreprise: Entreprise, siretSaisi: string): Record<string, string> {
  const avant = chiffres(siretSaisi);
  const autreLieu = avant !== "" && avant !== entreprise.siret;
  const autreEntreprise = autreLieu && avant.slice(0, 9) !== entreprise.siret.slice(0, 9);
  const { siret, nom, adresse, code_postal, commune, siege } = entreprise;
  const { forme_juridique, numero_tva, code_naf } = entreprise;
  const valeurs: Record<string, string> = { siret };
  const ecrire = (champs: Record<string, string | null>, vider: boolean) => {
    for (const [champ, valeur] of Object.entries(champs)) {
      if (valeur || vider) valeurs[champ] = valeur ?? "";
    }
  };
  ecrire({ adresse, code_postal, commune, siege, code_naf }, autreLieu);
  ecrire({ nom, forme_juridique, numero_tva }, autreEntreprise);
  const propres = { capital: null, ville_rcs: null, telephone: null, courriel: null, pacage: null };
  ecrire(propres, autreEntreprise);
  return valeurs;
}
