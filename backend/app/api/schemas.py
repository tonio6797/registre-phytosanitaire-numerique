from pydantic import BaseModel, ConfigDict


class CompteLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    identifiant: str
    nom: str
    role: str
    actif: bool


class EtablissementLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    siret: str
    nom: str
    type: str
    siren: str
    pacage: str | None
    actif: bool
    forme_juridique: str | None
    capital: str | None
    adresse: str | None
    code_postal: str | None
    commune: str | None
    siege: str | None
    numero_tva: str | None
    code_naf: str | None
    ville_rcs: str | None
    telephone: str | None
    courriel: str | None
