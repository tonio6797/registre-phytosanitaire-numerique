"""Synchronisation des référentiels officiels (PRO-1, PRO-5, IFT-1, PAR-12, ADM-4).

Un fichier est téléchargé et contrôlé en entier avant de toucher à la base. Il remplace alors
l'ancien en une transaction : un échec laisse toujours les données précédentes en place.
"""

import hashlib
import logging
import threading
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, insert, select
from sqlalchemy.orm import Session, sessionmaker

from app.adapters import communes
from app.adapters.ephy import catalogue
from app.adapters.ift import doses
from app.adapters.source import SourceInvalide, telecharger
from app.config import Reglages
from app.db.models import (
    CommuneOfficielle,
    ConditionEmploi,
    DoseReference,
    ImportLot,
    Produit,
    Usage,
    maintenant,
)
from app.domain.texte import mots_de_commune
from app.services import taches

# Délai entre deux vérifications. Les communes changent surtout au 1er janvier.
PERIODES = {
    taches.EPHY: timedelta(days=7),
    taches.IFT: timedelta(days=7),
    taches.COMMUNES: timedelta(days=30),
}
SOURCES = tuple(PERIODES)
REPRISE_APRES_ECHEC = timedelta(hours=1)
CAMPAGNES_SUIVIES = 3
# Sous ce seuil, le nouveau fichier est jugé incomplet.
PART_MINIMALE = 0.8

journal = logging.getLogger("registre")


def dernier_lot(db: Session, source: str, campagne: str | None = None) -> ImportLot | None:
    return db.scalar(
        select(ImportLot)
        .where(ImportLot.source == source, ImportLot.campagne.is_(campagne))
        .order_by(ImportLot.id.desc())
        .limit(1)
    )


def lots_en_place(db: Session, source: str) -> list[ImportLot]:
    """Le dernier lot de chaque campagne, la plus récente d'abord."""
    derniers = select(func.max(ImportLot.id)).group_by(ImportLot.source, ImportLot.campagne)
    return list(
        db.scalars(
            select(ImportLot)
            .where(ImportLot.source == source, ImportLot.id.in_(derniers))
            .order_by(ImportLot.campagne.desc())
        )
    )


def _deja_charge(
    fabrique: sessionmaker[Session], source: str, campagne: str | None, empreinte: str, analyse: int
) -> bool:
    with fabrique.begin() as db:
        lot = dernier_lot(db, source, campagne)
        if lot is None or (lot.empreinte, lot.analyse) != (empreinte, analyse):
            return False
        lot.verifie_le = maintenant()
        return True


def _refuser_baisse(quoi: str, avant: int, apres: int) -> None:
    if apres < avant * PART_MINIMALE:
        raise SourceInvalide(
            f"Le nouveau fichier contient {apres} {quoi} au lieu de {avant} : il semble incomplet."
        )


def _compter(db: Session, modele, *filtres) -> int:
    return db.scalar(select(func.count()).select_from(modele).where(*filtres)) or 0


def _charger_ephy(reglages: Reglages, fabrique: sessionmaker[Session]) -> str:
    contenu = telecharger(reglages.adresse_ephy, catalogue.TAILLE_MAX)
    empreinte = hashlib.sha256(contenu).hexdigest()
    if _deja_charge(fabrique, taches.EPHY, None, empreinte, catalogue.ANALYSE):
        return "Catalogue inchangé."
    lu = catalogue.analyser(contenu)
    with fabrique.begin() as db:
        _refuser_baisse("produits", _compter(db, Produit), len(lu.produits))
        _refuser_baisse("usages", _compter(db, Usage), len(lu.usages))
        db.execute(delete(ConditionEmploi))
        db.execute(delete(Usage))
        db.execute(delete(Produit))
        db.execute(insert(Produit), lu.produits)
        db.execute(insert(Usage), lu.usages)
        db.execute(insert(ConditionEmploi), lu.conditions)
        db.add(
            ImportLot(
                source=taches.EPHY,
                empreinte=empreinte,
                analyse=catalogue.ANALYSE,
                publie_le=lu.publie_le,
                lignes=len(lu.produits),
                ignorees=lu.ignores,
            )
        )
    return f"{len(lu.produits)} produits chargés."


def _charger_ift(reglages: Reglages, fabrique: sessionmaker[Session]) -> str:
    adresse = reglages.adresse_ift
    campagnes = doses.lire_campagnes(telecharger(f"{adresse}/campagnes", doses.TAILLE_MAX))
    chargees = []
    for campagne in campagnes[:CAMPAGNES_SUIVIES]:
        contenu = telecharger(
            f"{adresse}/doses-reference/{campagne}/{doses.VIGNE_GROUPE}/csv", doses.TAILLE_MAX
        )
        empreinte = hashlib.sha256(contenu).hexdigest()
        if _deja_charge(fabrique, taches.IFT, campagne, empreinte, doses.ANALYSE):
            continue
        lues = doses.analyser(contenu, campagne)
        with fabrique.begin() as db:
            avant = _compter(db, DoseReference, DoseReference.campagne == campagne)
            _refuser_baisse("doses", avant, len(lues))
            db.execute(delete(DoseReference).where(DoseReference.campagne == campagne))
            db.execute(insert(DoseReference), lues)
            db.add(
                ImportLot(
                    source=taches.IFT,
                    campagne=campagne,
                    empreinte=empreinte,
                    analyse=doses.ANALYSE,
                    lignes=len(lues),
                    ignorees=0,
                )
            )
        chargees.append(campagne)
    return f"Campagnes chargées : {', '.join(chargees)}." if chargees else "Doses inchangées."


