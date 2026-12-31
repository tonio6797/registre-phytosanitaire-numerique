"""Lecture des quantités saisies et comparaison de doses (INT-5, PRO-6)."""

import re
from dataclasses import dataclass
from decimal import Decimal

UNITES_COURANTES = (
    "L/ha",
    "kg/ha",
    "mL/ha",
    "g/ha",
    "L/hL",
    "kg/hL",
    "mL/hL",
    "g/hL",
    "unité/ha",
)

# Grandeur, facteur vers kg ou L, et ce à quoi la dose se rapporte.
_BASES = {
    "kg/ha": ("kg", "1", "ha"),
    "g/ha": ("kg", "0.001", "ha"),
    "g/m²": ("kg", "10", "ha"),
    "g/10 m²": ("kg", "1", "ha"),
    "g/100 m²": ("kg", "0.1", "ha"),
    "kg/10 m²": ("kg", "1000", "ha"),
    "L/ha": ("L", "1", "ha"),
    "mL/ha": ("L", "0.001", "ha"),
    "mL/m²": ("L", "10", "ha"),
    "mL/10 m²": ("L", "1", "ha"),
    "L/10 m²": ("L", "1000", "ha"),
    "L/100 m²": ("L", "100", "ha"),
    "kg/hL": ("kg", "1", "hL"),
    "g/hL": ("kg", "0.001", "hL"),
    "g/L": ("kg", "0.1", "hL"),
    "kg/10 L": ("kg", "10", "hL"),
    "L/hL": ("L", "1", "hL"),
    "mL/hL": ("L", "0.001", "hL"),
    "mL/L": ("L", "0.1", "hL"),
    "L/10 L": ("L", "10", "hL"),
    "unité/ha": ("unité", "1", "ha"),
    "diffuseurs/ha": ("unité", "1", "ha"),
    "diffuseurs actifs/ha": ("unité", "1", "ha"),
    "pièges/ha": ("unité", "1", "ha"),
    "unité/hL": ("unité", "1", "hL"),
}


class QuantiteInvalide(ValueError):
    """Le message est destiné à l'utilisateur."""


def lire_quantite(texte: str, decimales: int, exemple: str) -> Decimal:
    """Virgule ou point. Quatre chiffres au plus avant la virgule, comme dans la notice."""
    propre = re.sub(r"[\s\u00a0\u202f]", "", texte).replace(",", ".")
    if not re.fullmatch(r"[0-9]{1,4}(\.[0-9]+)?", propre):
        raise QuantiteInvalide(f"Indiquez un nombre inférieur à 10 000. Exemple : {exemple}.")
    if len(propre.partition(".")[2].rstrip("0")) > decimales:
        raise QuantiteInvalide(f"Gardez {decimales} chiffres au plus après la virgule.")
    valeur = Decimal(propre)
    if valeur == 0:
        raise QuantiteInvalide(f"Cette quantité ne peut pas être nulle. Exemple : {exemple}.")
    return valeur


def ecrire(valeur: Decimal) -> str:
    """« 2,5 », sans zéro inutile ni notation scientifique."""
    texte = format(valeur, "f")
    if "." in texte:
        texte = texte.rstrip("0").rstrip(".")
    return texte.replace(".", ",")


def par_volume(unite: str) -> bool:
    """Dose rapportée à la bouillie : sans son volume, on ne sait pas ce qu'a reçu la vigne."""
    return unite == "%" or re.search(r"/(10 )?h?L$", unite) is not None


@dataclass(frozen=True)
class Comparaison:
    """Deux doses ramenées à la même unité."""

    dose: Decimal
    reference: Decimal
    unite: str


def grandeur(unite: str) -> str | None:
    """« kg », « L » ou « unité ». None si l'unité ne se convertit pas."""
    return _BASES[unite][0] if unite in _BASES else None


def comparer(
    dose: Decimal, unite: str, reference: Decimal, unite_reference: str, volume: Decimal | None
) -> Comparaison | None:
    """None si les deux ne se comparent pas de façon certaine."""
    if unite == unite_reference:
        return Comparaison(dose, reference, unite)
    if unite not in _BASES or unite_reference not in _BASES:
        return None
    mesure, facteur, support = _BASES[unite]
    mesure_reference, facteur_reference, support_reference = _BASES[unite_reference]
    if mesure != mesure_reference:
        return None
    valeur, limite = dose * Decimal(facteur), reference * Decimal(facteur_reference)
    if support == support_reference:
        return Comparaison(valeur, limite, f"{mesure}/{support}")
    if volume is None:
        return None
    # Volume en litres par hectare, soit autant de centièmes d'hectolitre.
    if support == "hL":
        valeur = valeur * volume / 100
    else:
        limite = limite * volume / 100
    return Comparaison(valeur, limite, f"{mesure}/ha")


def depasse(
    dose: Decimal,
    unite: str,
    autorisee: Decimal,
    unite_autorisee: str,
    volume: Decimal | None,
) -> bool | None:
    """Vrai si `dose` est plus forte. None si les deux ne se comparent pas de façon certaine."""
    comparees = comparer(dose, unite, autorisee, unite_autorisee, volume)
    return None if comparees is None else comparees.dose > comparees.reference
