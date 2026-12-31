export type Role = "exploitant" | "operateur" | "lecteur";

export interface Compte {
  id: number;
  identifiant: string;
  nom: string;
  role: Role;
  actif: boolean;
}

export interface Session {
  compte: Compte;
  csrf: string;
  expire_le: string;
  /** Entré sans mot de passe : l'authentification est désactivée (ADM-12). */
  libre: boolean;
}

/** Coordonnées et mentions reprises en tête des rapports (ADM-6). */
export interface Coordonnees {
  adresse: string | null;
  code_postal: string | null;
  commune: string | null;
  siege: string | null;
  forme_juridique: string | null;
  capital: string | null;
  numero_tva: string | null;
  code_naf: string | null;
  ville_rcs: string | null;
  telephone: string | null;
  courriel: string | null;
}

export interface Etablissement extends Coordonnees {
  id: number;
  siret: string;
  siren: string;
  nom: string;
  type: "exploitation" | "prestataire";
  pacage: string | null;
  actif: boolean;
}

export interface Entreprise
  extends Omit<Coordonnees, "capital" | "ville_rcs" | "telephone" | "courriel"> {
  siret: string;
  nom: string;
  enseigne: string | null;
  ouvert: boolean;
}

export interface Sauvegarde {
  nom: string;
  date: string;
  motif: "quotidienne" | "manuelle" | "avant-migration" | "avant-restauration";
  taille: number;
}

export type Situation = "autorise" | "sans_usage_vigne" | "usage_retire" | "retire";

export interface ProduitTrouve {
  amm: string;
  nom: string;
  autres_noms: string[];
  type: string;
  fonctions: string | null;
  amateur: boolean;
  situation: Situation;
  utilisable: boolean;
  retire_le: string | null;
  fin_utilisation: string | null;
}

/** « Mes produits ». Sans détail si le produit n'est plus dans le catalogue. */
export interface Favori {
  amm: string;
  nom: string;
  produit: ProduitTrouve | null;
}

/** Campagnes à proposer, la plus récente d'abord (ADM-13). */
export interface Campagnes {
  defaut: number;
  campagnes: { annee: number; debut: string; fin: string }[];
}

/** Produits d'une campagne et nombre d'applications (PRO-9). */
export interface Utilisation {
  annee: number;
  produits: Utilise[];
}

export interface Utilise {
  amm: string | null;
  nom: string;
  produit: ProduitTrouve | null;
  passages: number;
  dernier: string;
  usages: UsageFait[];
}

export interface UsageFait {
  cible: string | null;
  mode: string | null;
  /** Sur la parcelle qui en a reçu le plus. */
  applications: number;
  maximum: number | null;
  /** Celles qui ont reçu ce nombre d'applications. */
  parcelles: string[];
}

export interface Resultats {
  catalogue_du: string | null;
  autorises: number;
  total: number;
  approches: boolean;
  produits: ProduitTrouve[];
}

/** Les doses restent du texte : un nombre JavaScript les arrondirait. */
export interface Usage {
  id: number;
  libelle: string;
  mode: string | null;
  cible: string | null;
  etat: string;
  dose: string | null;
  unite: string | null;
  stade_min: string | null;
  stade_max: string | null;
  delai_recolte_jours: number | null;
  delai_recolte_stade: string | null;
  applications_max: number | null;
  intervalle_jours: number | null;
  fin_utilisation: string | null;
  condition: string | null;
  /** Zones non traitées, en mètres (PRO-7). */
  znt_aquatique: number | null;
  znt_arthropodes: number | null;
  znt_plantes: number | null;
}

export interface DelaiRentree {
  /** Absent : la phrase ne se résume pas en heures. */
  heures: number | null;
  texte: string | null;
  explication: string;
}

export interface ConditionEmploi {
  categorie: string;
  texte: string;
}

export type Segment = "fongicides" | "herbicides" | "insecticides" | "autres" | "semences";

export interface DoseReference {
  id: number;
  campagne: string;
  type_dose: string;
  cible: string | null;
  dose: string | null;
  unite: string | null;
  segment: Segment;
  biocontrole: boolean;
}

export interface Produit extends ProduitTrouve {
  catalogue_du: string | null;
  titulaire: string | null;
  substances: string | null;
  amm_reference: string | null;
  usages: Usage[];
  doses_reference: DoseReference[];
  /** Absents tant que le catalogue ne donne pas les mentions de danger. */
  rentree: DelaiRentree | null;
  riverains_20m: boolean | null;
  conditions: ConditionEmploi[];
}

