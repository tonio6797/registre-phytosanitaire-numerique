"""Tâches périodiques, dans le processus du serveur."""

import asyncio
import logging
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session, sessionmaker

from app.config import Reglages
from app.services import sauvegardes, taches
from app.services.referentiels import Synchroniseur, sources_dues

PARIS = ZoneInfo("Europe/Paris")
INTERVALLE = 10 * 60
REPRISE_APRES_ECHEC = 60 * 60
journal = logging.getLogger("registre")


def sauvegarde_due(derniere: datetime | None, maintenant: datetime, heure: int) -> bool:
    """Une par jour à partir de l'heure choisie. Une machine éteinte la nuit rattrape au réveil."""
    if derniere is None:
        return True
    local = maintenant.astimezone(PARIS)
    return derniere.astimezone(PARIS).date() < local.date() and local.hour >= heure


def executer(reglages: Reglages, fabrique: sessionmaker[Session], maintenant: datetime) -> bool:
    """Fait la sauvegarde si elle est due. Rend False en cas d'échec."""
    try:
        quotidiennes = [
            s for s in sauvegardes.lister(reglages) if s.motif == sauvegardes.QUOTIDIENNE
        ]
        derniere = quotidiennes[0].date if quotidiennes else None
        if not sauvegarde_due(derniere, maintenant, reglages.heure_sauvegarde):
            return True
        faite = sauvegardes.sauvegarder(reglages, sauvegardes.QUOTIDIENNE, maintenant)
    except Exception as erreur:
        journal.exception("Échec de la sauvegarde quotidienne")
        taches.noter(fabrique, taches.SAUVEGARDE, False, str(erreur) or type(erreur).__name__)
        return False
    journal.info("Sauvegarde %s terminée", faite.nom)
    taches.noter(fabrique, taches.SAUVEGARDE, True, faite.nom)
    return True


def mettre_a_jour(
    fabrique: sessionmaker[Session], synchroniseur: Synchroniseur, maintenant: datetime
) -> None:
    """Lance les synchronisations dues : à leur échéance, ou une heure après un échec."""
    try:
        with fabrique.begin() as db:
            dues = sources_dues(db, maintenant)
        synchroniseur.lancer(dues)
    except Exception:
        journal.exception("Échéance des référentiels non vérifiée")


async def boucle(
    reglages: Reglages, fabrique: sessionmaker[Session], synchroniseur: Synchroniseur
) -> None:
    prochaine_sauvegarde = 0.0
    while True:
        if time.monotonic() >= prochaine_sauvegarde:
            reussi = await asyncio.to_thread(executer, reglages, fabrique, datetime.now(PARIS))
            prochaine_sauvegarde = time.monotonic() + (0 if reussi else REPRISE_APRES_ECHEC)
        await asyncio.to_thread(mettre_a_jour, fabrique, synchroniseur, datetime.now(PARIS))
        await asyncio.sleep(INTERVALLE)
