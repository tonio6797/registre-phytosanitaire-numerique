"""Commandes d'administration : serveur, sauvegarde, restauration, mot de passe."""

import argparse
import getpass
import logging
import os
import sys
from pathlib import Path

from app.config import lire_reglages
from app.db.base import creer_moteur
from app.erreurs import ErreurMetier
from app.services import comptes, sauvegardes


def _servir() -> None:
    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("alembic").setLevel(logging.WARNING)
    uvicorn.run(
        "app.main:creer_app",
        factory=True,
        host=os.environ.get("REGISTRE_ADRESSE", "127.0.0.1"),
        port=int(os.environ.get("REGISTRE_PORT", "8000")),
        workers=1,
        proxy_headers=True,
        forwarded_allow_ips=os.environ.get("REGISTRE_PROXYS", "127.0.0.1"),
        server_header=False,
        # Les adresses consultées ne vont pas dans les journaux.
        access_log=False,
    )


def _sauvegarder() -> None:
    print(sauvegardes.sauvegarder(lire_reglages(), sauvegardes.MANUELLE).chemin)


def _restaurer(fichier: str) -> None:
    reglages = lire_reglages()
    chemin = Path(fichier)
    if not chemin.is_absolute() and not chemin.exists():
        chemin = reglages.sauvegardes / fichier
    ancienne = sauvegardes.restaurer(reglages, chemin)
    print(f"Base restaurée depuis {chemin}.")
    if ancienne:
        print(f"La base remplacée est conservée : {ancienne.chemin}")
    print("Redémarrez l'application. Chacun devra se reconnecter.")


def _mot_de_passe(identifiant: str) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.db.models import Compte

    reglages = lire_reglages()
    if not reglages.base.exists():
        raise ErreurMetier(f"Aucune base dans {reglages.dossier_donnees}.")
    moteur = creer_moteur(reglages.base)
    with Session(moteur) as db:
        if not db.scalar(
            select(Compte.id).where(
                Compte.identifiant == comptes.normaliser_identifiant(identifiant)
            )
        ):
            raise ErreurMetier("Ce compte n'existe pas.")
    nouveau = getpass.getpass("Nouveau mot de passe : ")
    if nouveau != getpass.getpass("Confirmez : "):
        raise ErreurMetier("Les deux saisies diffèrent.")
    with Session(moteur.execution_options(ecriture=True)) as db, db.begin():
        compte = db.scalars(
            select(Compte).where(Compte.identifiant == comptes.normaliser_identifiant(identifiant))
        ).one()
        comptes.definir_mot_de_passe(db, compte, nouveau)
    print("Mot de passe changé.")


def principal(arguments: list[str] | None = None) -> int:
    analyseur = argparse.ArgumentParser(prog="registre")
    commandes = analyseur.add_subparsers(dest="commande", required=True)
    commandes.add_parser("servir", help="démarre l'application")
    commandes.add_parser("sauvegarder", help="crée une sauvegarde")
    commandes.add_parser("restaurer", help="remplace la base, application arrêtée").add_argument(
        "fichier"
    )
    commandes.add_parser("mot-de-passe", help="change un mot de passe oublié").add_argument(
        "identifiant"
    )
    choix = analyseur.parse_args(arguments)
    try:
        match choix.commande:
            case "servir":
                _servir()
            case "sauvegarder":
                _sauvegarder()
            case "restaurer":
                _restaurer(choix.fichier)
            case "mot-de-passe":
                _mot_de_passe(choix.identifiant)
    except (ErreurMetier, sauvegardes.SauvegardeInvalide, sauvegardes.InstanceActive) as erreur:
        print(erreur, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(principal())
