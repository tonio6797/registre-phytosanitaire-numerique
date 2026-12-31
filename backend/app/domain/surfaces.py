"""Surfaces saisies en ares, gardées en mètres carrés entiers. Un are fait 100 m²."""

import re
from decimal import ROUND_HALF_UP, Decimal

M2 = {"a": 100, "ha": 10_000}


class SurfaceInvalide(ValueError):
    """Le message est destiné à l'utilisateur."""


def lire_surface(texte: str, unite: str = "a") -> int:
    """Une unité tapée (« 0,35 ha ») passe avant celle du champ."""
    propre = re.sub(r"[\s\u00a0\u202f]", "", texte.lower()).replace(",", ".")
    lu = re.fullmatch(r"([0-9]{1,6}(?:\.[0-9]{1,6})?)(ha|a)?", propre)
    if lu is None or unite not in M2:
        raise SurfaceInvalide("Indiquez la surface en ares. Exemple : 35,5.")
    m2 = int((Decimal(lu[1]) * M2[lu[2] or unite]).quantize(Decimal(1), ROUND_HALF_UP))
    if not 1 <= m2 <= 99_999_900:
        raise SurfaceInvalide("La surface doit être comprise entre 0,01 et 999 999 ares.")
    return m2


def ares(m2: int, separateur: str = "\u00a0") -> str:
    """Sans unité : 812 devient « 8,12 »."""
    return f"{Decimal(m2) / 100:,.2f}".replace(",", separateur).replace(".", ",")


def en_ares(m2: int) -> str:
    return ares(m2) + " a"
