"""Moteur IFT (IFT-1 à IFT-4). Règles et cas de référence : ARCHITECTURE.md §7."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Protocol

from app.domain.doses import Comparaison, comparer, ecrire, grandeur


class Segment(StrEnum):
    FONGICIDES = "fongicides"
    HERBICIDES = "herbicides"
    BIOCONTROLE = "biocontrole"
    INSECTICIDES = "insecticides"
    AUTRES = "autres"
    SEMENCES = "semences"


class Regle(StrEnum):
    """Comment la valeur a été obtenue."""

    CIBLE = "cible"
    CULTURE = "culture"
    SANS_REFERENCE = "sans_reference"
    SANS_DOSE = "sans_dose"
    SANS_BOUILLIE = "sans_bouillie"
    UNITES = "unites"
    EXCLU = "exclu"


# Traitement des plants avant plantation : il a ses propres doses de référence.
MODE_PLANTS = "Trt Plants Boutures"
CULTURE, PLANTS = "TC", "TS"

# Guide méthodologique IFT v3, tableau 2, colonne « Vigne ».
_FONCTIONS_EXCLUES = {"Rodenticide", "Répulsif", "Taupicide"}
_TYPES_EXCLUS = {"ADJUVANT": "adjuvant", "MFSC": "engrais ou support de culture"}
_SEGMENTS_FONCTION = {
    "Fongicide": Segment.FONGICIDES,
    "Bactéricide": Segment.FONGICIDES,
    "Herbicide": Segment.HERBICIDES,
    "Dévitalisation": Segment.HERBICIDES,
    "Insecticide": Segment.INSECTICIDES,
    "Acaricide": Segment.INSECTICIDES,
    "Attractif phéromone (confusion sexuelle)": Segment.INSECTICIDES,
}


class Reference(Protocol):
    type_dose: str
    cible: str | None
    dose: Decimal | None
    unite: str | None
    segment: str
    biocontrole: bool


@dataclass(frozen=True)
class Application:
    amm: str | None
    dose: Decimal | None
    unite: str | None
    volume: Decimal | None
    cible: str | None
    mode: str | None
    surface_traitee_m2: int
    surface_parcelle_m2: int | None


@dataclass(frozen=True)
class Contexte:
    """Ce que les référentiels disent du produit et de la cible."""

    # Doses du produit pour la campagne retenue.
    references: Sequence[Reference] = ()
    # Nom de la cible dans la liste IFT, s'il diffère de celui d'E-Phy.
    cible_ift: str | None = None
    # Segment de cette cible, commun à tous les produits de la liste.
    segment_cible: str | None = None
    type_produit: str | None = None
    fonctions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Calcul:
    # Vide : le produit n'entre pas dans l'IFT.
    valeur: Decimal | None
    segment: Segment | None
    regle: Regle
    part: Decimal
    reference: Reference | None = None
    comparaison: Comparaison | None = None
    exclusion: str | None = None


def _exclusion(contexte: Contexte) -> str | None:
    if contexte.type_produit in _TYPES_EXCLUS:
        return _TYPES_EXCLUS[contexte.type_produit]
    # Une dose officielle prime sur la fonction : le ministère compte alors le produit.
    fonctions = set(contexte.fonctions)
    if fonctions and fonctions <= _FONCTIONS_EXCLUES and not contexte.references:
        return ", ".join(sorted(fonctions)).lower()
    return None


def _segment(contexte: Contexte, reference: Reference | None, plants: bool) -> Segment:
    if reference is not None:
        return Segment.BIOCONTROLE if reference.biocontrole else Segment(reference.segment)
    if plants:
        return Segment.SEMENCES
    if contexte.segment_cible:
        return Segment(contexte.segment_cible)
    for fonction in contexte.fonctions:
        if fonction in _SEGMENTS_FONCTION:
            return _SEGMENTS_FONCTION[fonction]
    return Segment.AUTRES


def calculer(a: Application, contexte: Contexte) -> Calcul:
    part = Decimal(1)
    if a.surface_parcelle_m2:
        part = Decimal(a.surface_traitee_m2) / a.surface_parcelle_m2
    if exclusion := _exclusion(contexte):
        return Calcul(None, None, Regle.EXCLU, part, exclusion=exclusion)
    plants = a.mode == MODE_PLANTS
    voulues = [r for r in contexte.references if r.type_dose == (PLANTS if plants else CULTURE)]
    cible = contexte.cible_ift or a.cible
    a_la_cible = next((r for r in voulues if cible and r.cible == cible), None)
    reference = a_la_cible or next((r for r in voulues if r.cible is None), None)
    segment = _segment(contexte, reference, plants)

    def par_convention(regle: Regle) -> Calcul:
        return Calcul(part, segment, regle, part, reference)

    if reference is None or not reference.dose or reference.unite is None:
        return par_convention(Regle.SANS_REFERENCE)
    if a.dose is None or a.unite is None:
        return par_convention(Regle.SANS_DOSE)
    comparaison = comparer(a.dose, a.unite, reference.dose, reference.unite, a.volume)
    if comparaison is None:
        mesure = grandeur(a.unite)
        convertible = mesure is not None and mesure == grandeur(reference.unite)
        return par_convention(Regle.SANS_BOUILLIE if convertible else Regle.UNITES)
    return Calcul(
        comparaison.dose / comparaison.reference * part,
        segment,
        Regle.CULTURE if a_la_cible is None else Regle.CIBLE,
        part,
        reference,
        comparaison,
    )


# --- Agrégation (IFT-2, IFT-3)

type Totaux = dict[Segment, Decimal]
ZERO = Decimal(0)


def additionner(calculs: Iterable[Calcul]) -> Totaux:
    totaux: Totaux = {}
    for c in calculs:
        if c.valeur is not None and c.segment is not None:
            totaux[c.segment] = totaux.get(c.segment, ZERO) + c.valeur
    return totaux


def ponderer(parcelles: Iterable[tuple[int, Mapping[Segment, Decimal]]]) -> Totaux:
    """Moyenne pondérée par la surface, parcelles non traitées comprises."""
    surface, sommes = 0, {}
    for m2, totaux in parcelles:
        surface += m2
        for segment, valeur in totaux.items():
            sommes[segment] = sommes.get(segment, ZERO) + valeur * m2
    return {s: v / surface for s, v in sommes.items()} if surface else {}


# --- Explication (IFT-4)


def arrondir(valeur: Decimal, pas: str = "0.01") -> Decimal:
    return valeur.quantize(Decimal(pas), ROUND_HALF_UP)


def ecrire_ift(valeur: Decimal) -> str:
    """Deux décimales. Une valeur trop petite ne s'affiche pas comme nulle."""
    if 0 < valeur < Decimal("0.005"):
        return "< 0,01"
    return f"{arrondir(valeur):f}".replace(".", ",")


