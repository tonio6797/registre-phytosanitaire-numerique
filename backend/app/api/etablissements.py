from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependances import Base, Exploitant, ToutCompte
from app.api.schemas import EtablissementLu
from app.services import etablissements

routeur = APIRouter(prefix="/api/etablissements", tags=["établissements"])


class EtablissementSaisi(BaseModel):
    siret: str
    nom: str
    type: str
    pacage: str | None = None
    actif: bool = True
    forme_juridique: str | None = None
    capital: str | None = None
    adresse: str | None = None
    code_postal: str | None = None
    commune: str | None = None
    siege: str | None = None
    numero_tva: str | None = None
    code_naf: str | None = None
    ville_rcs: str | None = None
    telephone: str | None = None
    courriel: str | None = None


@routeur.get("", dependencies=[ToutCompte])
def lister(db: Base) -> list[EtablissementLu]:
    return [EtablissementLu.model_validate(e) for e in etablissements.lister(db)]


@routeur.post("", status_code=201, dependencies=[Exploitant])
def creer(corps: EtablissementSaisi, db: Base) -> EtablissementLu:
    return EtablissementLu.model_validate(etablissements.enregistrer(db, **corps.model_dump()))


@routeur.put("/{etablissement_id}", dependencies=[Exploitant])
def modifier(etablissement_id: int, corps: EtablissementSaisi, db: Base) -> EtablissementLu:
    return EtablissementLu.model_validate(
        etablissements.enregistrer(db, etablissement_id=etablissement_id, **corps.model_dump())
    )


@routeur.delete("/{etablissement_id}", status_code=204, dependencies=[Exploitant])
def supprimer(etablissement_id: int, db: Base) -> None:
    etablissements.supprimer(db, etablissement_id)