export type ColonneCvi = "cepage" | "surface" | "commune" | "section" | "numero" | "lieu_dit" | "ordre" | "annee";

export interface ApercuCvi {
  colonnes: { nom: string; exemples: string[] }[];
  choix: Record<ColonneCvi, number | null>;
  unite: string;
  cepages: { cepage: string; nombre: number; surface_m2: number }[];
  plantations: number;
  premiere: Omit<Plantation, "id" | "parcelle_id"> | null;
  surface_m2: number;
  sans_cepage: number;
  surfaces_illisibles: string[];
  remplacees: number;
}

/** Une ligne du casier viticole, par parcelle cadastrale. */
export interface Plantation {
  id: number;
  commune: string | null;
  /** Lu dans la référence cadastrale. */
  insee: string | null;
  section: string | null;
  numero: string | null;
  lieu_dit: string | null;
  cepage: string;
  surface_m2: number | null;
  annee: string | null;
  parcelle_id: number | null;
}

/** Rattachements proposés d'après le plan cadastral (PAR-15). Rien n'est enregistré. */
export interface Rapprochement {
  propositions: { plantations: number[]; parcelle_id: number; part: number; a_verifier: boolean }[];
  sans_correspondance: number;
  absentes_du_plan: number;
  incompletes: number;
  communes_en_echec: string[];
  /** Contours lus au plan cadastral. */
  traces: { plantations: number[]; contour: Contour }[];
}

/** Polygones en degrés : anneau extérieur, puis trous. */
export type Contour = [number, number][][][];

export interface Parcelle {
  id: number;
  nom: string | null;
  libelle: string;
  /** Campagne d'où vient cette description. */
  campagne: string;
  ilot: string | null;
  numero: string | null;
  insee: string | null;
  /** Nom de la commune, si son code est connu. */
  commune: string | null;
  culture: string;
  precision: string | null;
  bio: boolean;
  /** Ce que dit la déclaration, là où l'exploitant l'a corrigée. */
  corrections: string[];
  /** Repris du casier viticole (PAR-14). */
  cepages: { cepage: string; surface_m2: number | null; annee: string | null; lieu_dit: string | null }[];
  /** Total des plantations rattachées, si toutes ont une surface (PAR-16). */
  surface_cvi_m2: number | null;
  surface_m2: number | null;
  surface_saisie: boolean;
  surface_admissible_ares: number | null;
  surface_contour_m2: number | null;
  contour: Contour | null;
  longitude: number | null;
  latitude: number | null;
  retiree: boolean;
}

export interface Commune {
  insee: string;
  nom: string;
  codes_postaux: string[];
}

export interface Groupe {
  id: number;
  nom: string;
  parcelles: number[];
}

export interface Parcellaire {
  campagne: string | null;
  campagnes: string[];
  importe_le: string | null;
  parcelles: Parcelle[];
  groupes: Groupe[];
}

