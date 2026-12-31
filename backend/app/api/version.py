"""Version de l'application (ADM-14)."""

from fastapi import APIRouter
from pydantic import BaseModel

from app.api.dependances import ToutCompte
from app.config import VERSION

# Un inconnu n'a pas à savoir quelle version tourne.
routeur = APIRouter(prefix="/api", tags=["version"], dependencies=[ToutCompte])


class VersionLue(BaseModel):
    version: str


@routeur.get("/version")
def lire() -> VersionLue:
    return VersionLue(version=VERSION)
