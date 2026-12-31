"""Export du registre (EXP-1 à EXP-5). Tout compte peut le consulter, donc l'exporter."""

from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.api.dependances import Base, ToutCompte
from app.services import exports as service

routeur = APIRouter(prefix="/api/exports", tags=["exports"], dependencies=[ToutCompte])


class IncompleteLue(BaseModel):
    id: str
    jour: date
    produits: list[str]
    parcelles: list[str]
    manques: list[str]


class ApercuLu(BaseModel):
    debut: date
    fin: date
    interventions: int
    traitements: int
    traitements_incomplets: int
    incompletes: list[IncompleteLue]
    brouillons: int


@routeur.get("")
def apercu(db: Base, etablissement_id: int, debut: date, fin: date) -> ApercuLu:
    return ApercuLu(**asdict(service.apercu(db, etablissement_id, debut, fin)))


@routeur.get("/registre.zip")
def telecharger(db: Base, etablissement_id: int, debut: date, fin: date) -> Response:
    nom, contenu = service.archive(db, etablissement_id, debut, fin)
    entetes = {"Content-Disposition": f'attachment; filename="{nom}"'}
    return Response(contenu, media_type="application/zip", headers=entetes)
