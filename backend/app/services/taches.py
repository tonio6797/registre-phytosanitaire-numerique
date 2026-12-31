"""Journal des tâches de fond (ADM-4)."""

import logging

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import ExecutionTache

SAUVEGARDE = "sauvegarde"
EPHY = "ephy"
IFT = "ift"
COMMUNES = "communes"
_CONSERVEES = 200
journal = logging.getLogger("registre")


def noter(fabrique: sessionmaker[Session], tache: str, reussie: bool, message: str = "") -> None:
    """Ne lève jamais : un disque plein ne doit pas arrêter le planificateur."""
    try:
        with fabrique.begin() as db:
            db.add(ExecutionTache(tache=tache, reussie=reussie, message=message[:500]))
            db.flush()
            recentes = (
                select(ExecutionTache.id).order_by(ExecutionTache.id.desc()).limit(_CONSERVEES)
            )
            db.execute(delete(ExecutionTache).where(ExecutionTache.id.not_in(recentes)))
    except Exception:
        journal.exception("Résultat de la tâche %s non enregistré", tache)


def derniere(db: Session, tache: str) -> ExecutionTache | None:
    return db.scalar(
        select(ExecutionTache)
        .where(ExecutionTache.tache == tache)
        .order_by(ExecutionTache.id.desc())
        .limit(1)
    )