def communes_connues(db: Session) -> list[tuple[communes.Commune, bool]]:
    """Chaque commune, et si elle existe encore. Avant la première mise à jour : la liste livrée."""
    connues = [
        (communes.Commune(c.insee, c.nom, tuple(c.codes_postaux.split())), c.actuelle)
        for c in db.execute(
            select(
                CommuneOfficielle.insee,
                CommuneOfficielle.nom,
                CommuneOfficielle.codes_postaux,
                CommuneOfficielle.actuelle,
            )
        )
    ]
    return connues or [(c, True) for c in communes.livrees()]


def _ecrire_communes(
    db: Session, actuelles: Iterable[communes.Commune], anciennes: Iterable[communes.Commune] = ()
) -> None:
    db.execute(delete(CommuneOfficielle))
    db.execute(
        insert(CommuneOfficielle),
        [
            {
                "insee": c.insee,
                "nom": c.nom,
                "codes_postaux": " ".join(c.codes_postaux),
                "recherche": " ".join(mots_de_commune(c.nom)),
                "actuelle": actuelle,
            }
            for liste, actuelle in ((actuelles, True), (anciennes, False))
            for c in liste
        ],
    )


def installer_communes(fabrique: sessionmaker[Session]) -> None:
    """Pose la liste livrée au premier démarrage : l'instance peut n'avoir jamais de réseau."""
    with fabrique.begin() as db:
        if db.scalar(select(CommuneOfficielle.insee).limit(1)) is None:
            _ecrire_communes(db, communes.livrees())


def _charger_communes(reglages: Reglages, fabrique: sessionmaker[Session]) -> str:
    contenu = telecharger(reglages.adresse_communes, communes.TAILLE_MAX)
    empreinte = hashlib.sha256(contenu).hexdigest()
    if _deja_charge(fabrique, taches.COMMUNES, None, empreinte, communes.ANALYSE):
        return "Communes inchangées."
    lues = communes.analyser(contenu)
    with fabrique.begin() as db:
        connues = communes_connues(db)
        _refuser_baisse("communes", sum(actuelle for _, actuelle in connues), len(lues))
        anciennes = communes.disparues((c for c, _ in connues), lues)
        _ecrire_communes(db, lues, anciennes)
        db.add(
            ImportLot(
                source=taches.COMMUNES,
                empreinte=empreinte,
                analyse=communes.ANALYSE,
                lignes=len(lues),
                ignorees=0,
            )
        )
    return f"{len(lues)} communes chargées."


_CHARGEMENTS = {
    taches.EPHY: _charger_ephy,
    taches.IFT: _charger_ift,
    taches.COMMUNES: _charger_communes,
}


def synchroniser(reglages: Reglages, fabrique: sessionmaker[Session], source: str) -> bool:
    """Ne lève jamais : le résultat est noté pour la page d'état."""
    try:
        message = _CHARGEMENTS[source](reglages, fabrique)
    except SourceInvalide as erreur:
        journal.warning("Référentiel %s non mis à jour : %s", source, erreur)
        taches.noter(fabrique, source, False, str(erreur))
        return False
    except Exception as erreur:
        journal.exception("Échec de la synchronisation %s", source)
        taches.noter(fabrique, source, False, f"Erreur inattendue ({type(erreur).__name__}).")
        return False
    journal.info("Référentiel %s : %s", source, message)
    taches.noter(fabrique, source, True, message)
    return True


def _lecture_perimee(db: Session, source: str) -> bool:
    """Chargé par une version qui lisait moins de choses : inutile d'attendre une semaine."""
    actuelle = {taches.EPHY: catalogue.ANALYSE, taches.COMMUNES: communes.ANALYSE}.get(source)
    lot = dernier_lot(db, source)
    return actuelle is not None and lot is not None and lot.analyse != actuelle


def sources_dues(db: Session, jour: datetime) -> list[str]:
    dues = []
    for source in SOURCES:
        execution = taches.derniere(db, source)
        if execution is not None:
            delai = PERIODES[source] if execution.reussie else REPRISE_APRES_ECHEC
            if jour - execution.terminee_le < delai and not (
                execution.reussie and _lecture_perimee(db, source)
            ):
                continue
        dues.append(source)
    return dues


class Synchroniseur:
    """Une seule synchronisation à la fois, hors des requêtes : elle peut durer une minute."""

    def __init__(self, reglages: Reglages, fabrique: sessionmaker[Session]) -> None:
        self._reglages = reglages
        self._fabrique = fabrique
        self._verrou = threading.Lock()
        self._fil: threading.Thread | None = None

    @property
    def en_cours(self) -> bool:
        return self._fil is not None and self._fil.is_alive()

    def lancer(self, sources: tuple[str, ...] | list[str] = SOURCES) -> None:
        with self._verrou:
            if self.en_cours or not sources:
                return
            # « daemon » : un arrêt n'attend pas le réseau, et la base annule ce qui est inachevé.
            self._fil = threading.Thread(
                target=self._executer, args=(tuple(sources),), name="referentiels", daemon=True
            )
            self._fil.start()

    def _executer(self, sources: tuple[str, ...]) -> None:
        for source in sources:
            synchroniser(self._reglages, self._fabrique, source)

    def attendre(self, delai: float) -> None:
        if self._fil is not None:
            self._fil.join(delai)


def date_catalogue(db: Session) -> date | None:
    lot = dernier_lot(db, taches.EPHY)
    return lot.publie_le if lot else None
