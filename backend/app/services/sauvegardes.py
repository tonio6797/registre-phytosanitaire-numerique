"""Sauvegarde et restauration de la base (ADM-3).

Une sauvegarde est un fichier SQLite autonome, vérifié avant de porter son nom définitif.
"""

import fcntl
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.config import Reglages
from app.db.base import revisions_connues
from app.domain.rotation import a_conserver
from app.erreurs import Introuvable

QUOTIDIENNE = "quotidienne"
MANUELLE = "manuelle"
AVANT_MIGRATION = "avant-migration"
AVANT_RESTAURATION = "avant-restauration"

_NOM = re.compile(
    r"registre_(\d{8}T\d{12}Z)_(quotidienne|manuelle|avant-migration|avant-restauration)\.db"
)
_FORMAT = "%Y%m%dT%H%M%S%fZ"


class SauvegardeInvalide(Exception):
    """Le message est destiné à l'utilisateur."""


class InstanceActive(Exception):
    """Une autre instance utilise déjà ce dossier de données."""


@dataclass(frozen=True)
class Sauvegarde:
    chemin: Path
    date: datetime
    motif: str
    taille: int

    @property
    def nom(self) -> str:
        return self.chemin.name


@contextmanager
def verrou_exclusif(reglages: Reglages) -> Iterator[None]:
    """Garantit un seul processus sur la base : serveur ou restauration, jamais les deux."""
    reglages.dossier_donnees.mkdir(parents=True, exist_ok=True)
    with open(reglages.verrou, "a") as fichier:
        try:
            fcntl.flock(fichier, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise InstanceActive(
                f"Une instance utilise déjà {reglages.dossier_donnees}. Arrêtez-la d'abord."
            ) from None
        yield


def _synchroniser(chemin: Path) -> None:
    descripteur = os.open(chemin, os.O_RDONLY)
    try:
        os.fsync(descripteur)
    finally:
        os.close(descripteur)


def _copier(source: Path, destination: Path) -> None:
    """Copie cohérente même pendant une écriture, dans un fichier unique et vérifié."""
    partiel = destination.with_suffix(".part")
    partiel.unlink(missing_ok=True)
    try:
        # Mode 0600 : le fichier contient des données personnelles.
        os.close(os.open(partiel, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with (
            # mode=rw : relit aussi le journal après un arrêt brutal, sans créer la base.
            closing(sqlite3.connect(f"{source.resolve().as_uri()}?mode=rw", uri=True)) as origine,
            closing(sqlite3.connect(partiel)) as copie,
        ):
            origine.backup(copie)
            copie.execute("PRAGMA journal_mode = DELETE")
        verifier(partiel)
        _synchroniser(partiel)
        os.replace(partiel, destination)
        _synchroniser(destination.parent)
    finally:
        partiel.unlink(missing_ok=True)


def verifier(fichier: Path) -> None:
    """Refuse un fichier abîmé, étranger, ou créé par une version plus récente."""
    if not fichier.is_file():
        raise SauvegardeInvalide(f"Le fichier {fichier} est introuvable.")
    try:
        with closing(sqlite3.connect(f"{fichier.resolve().as_uri()}?mode=ro", uri=True)) as base:
            if base.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise SauvegardeInvalide("Ce fichier est abîmé.")
            if base.execute("PRAGMA foreign_key_check").fetchone():
                raise SauvegardeInvalide("Ce fichier contient des données incohérentes.")
            revision = base.execute("SELECT version_num FROM alembic_version").fetchone()
            base.execute("SELECT count(*) FROM compte")
    except sqlite3.DatabaseError as erreur:
        raise SauvegardeInvalide("Ce fichier n'est pas une sauvegarde du registre.") from erreur
    if revision is None or revision[0] not in revisions_connues():
        raise SauvegardeInvalide(
            "Cette sauvegarde vient d'une version plus récente. "
            "Mettez d'abord l'application à jour."
        )


def lister(reglages: Reglages) -> list[Sauvegarde]:
    if not reglages.sauvegardes.is_dir():
        return []
    trouvees = []
    for chemin in reglages.sauvegardes.iterdir():
        if correspondance := _NOM.fullmatch(chemin.name):
            date = datetime.strptime(correspondance[1], _FORMAT).replace(tzinfo=UTC)
            trouvees.append(Sauvegarde(chemin, date, correspondance[2], chemin.stat().st_size))
    return sorted(trouvees, key=lambda s: s.date, reverse=True)


def trouver(reglages: Reglages, nom: str) -> Sauvegarde:
    for sauvegarde in lister(reglages):
        if sauvegarde.nom == nom:
            return sauvegarde
    raise Introuvable("Cette sauvegarde n'existe plus.")


def sauvegarder(reglages: Reglages, motif: str, date: datetime | None = None) -> Sauvegarde:
    reglages.sauvegardes.mkdir(parents=True, exist_ok=True)
    date = date or datetime.now(UTC)
    nom = f"registre_{date.astimezone(UTC).strftime(_FORMAT)}_{motif}.db"
    chemin = reglages.sauvegardes / nom
    _copier(reglages.base, chemin)
    if motif == QUOTIDIENNE:
        _tourner(reglages)
    return trouver(reglages, nom)


def _tourner(reglages: Reglages) -> None:
    """Seules les sauvegardes quotidiennes expirent. Les autres répondent à un geste voulu."""
    quotidiennes = [s for s in lister(reglages) if s.motif == QUOTIDIENNE]
    gardees = a_conserver(s.date for s in quotidiennes)
    for sauvegarde in quotidiennes:
        if sauvegarde.date not in gardees:
            sauvegarde.chemin.unlink()


def restaurer(reglages: Reglages, fichier: Path) -> Sauvegarde | None:
    """Remplace la base, serveur arrêté. Rend la copie faite de la base remplacée."""
    with verrou_exclusif(reglages):
        verifier(fichier)
        ancienne = None
        if reglages.base.exists():
            try:
                ancienne = sauvegarder(reglages, AVANT_RESTAURATION)
            except SauvegardeInvalide, sqlite3.DatabaseError:
                # Base actuelle illisible : on la met de côté telle quelle, sans rien perdre.
                horodatage = datetime.now(UTC).strftime(_FORMAT)
                for suffixe in ("", "-wal", "-shm"):
                    actuel = Path(f"{reglages.base}{suffixe}")
                    if actuel.exists():
                        reglages.sauvegardes.mkdir(parents=True, exist_ok=True)
                        os.replace(
                            actuel, reglages.sauvegardes / f"abimee_{horodatage}.db{suffixe}"
                        )
        nouvelle = reglages.dossier_donnees / "restauration.db"
        _copier(fichier, nouvelle)
        with closing(sqlite3.connect(nouvelle)) as base, base:
            # Une session fermée depuis ne doit pas se rouvrir.
            base.execute("DELETE FROM session_compte")
        _synchroniser(nouvelle)
        # Un journal de l'ancienne base appliqué à la nouvelle la corromprait.
        for suffixe in ("-wal", "-shm"):
            Path(f"{reglages.base}{suffixe}").unlink(missing_ok=True)
        os.replace(nouvelle, reglages.base)
        _synchroniser(reglages.dossier_donnees)
        return ancienne


def espace_libre(reglages: Reglages) -> int:
    infos = os.statvfs(reglages.dossier_donnees)
    return infos.f_bavail * infos.f_frsize
