"""Cépages repris du casier viticole (PAR-14)."""

from dataclasses import asdict

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.dependances import Base, Exploitant, LesReglages
from app.api.parcelles import Fichier
from app.services import cepages as service

routeur = APIRouter(prefix="/api/cepages", tags=["parcelles"], dependencies=[Exploitant])


class FichierCvi(BaseModel):
    etablissement_id: int
    fichier: Fichier
    # Absents : proposés d'après le fichier.
    colonnes: dict[str, int | None] | None = None
    unite: str | None = None


class ImportCvi(FichierCvi):
    colonnes: dict[str, int | None]
    unite: str


class PlantationLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    commune: str | None
    insee: str | None
    section: str | None
    numero: str | None
    lieu_dit: str | None
    cepage: str
    surface_m2: int | None
    annee: str | None
    parcelle_id: int | None


class Lien(BaseModel):
    plantations: list[int]
    parcelle_id: int


class Lot(BaseModel):
    etablissement_id: int
    liens: list[Lien]


class Rattachement(BaseModel):
    etablissement_id: int
    plantations: list[int]
    parcelle_id: int | None


@routeur.get("")
def lister(db: Base, etablissement_id: int) -> list[PlantationLue]:
    return [PlantationLue.model_validate(p) for p in service.lister(db, etablissement_id)]


@routeur.post("/apercu")
def apercu(corps: FichierCvi, db: Base) -> dict:
    return asdict(service.apercu(db, **corps.model_dump()))


@routeur.post("/import", status_code=201)
def importer(corps: ImportCvi, db: Base) -> dict[str, int]:
    return service.importer(db, **corps.model_dump())


@routeur.get("/cadastre")
def rapprocher(db: Base, reglages: LesReglages, etablissement_id: int) -> dict:
    """Propose des rattachements d'après le plan cadastral (PAR-15).

    Une lecture : la base reste libre pour les autres pendant le téléchargement.
    """
    return asdict(service.rapprocher(db, etablissement_id, reglages.adresse_cadastre))


@routeur.put("/rattachements", status_code=204)
def rattacher(corps: Rattachement, db: Base) -> None:
    service.rattacher(db, **corps.model_dump())


@routeur.put("/rattachements/lot", status_code=204)
def rattacher_lot(corps: Lot, db: Base) -> None:
    """Tout ou rien : la transaction est annulée si un lien est refusé."""
    service.rattacher_lot(
        db, corps.etablissement_id, [(x.plantations, x.parcelle_id) for x in corps.liens]
    )
