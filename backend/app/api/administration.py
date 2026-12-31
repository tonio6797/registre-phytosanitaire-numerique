"""Sauvegardes et état de l'instance (ADM-3, ADM-4)."""

from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.adapters import dgal_references
from app.api.dependances import Base, Exploitant, LesReglages
from app.services import referentiels, sauvegardes, taches

routeur = APIRouter(prefix="/api", tags=["administration"], dependencies=[Exploitant])

AGE_ALERTE = timedelta(hours=48)


class SauvegardeLue(BaseModel):
    nom: str
    date: datetime
    motif: str
    taille: int


class ReferentielLu(BaseModel):
    source: str
    publie_le: date | None
    # Dernière comparaison réussie avec la source officielle.
    verifie_le: datetime | None
    lignes: int
    ignorees: int
    campagnes: list[str]
    erreur: str | None


class EtatLu(BaseModel):
    derniere_sauvegarde: SauvegardeLue | None
    sauvegarde_ancienne: bool
    erreur_sauvegarde: str | None
    espace_libre: int
    referentiels: list[ReferentielLu]
    synchronisation_en_cours: bool
    cultures: int
    stades_vigne: int


def _lire(s: sauvegardes.Sauvegarde) -> SauvegardeLue:
    return SauvegardeLue(nom=s.nom, date=s.date, motif=s.motif, taille=s.taille)


@routeur.get("/sauvegardes")
def lister(reglages: LesReglages) -> list[SauvegardeLue]:
    return [_lire(s) for s in sauvegardes.lister(reglages)]


@routeur.post("/sauvegardes", status_code=201)
def creer(reglages: LesReglages) -> SauvegardeLue:
    return _lire(sauvegardes.sauvegarder(reglages, sauvegardes.MANUELLE))


@routeur.get("/sauvegardes/{nom}")
def telecharger(nom: str, reglages: LesReglages) -> FileResponse:
    trouvee = sauvegardes.trouver(reglages, nom)
    return FileResponse(trouvee.chemin, filename=trouvee.nom, media_type="application/vnd.sqlite3")


def _referentiel(db: Base, source: str) -> ReferentielLu:
    lots = referentiels.lots_en_place(db, source)
    execution = taches.derniere(db, source)
    return ReferentielLu(
        source=source,
        publie_le=lots[0].publie_le if lots else None,
        verifie_le=lots[0].verifie_le if lots else None,
        lignes=sum(lot.lignes for lot in lots),
        ignorees=sum(lot.ignorees for lot in lots),
        campagnes=[lot.campagne for lot in lots if lot.campagne],
        erreur=execution.message if execution and not execution.reussie else None,
    )


@routeur.post("/referentiels/synchronisation", status_code=202)
def synchroniser(requete: Request) -> None:
    """Rend la main tout de suite : la page d'état suit l'avancement."""
    requete.app.state.synchroniseur.lancer()


@routeur.get("/etat")
def etat(requete: Request, reglages: LesReglages, db: Base) -> EtatLu:
    toutes = sauvegardes.lister(reglages)
    derniere = toutes[0] if toutes else None
    execution = taches.derniere(db, taches.SAUVEGARDE)
    return EtatLu(
        derniere_sauvegarde=_lire(derniere) if derniere else None,
        sauvegarde_ancienne=derniere is None or datetime.now(UTC) - derniere.date > AGE_ALERTE,
        erreur_sauvegarde=execution.message if execution and not execution.reussie else None,
        espace_libre=sauvegardes.espace_libre(reglages),
        referentiels=[_referentiel(db, source) for source in referentiels.SOURCES],
        synchronisation_en_cours=requete.app.state.synchroniseur.en_cours,
        cultures=len(dgal_references.cultures()),
        # Sans les stades principaux, « Stade 6 » par exemple.
        stades_vigne=sum(s.code.isdecimal() for s in dgal_references.stades_vigne()),
    )