export interface ParcelleTraitee {
  id: number;
  /** Vide : toute la parcelle. */
  surface: string;
  /** « ha » : saisie gardée avant le passage aux ares. `enAres` la convertit. */
  unite: "a" | "ha" | "%";
}
export interface ProduitApplique {
  /** Numéro d'une ligne déjà enregistrée. */
  ligne: number | null;
  amm: string | null;
  nom: string;
  dose: string;
  unite: string;
  cible: string | null;
  mode: string | null;
}
export interface Rentree {
  delai: string;
  moment: string;
  lieu: string;
  motif: string;
  mesures: string;
}
/** Une intervention telle que tapée : les nombres restent du texte. */
export interface Saisie {
  date: string;
  heure_debut: string | null;
  heure_fin: string | null;
  prestataire_id: number | null;
  stade: string | null;
  volume: string;
  parcelles: ParcelleTraitee[];
  produits: ProduitApplique[];
  rentree: Rentree | null;
  commentaire: string;
}
export type Statut = "enregistre" | "annule";
export interface ProduitUtilise {
  ligne: number;
  produit: string;
  amm: string | null;
  dose: string;
  unite: string;
  cible: string | null;
  mode: string | null;
}
export interface InterventionResumee {
  id: string;
  numero: number;
  date: string;
  statut: Statut;
  stade: string | null;
  parcelles: string[];
  surface_m2: number;
  produits: ProduitUtilise[];
  prestataire: string | null;
  a_completer: number;
}
export interface Brouillon {
  id: string;
  auteur: string;
  modifie_le: string;
  saisie: Saisie;
}
export interface Registre {
  campagne: number;
  campagnes: number[];
  interventions: InterventionResumee[];
  brouillons: Brouillon[];
}
/** Délai de rentrée qui court encore (ADM-11). */
export interface RentreeEnCours {
  id: string;
  date: string;
  parcelles: string[];
  message: string;
}
/** Ce que contiendra l'export, et ce qui y manque (EXP-4). */
export interface ApercuExport {
  debut: string;
  fin: string;
  interventions: number;
  traitements: number;
  traitements_incomplets: number;
  incompletes: { id: string; jour: string; produits: string[]; parcelles: string[]; manques: string[] }[];
  brouillons: number;
}
export type SegmentIft = Segment | "biocontrole";
/** Décimaux en texte, quatre chiffres après la virgule. */
export interface TotauxIft {
  total: string;
  segments: Partial<Record<SegmentIft, string>>;
}
export interface ParcelleIft {
  id: number;
  nom: string;
  surface_m2: number | null;
  traitements: number;
  ift: TotauxIft;
}
export interface VendangeIft {
  annee: number;
  jour: string | null;
  /** Dates propres à certaines parcelles. */
  propres: { jour: string; parcelles: { id: number; nom: string }[] }[];
}
export interface BilanIft {
  annee: number;
  annees: number[];
  debut: string;
  fin: string;
  vendanges: VendangeIft[];
  campagne_doses: number;
  surface_m2: number;
  traitements: number;
  par_convention: number;
  /** Vide si aucune surface n'est connue : ce n'est pas un IFT nul. */
  ift: TotauxIft | null;
  parcelles: ParcelleIft[];
  reserves: string[];
  manques_enquete: string[];
}
export interface CampagneIft {
  annee: number;
  campagne_doses: number;
  ift: TotauxIft | null;
}
export interface DetailIft {
  annee: number;
  debut: string;
  fin: string;
  campagne_doses: number;
  parcelle: ParcelleIft;
  calculs: {
    id: string;
    intervention_id: string;
    jour: string;
    produit: string;
    segment: SegmentIft | null;
    operation: string;
    remarques: string[];
  }[];
}
export interface TraitementEnregistre extends ProduitUtilise {
  id: string;
  statut: Statut;
  parcelle_id: number;
  parcelle: string;
  ilot: string | null;
  numero: string | null;
  insee: string | null;
  bio: boolean;
  surface_parcelle_m2: number | null;
  surface_traitee_m2: number;
}
/** Photographie d'une intervention, la même pour l'état actuel et les versions passées. */
export interface EtatIntervention {
  statut: Statut;
  date: string;
  heure_debut: string | null;
  heure_fin: string | null;
  exploitation_siret: string;
  exploitation_nom: string;
  prestataire_siret: string | null;
  prestataire_nom: string | null;
  stade: string | null;
  volume: string | null;
  rentree: Rentree | null;
  commentaire: string | null;
  traitements: TraitementEnregistre[];
}
export interface Version {
  numero: number;
  action: "creation" | "correction" | "annulation";
  auteur: string;
  le: string;
  motif: string | null;
  etat: EtatIntervention;
}
export interface Intervention {
  id: string;
  /** Dans l'ordre d'enregistrement, repart à 1 à chaque campagne (INT-13). */
  campagne: number;
  numero: number;
  etablissement_id: number;
  version: number;
  statut: Statut;
  etat: EtatIntervention;
  saisie: Saisie;
  avertissements: string[];
  a_completer: string[];
  versions: Version[];
}
/** Celui qu'aurait un traitement fait à une date donnée (INT-13). */
export interface Numero {
  campagne: number;
  numero: number;
}

