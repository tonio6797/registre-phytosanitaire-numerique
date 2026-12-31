import type { DoseReference, Etablissement, Role, Sauvegarde, SegmentIft } from "./api";

export const ROLES: Record<Role, { nom: string; aide: string }> = {
  exploitant: { nom: "Exploitant", aide: "Gère tout : registre, comptes et sauvegardes." },
  operateur: { nom: "Opérateur", aide: "Enregistre et corrige les traitements." },
  lecteur: { nom: "Lecteur", aide: "Consulte sans rien modifier." },
};

export const TYPES: Record<Etablissement["type"], { nom: string; aide: string }> = {
  exploitation: { nom: "Exploitation", aide: "Tient le registre de ses parcelles." },
  prestataire: { nom: "Prestataire", aide: "Traite vos parcelles pour vous : ETA, CUMA, voisin." },
};

export const MOTIFS: Record<Sauvegarde["motif"], string> = {
  quotidienne: "Automatique",
  manuelle: "À la demande",
  "avant-migration": "Avant une mise à jour",
  "avant-restauration": "Avant une restauration",
};

export const SEGMENTS: Record<DoseReference["segment"], string> = {
  fongicides: "Fongicides",
  herbicides: "Herbicides",
  insecticides: "Insecticides et acaricides",
  autres: "Autres",
  semences: "Traitement des plants",
};

/** Dans un calcul, le biocontrôle est un segment à part. */
export const SEGMENTS_IFT: Record<SegmentIft, string> = { ...SEGMENTS, biocontrole: "Biocontrôle" };

export const CULTURES: Record<string, { nom: string; aide?: string }> = {
  "001": { nom: "Raisin de cuve" },
  "002": { nom: "Raisin de table" },
  "003": { nom: "Vigne sans production", aide: "Jeune plantation, par exemple." },
};

/** Modes d'application d'E-Phy, en toutes lettres. */
export const MODES: Record<string, string> = {
  "Trt Part.Aer.": "traitement des parties aériennes",
  "Trt Sol": "traitement du sol",
  "Trt Plants Boutures": "traitement des plants et boutures",
  Désherbage: "désherbage",
};

/** Zones non traitées d'un usage, telles qu'E-Phy les chiffre (PRO-7). */
export function zones(u: { znt_aquatique: number | null; znt_arthropodes: number | null; znt_plantes: number | null }) {
  return [
    u.znt_aquatique !== null && `ZNT de ${u.znt_aquatique} m aux points d'eau`,
    u.znt_arthropodes !== null && `ZNT de ${u.znt_arthropodes} m pour les insectes non visés`,
    u.znt_plantes !== null && `ZNT de ${u.znt_plantes} m pour les plantes non visées`,
  ].filter((t): t is string => Boolean(t));
}
