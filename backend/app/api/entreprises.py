from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.adapters.entreprises import annuaire
from app.api.dependances import Exploitant
from app.erreurs import ErreurMetier

routeur = APIRouter(prefix="/api/entreprises", tags=["entreprises"], dependencies=[Exploitant])


class PropositionLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    siret: str
    nom: str
    enseigne: str | None
    adresse: str | None
    code_postal: str | None
    commune: str | None
    siege: str | None
    forme_juridique: str | None
    code_naf: str | None
    numero_tva: str
    ouvert: bool


@routeur.get("")
def rechercher(q: str = "") -> list[PropositionLue]:
    try:
        return [PropositionLue.model_validate(p) for p in annuaire.rechercher(q)]
    except annuaire.AnnuaireIndisponible:
        raise ErreurMetier(
            "L'annuaire des entreprises ne répond pas. Remplissez les champs à la main.",
            statut=503,
        ) from None
