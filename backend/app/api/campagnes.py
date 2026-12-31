"""Campagnes à proposer dans l'en-tête (ADM-13)."""

from datetime import date

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.api.dependances import Base, ToutCompte
from app.services import campagnes as service

routeur = APIRouter(prefix="/api/campagnes", tags=["campagnes"], dependencies=[ToutCompte])


class CampagneLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    annee: int
    debut: date
    fin: date


class ChoixLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    defaut: int
    campagnes: list[CampagneLue]


@routeur.get("")
def lister(db: Base, etablissement_id: int) -> ChoixLu:
    return ChoixLu.model_validate(service.lire(db, etablissement_id))
