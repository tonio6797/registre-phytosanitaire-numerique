"""Choix des sauvegardes quotidiennes à conserver."""

from collections.abc import Iterable
from datetime import datetime

JOURS, MOIS, ANNEES = 14, 12, 6


def a_conserver(dates: Iterable[datetime]) -> set[datetime]:
    """Garde la dernière sauvegarde des 14 derniers jours, 12 derniers mois et 6 dernières années.

    Les périodes sont comptées parmi les sauvegardes présentes, et non depuis l'heure actuelle :
    une horloge déréglée ne peut donc pas vider le dossier.
    """
    ordonnees = sorted(dates, reverse=True)
    gardees: set[datetime] = set()
    for modele, nombre in (("%Y-%m-%d", JOURS), ("%Y-%m", MOIS), ("%Y", ANNEES)):
        periodes: dict[str, datetime] = {}
        for date in ordonnees:
            periodes.setdefault(date.strftime(modele), date)
        gardees.update(list(periodes.values())[:nombre])
    return gardees