export interface Reprises {
  parcelles: number[];
  stade: string | null;
  volume: string;
  produits: ProduitUtilise[];
}
export interface Stade {
  code: string;
  libelle: string;
}
export interface References {
  stades: Stade[];
  unites: string[];
}
export interface LigneApercu {
  reference: string;
  ilot: string;
  numero: string;
  insee: string | null;
  culture: string;
  bio: boolean;
  surface_m2: number | null;
  surface_admissible_ares: number | null;
  ecart: boolean;
  contour: Contour | null;
  longitude: number | null;
  latitude: number | null;
  statut: "nouvelle" | "connue" | "doute";
  parcelle_id: number | null;
  nom: string | null;
  changements: string[];
  candidates: { id: number; nom: string | null; libelle: string }[];
}

export interface Apercu {
  campagne: string;
  empreinte: string;
  avertissements: string[];
  pacage_propose: string | null;
  pacage_actuel: string | null;
  parcelles: LigneApercu[];
  disparues: { id: number; libelle: string }[];
  ignorees: { libelle: string; motif: string }[];
}

export interface Referentiel {
  source: "ephy" | "ift" | "communes";
  publie_le: string | null;
  verifie_le: string | null;
  lignes: number;
  ignorees: number;
  campagnes: string[];
  erreur: string | null;
}

export interface VersionInstallee {
  version: string;
}

export interface Etat {
  derniere_sauvegarde: Sauvegarde | null;
  sauvegarde_ancienne: boolean;
  erreur_sauvegarde: string | null;
  espace_libre: number;
  referentiels: Referentiel[];
  synchronisation_en_cours: boolean;
  cultures: number;
  stades_vigne: number;
}

export class ErreurApi extends Error {
  readonly statut: number;
  readonly champ: string | null;

  constructor(message: string, statut: number, champ: string | null = null) {
    super(message);
    this.statut = statut;
    this.champ = champ;
  }
}

let csrf = "";
let surExpiration = () => {};

export function quandLaSessionExpire(action: () => void) {
  surExpiration = action;
}

type Methode = "GET" | "POST" | "PUT" | "DELETE";

/** Rend une réponse réussie, sinon lève une erreur à montrer telle quelle. */
async function demander(methode: Methode, chemin: string, corps?: unknown, signal?: AbortSignal): Promise<Response> {
  let reponse: Response;
  try {
    reponse = await fetch(`/api${chemin}`, {
      method: methode,
      signal,
      headers: {
        ...(corps === undefined ? {} : { "Content-Type": "application/json" }),
        ...(methode === "GET" ? {} : { "X-CSRF-Token": csrf }),
      },
      body: corps === undefined ? undefined : JSON.stringify(corps),
    });
  } catch (erreur) {
    if (signal?.aborted) throw erreur;
    throw new ErreurApi(
      "L'application ne répond pas. Vérifiez votre connexion, puis réessayez.",
      0,
    );
  }
  if (!reponse.ok) {
    const json = await reponse.json().catch(() => null);
    if (reponse.status === 401 && chemin !== "/session") surExpiration();
    throw new ErreurApi(
      json?.message ?? "L'application a rencontré un problème. Réessayez dans un instant.",
      reponse.status,
      json?.champ ?? null,
    );
  }
  return reponse;
}

export async function api<T>(
  methode: Methode,
  chemin: string,
  corps?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const reponse = await demander(methode, chemin, corps, signal);
  if (reponse.status === 204) return undefined as T;
  return (await reponse.json().catch(() => null)) as T;
}

/** Attend que le fichier soit préparé, puis le remet au navigateur. */
export async function telecharger(chemin: string): Promise<void> {
  const reponse = await demander("GET", chemin);
  let contenu: Blob;
  try {
    contenu = await reponse.blob();
  } catch {
    throw new ErreurApi("Le téléchargement a été coupé. Vérifiez votre connexion, puis réessayez.", 0);
  }
  const adresse = URL.createObjectURL(contenu);
  const lien = document.createElement("a");
  lien.href = adresse;
  lien.download = /filename="([^"]+)"/.exec(reponse.headers.get("Content-Disposition") ?? "")?.[1] ?? "";
  document.body.append(lien);
  lien.click();
  lien.remove();
  // Pas tout de suite : Safari lit le fichier après le clic.
  setTimeout(() => URL.revokeObjectURL(adresse), 60_000);
}

/** Rend null si personne n'est connecté. */
export async function lireSession(): Promise<Session | null> {
  try {
    const session = await api<Session>("GET", "/session");
    csrf = session.csrf;
    return session;
  } catch (erreur) {
    if (erreur instanceof ErreurApi && erreur.statut === 401) return null;
    throw erreur;
  }
}