def _quantite(valeur: Decimal, unite: str) -> str:
    return f"{ecrire(arrondir(valeur, '0.0001'))} {unite}"


def _surface(part: Decimal) -> str:
    pourcent = part * 100
    if 0 < pourcent < Decimal("0.05"):
        return "moins de 0,1 % de la surface"
    return f"{ecrire(arrondir(pourcent, '0.1'))} % de la surface"


def _terme(dose: Decimal, unite: str, convertie: Decimal, commune: str) -> str:
    texte = _quantite(dose, unite)
    return texte if unite == commune else f"{texte} (soit {_quantite(convertie, commune)})"


def operation(a: Application, c: Calcul) -> str:
    """« 1,25 kg/ha ÷ 2,5 kg/ha × 80 % de la surface = 0,40 »."""
    if c.valeur is None:
        return "Hors IFT"
    if c.comparaison is None or c.reference is None:
        texte = "1 par convention"
        if c.part == 1:
            return texte
    else:
        x, r = c.comparaison, c.reference
        dose = _terme(a.dose, a.unite, x.dose, x.unite)
        reference = _terme(r.dose, r.unite, x.reference, x.unite)
        texte = f"{dose} ÷ {reference}"
    if c.part != 1:
        texte += f" × {_surface(c.part)}"
    return f"{texte} = {ecrire_ift(c.valeur)}"


def remarques(a: Application, c: Calcul, contexte: Contexte) -> list[str]:
    """Règle appliquée et hypothèses, à lire sous l'opération."""
    if c.regle == Regle.EXCLU:
        return [f"Ce produit n'entre pas dans l'IFT : {c.exclusion}."]
    textes = []
    nom = f"« {a.cible} »"
    if c.regle == Regle.CIBLE:
        if contexte.cible_ift:
            textes.append(f"Dose de référence pour « {contexte.cible_ift} », nom IFT de {nom}.")
        else:
            textes.append(f"Dose de référence pour {nom}.")
    elif c.regle == Regle.CULTURE:
        cause = f"Pas de dose de référence pour {nom}" if a.cible else "Cible non indiquée"
        textes.append(f"{cause} : dose de référence de la vigne.")
    else:
        textes.append(
            {
                Regle.SANS_REFERENCE: "Aucune dose de référence pour ce produit : compté pour 1.",
                Regle.SANS_DOSE: "Dose non indiquée : compté pour 1.",
                Regle.SANS_BOUILLIE: "Volume de bouillie inconnu, conversion impossible avec la "
                "dose de référence : compté pour 1.",
                Regle.UNITES: "L'unité ne se convertit pas dans celle de la dose de référence : "
                "compté pour 1.",
            }[c.regle]
        )
        if c.reference is None and c.segment != Segment.SEMENCES:
            source = "la cible" if contexte.segment_cible else "la fonction du produit"
            textes.append(f"Segment déduit d'après {source}.")
    if not a.surface_parcelle_m2:
        textes.append("Surface de la parcelle inconnue : traitée en entier, par hypothèse.")
    return textes
