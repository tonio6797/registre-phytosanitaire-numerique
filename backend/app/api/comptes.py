from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependances import Base, Exploitant
from app.api.schemas import CompteLu
from app.services import comptes

routeur = APIRouter(prefix="/api/comptes", tags=["comptes"], dependencies=[Exploitant])


class CompteCree(BaseModel):
    identifiant: str
    nom: str
    role: str
    mot_de_passe: str


class CompteModifie(BaseModel):
    nom: str
    role: str
    actif: bool


class MotDePasse(BaseModel):
    mot_de_passe: str


@routeur.get("")
def lister(db: Base) -> list[CompteLu]:
    return [CompteLu.model_validate(c) for c in comptes.lister(db)]


@routeur.post("", status_code=201)
def creer(corps: CompteCree, db: Base) -> CompteLu:
    return CompteLu.model_validate(comptes.creer(db, **corps.model_dump()))


@routeur.put("/{compte_id}")
def modifier(compte_id: int, corps: CompteModifie, db: Base) -> CompteLu:
    return CompteLu.model_validate(comptes.modifier(db, compte_id, **corps.model_dump()))


@routeur.put("/{compte_id}/mot-de-passe", status_code=204)
def reinitialiser(compte_id: int, corps: MotDePasse, db: Base) -> None:
    comptes.definir_mot_de_passe(db, comptes.obtenir(db, compte_id), corps.mot_de_passe)
