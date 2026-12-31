import type { Produit, ProduitApplique, Rentree, Saisie } from "./api";
import { aresSaisis } from "./format";

/** Aujourd'hui à Paris, quel que soit le réglage du téléphone. */
export function aujourdhui(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Paris" }).format(new Date());
}

/** `crypto.randomUUID` n'existe pas sur une adresse http://, celle d'un NAS à la maison. */
export function identifiant(): string {
  const o = crypto.getRandomValues(new Uint8Array(16));
  o[6] = (o[6]! & 0x0f) | 0x40;
  o[8] = (o[8]! & 0x3f) | 0x80;
  const h = [...o].map((x) => x.toString(16).padStart(2, "0")).join("");
  return [h.slice(0, 8), h.slice(8, 12), h.slice(12, 16), h.slice(16, 20), h.slice(20)].join("-");
}

export const RENTREE_VIDE: Rentree = { delai: "", moment: "", lieu: "", motif: "", mesures: "" };

export function saisieVide(): Saisie {
  return {
    date: aujourdhui(),
    heure_debut: null,
    heure_fin: null,
    prestataire_id: null,
    stade: null,
    volume: "",
    parcelles: [],
    produits: [],
    rentree: null,
    commentaire: "",
  };
}

/** Ce qui se répète d'un passage à l'autre. Date, heures et stade sont à redonner (INT-9). */
export function dupliquer(s: Saisie): Saisie {
  return {
    ...saisieVide(),
    prestataire_id: s.prestataire_id,
    volume: s.volume,
    parcelles: s.parcelles,
    produits: s.produits.map((p) => ({ ...p, ligne: null })),
  };
}

/** Dose rapportée à la bouillie : le volume devient obligatoire (INT-5). */
export function parVolume(unite: string): boolean {
  return unite === "%" || /\/(10 )?h?L$/.test(unite);
}

export function volumeRequis(produits: ProduitApplique[]): boolean {
  return produits.some((p) => parVolume(p.unite));
}

/** Dose par hectare, mais autorisée par volume de bouillie : sans le volume, les deux ne se comparent pas. */
export function volumeUtile(produits: ProduitApplique[], catalogue: (Pick<Produit, "amm" | "usages"> | undefined)[]): boolean {
  return produits.some((p) =>
    catalogue
      .find((c) => c && c.amm === p.amm)
      ?.usages.some((u) => p.unite && p.cible && u.cible === p.cible && u.mode === p.mode && parVolume(u.unite ?? "")),
  );
}

/** Assez rempli pour demander au serveur ce qu'il en pense. */
export function verifiable(s: Saisie): boolean {
  return (
    s.date !== "" &&
    s.parcelles.length > 0 &&
    s.produits.length > 0 &&
    s.produits.every((p) => p.nom.trim() && p.dose.trim() && p.unite) &&
    (!volumeRequis(s.produits) || s.volume.trim() !== "")
  );
}

/** Une surface notée en hectares avant le passage aux ares garde sa valeur. */
export function enAres(s: Saisie): Saisie {
  return {
    ...s,
    parcelles: s.parcelles.map((p) => {
      if (p.unite !== "ha") return p;
      // Comme le serveur : ni espaces, ni majuscules.
      const propre = p.surface.replace(/\s/g, "").toLowerCase();
      const lu = /^(\d{1,5})(?:[.,](\d{1,6}))?(?:ha)?$/.exec(propre);
      const m2 = lu && Math.round(Number(lu[1]! + (lu[2] ?? "").padEnd(6, "0")) / 100);
      // Illisible : l'unité reste écrite, pour que personne ne la lise en ares.
      const surface = m2 !== null ? aresSaisis(m2) : propre && !/a$/.test(propre) ? `${p.surface.trim()} ha` : p.surface.trim();
      return { ...p, surface, unite: "a" as const };
    }),
  };
}

export interface EnCours {
  /** Clé d'envoi : renvoyer après une coupure ne crée pas de doublon. */
  cle: string;
  brouillon: string;
  saisie: Saisie;
  /** Pourquoi cette correction. */
  motif?: string;
}

/**
 * Saisie en cours, gardée sur l'appareil à chaque frappe (INT-10).
 * `localStorage` écrit aussitôt : fermer l'onglet juste après ne perd rien.
 */
export function rangement(nom: string, stockage: Storage | undefined = globalThis.localStorage) {
  const cle = `saisie.${nom}`;
  return {
    lire(): EnCours | null {
      try {
        const lu = JSON.parse(stockage?.getItem(cle) ?? "null") as EnCours | null;
        return lu?.cle && lu.saisie ? { ...lu, saisie: enAres({ ...saisieVide(), ...lu.saisie }) } : null;
      } catch {
        return null;
      }
    },
    /** Faux si l'appareil refuse : navigation privée ou stockage plein. */
    garder(enCours: EnCours): boolean {
      try {
        if (!stockage) return false;
        stockage.setItem(cle, JSON.stringify(enCours));
        return true;
      } catch {
        return false;
      }
    },
    oublier() {
      try {
        stockage?.removeItem(cle);
      } catch {
        // Rien à oublier si rien n'a pu être gardé.
      }
    },
  };
}
