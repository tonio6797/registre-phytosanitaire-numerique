"""Lecture des usages E-Phy et situation d'un produit."""

from datetime import date
from enum import StrEnum


class Situation(StrEnum):
    AUTORISE = "autorise"
    SANS_USAGE_VIGNE = "sans_usage_vigne"
    USAGE_RETIRE = "usage_retire"
    RETIRE = "retire"


def decouper_usage(libelle: str) -> tuple[str, str | None, str | None]:
    """Culture, mode d'application et cible d'un libellé « culture*mode*cible »."""
    parties = [p.strip() for p in libelle.split("*")]
    match parties:
        # La dernière partie précise l'âge de la vigne, pas ce qu'on vise.
        case [culture, "Désherbage", *_]:
            return culture, "Désherbage", "Désherbage"
        case [culture, mode, cible]:
            return culture, mode, cible
        case [culture, cible]:
            return culture, None, cible
        case _:
            return parties[0], None, None


def situation(produit_autorise: bool, usage_vigne: str | None) -> Situation:
    if not produit_autorise:
        return Situation.RETIRE
    match usage_vigne:
        case None:
            return Situation.SANS_USAGE_VIGNE
        case "autorise":
            return Situation.AUTORISE
        case _:
            return Situation.USAGE_RETIRE


def encore_utilisable(situation: Situation, fin_utilisation: date | None, jour: date) -> bool:
    """Un produit ou un usage retiré garde souvent un délai d'utilisation."""
    if situation is Situation.AUTORISE:
        return True
    return (
        situation is not Situation.SANS_USAGE_VIGNE
        and fin_utilisation is not None
        and fin_utilisation >= jour
    )
