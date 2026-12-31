"""Connexion SQLite, transactions et migrations."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event

MIGRATIONS = Path(__file__).parent / "migrations"


def creer_moteur(fichier: Path) -> Engine:
    moteur = create_engine(f"sqlite:///{fichier}", connect_args={"timeout": 10})

    @event.listens_for(moteur, "connect")
    def _regler(connexion, _):
        # Le pilote n'ouvre plus de transaction lui-même : voir _commencer.
        connexion.isolation_level = None
        connexion.execute("PRAGMA journal_mode = WAL")
        # FULL : une coupure de courant ne perd pas un enregistrement déjà confirmé.
        connexion.execute("PRAGMA synchronous = FULL")
        connexion.execute("PRAGMA foreign_keys = ON")

    @event.listens_for(moteur, "begin")
    def _commencer(connexion):
        # IMMEDIATE prend le verrou d'écriture d'emblée : pas d'échec entre lecture et écriture.
        ecriture = connexion.get_execution_options().get("ecriture", False)
        connexion.exec_driver_sql("BEGIN IMMEDIATE" if ecriture else "BEGIN")

    return moteur


def _config() -> Config:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS).replace("%", "%%"))
    return config


def revision_attendue() -> str:
    revision = ScriptDirectory.from_config(_config()).get_current_head()
    if revision is None:
        raise RuntimeError("Aucune migration trouvée")
    return revision


def revisions_connues() -> set[str]:
    return {r.revision for r in ScriptDirectory.from_config(_config()).walk_revisions()}


def revision_actuelle(moteur: Engine) -> str | None:
    with moteur.connect() as connexion:
        return MigrationContext.configure(connexion).get_current_revision()


def migrer(moteur: Engine, cible: str = "head") -> None:
    config = _config()
    with moteur.execution_options(ecriture=True).begin() as connexion:
        config.attributes["connexion"] = connexion
        command.upgrade(config, cible)
