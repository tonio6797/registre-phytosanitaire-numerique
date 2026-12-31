"""Parcelles, groupes et import Telepac (PAR-1 à PAR-10)."""

import base64
from dataclasses import asdict
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Query
from pydantic import BaseModel, BeforeValidator, ConfigDict

from app.api.dependances import Base, Exploitant, ToutCompte
from app.db.models import Parcelle, ParcelleCampagne, Plantation
from app.domain.parcellaire import libelle_culture
from app.services import cepages, communes, parcellaire
from app.services import parcelles as service

routeur = APIRouter(prefix="/api", tags=["parcelles"])

# `Base64Bytes` de Pydantic réencoderait le contenu dans `model_dump`.
Fichier = Annotated[bytes, BeforeValidator(lambda v: base64.b64decode(v, validate=True))]


class CepageLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cepage: str
    surface_m2: int | None
    annee: str | None
    lieu_dit: str | None


class ParcelleLue(BaseModel):
    id: int
    nom: str | None
    libelle: str
    campagne: str
    ilot: str | None
    numero: str | None
    insee: str | None
    # Nom de la commune, si son code est connu.
    commune: str | None
    culture: str
    precision: str | None
    bio: bool
    # Ce que dit la déclaration, quand l'exploitant l'a corrigé.
    corrections: list[str]
    surface_m2: int | None
    surface_saisie: bool
    surface_admissible_ares: int | None
    surface_contour_m2: int | None
    contour: list | None
    longitude: float | None
    latitude: float | None
    retiree: bool
    # Repris du casier viticole (PAR-14).
    cepages: list[CepageLu]
    # Total de ces plantations. Vide si l'une n'a pas de surface (PAR-16).
    surface_cvi_m2: int | None


class GroupeLu(BaseModel):
    id: int
    nom: str
    parcelles: list[int]


class ParcellaireLu(BaseModel):
    campagne: str | None
    campagnes: list[str]
    importe_le: datetime | None
    parcelles: list[ParcelleLue]
    groupes: list[GroupeLu]


class ParcelleSaisie(BaseModel):
    campagne: str
    nom: str | None = None
    # Telle que tapée. Vide : revenir à la surface du contour.
    surface: str = ""
    # « a » pour l'écran actuel. « ha » : page ouverte avant le passage aux ares.
    unite: str = "ha"
    # Absents : inchangés.
    precision: str | None = None
    bio: bool | None = None
    insee: str | None = None
    latitude: str | None = None
    longitude: str | None = None


class ParcelleNouvelle(ParcelleSaisie):
    etablissement_id: int
    precision: str = "001"


class ParcelleModifiee(ParcelleSaisie):
    retiree: bool = False


class LotModifie(BaseModel):
    etablissement_id: int
    campagne: str
    parcelles: list[int]
    # Absents : inchangés.
    precision: str | None = None
    bio: bool | None = None


class SurfaceReprise(BaseModel):
    parcelle_id: int
    # Celle que l'écran montrait : une autre depuis est refusée.
    surface_m2: int


class SurfacesReprises(BaseModel):
    etablissement_id: int
    campagne: str
    choix: list[SurfaceReprise]


class GroupeSaisi(BaseModel):
    nom: str
    parcelles: list[int]


class GroupeNouveau(GroupeSaisi):
    etablissement_id: int


class DossierRecu(BaseModel):
    etablissement_id: int
    fichier: Fichier
    campagne: str | None = None


class ImportValide(DossierRecu):
    campagne: str
    empreinte: str
    noms: dict[str, str] = {}
    choix: dict[str, int | None] = {}
    gardees: list[int] = []
    reprendre_pacage: bool = False


def _corrections(v: ParcelleCampagne) -> list[str]:
    declare = []
    if v.precision_saisie is not None:
        declare.append(libelle_culture(v.code_culture, v.precision).lower())
    if v.bio_saisi is not None:
        declare.append("bio" if v.bio else "non bio")
    return declare


def _lue(
    parcelle: Parcelle, campagne: str, noms: dict[str, str], plantees: list[Plantation]
) -> ParcelleLue | None:
    v = service.version_en_vigueur(parcelle, campagne)
    if v is None:
        return None
    return ParcelleLue(
        id=parcelle.id,
        nom=parcelle.nom,
        libelle=service.libelle(parcelle, v),
        campagne=v.campagne,
        ilot=v.ilot,
        numero=v.numero,
        insee=v.insee,
        commune=noms.get(v.insee or ""),
        culture=libelle_culture(v.code_culture, v.precision_retenue),
        precision=v.precision_retenue,
        bio=v.bio_retenu,
        corrections=_corrections(v),
        surface_m2=v.surface_m2,
        surface_saisie=v.surface_saisie_m2 is not None,
        surface_admissible_ares=v.surface_admissible_ares,
        surface_contour_m2=v.surface_contour_m2,
        contour=v.contour,
        longitude=v.longitude,
        latitude=v.latitude,
        retiree=service.est_retiree(parcelle, campagne),
        cepages=plantees,
        surface_cvi_m2=cepages.surface_plantee(plantees),
    )


@routeur.get("/parcelles", dependencies=[ToutCompte])
def lister(db: Base, etablissement_id: int, campagne: str | None = None) -> ParcellaireLu:
    """Par défaut, la campagne la plus récente."""
    toutes = service.toutes(db, etablissement_id)
    campagnes = service.campagnes(toutes)
    choisie = service.lire_campagne(campagne) if campagne else next(iter(campagnes), None)
    noms = communes.noms(db, (v.insee for p in toutes for v in p.versions))
    plantees = cepages.par_parcelle(db, etablissement_id)
    lues = [
        lue for p in toutes if choisie and (lue := _lue(p, choisie, noms, plantees.get(p.id, [])))
    ]
    dernier = service.dernier_import(db, etablissement_id, choisie) if choisie else None
    return ParcellaireLu(
        campagne=choisie,
        campagnes=campagnes,
        importe_le=dernier.importe_le if dernier else None,
        parcelles=lues,
        groupes=[
            GroupeLu(id=g.id, nom=g.nom, parcelles=[p.id for p in g.parcelles])
            for g in service.groupes(db, etablissement_id)
        ],
    )


class CommuneLue(BaseModel):
    insee: str
    nom: str
    codes_postaux: list[str]


@routeur.get("/communes", dependencies=[Exploitant])
def chercher_commune(db: Base, q: Annotated[str, Query(max_length=80)]) -> list[CommuneLue]:
    return [CommuneLue(**asdict(c)) for c in communes.chercher(db, q)]


@routeur.post("/parcelles", status_code=201, dependencies=[Exploitant])
def creer(corps: ParcelleNouvelle, db: Base) -> dict[str, int]:
    return {"id": service.creer(db, **corps.model_dump()).id}


@routeur.put("/parcelles", dependencies=[Exploitant])
def modifier_lot(corps: LotModifie, db: Base) -> dict[str, int]:
    return {"parcelles": service.modifier_lot(db, **corps.model_dump())}


@routeur.put("/parcelles/surfaces", dependencies=[Exploitant])
def reprendre_surfaces(corps: SurfacesReprises, db: Base) -> dict[str, int]:
    """Remplace la surface de parcelles par celle du casier viticole (PAR-16)."""
    plantees = cepages.par_parcelle(db, corps.etablissement_id)
    choix = [
        (c.parcelle_id, c.surface_m2, cepages.surface_plantee(plantees.get(c.parcelle_id, [])))
        for c in corps.choix
    ]
    return {
        "parcelles": service.reprendre_surfaces(db, corps.etablissement_id, corps.campagne, choix)
    }


@routeur.put("/parcelles/{parcelle_id}", dependencies=[Exploitant])
def modifier(parcelle_id: int, corps: ParcelleModifiee, db: Base) -> dict[str, int]:
    return {"id": service.modifier(db, parcelle_id, **corps.model_dump()).id}


@routeur.delete("/parcelles/{parcelle_id}", status_code=204, dependencies=[Exploitant])
def supprimer(parcelle_id: int, db: Base) -> None:
    service.supprimer(db, parcelle_id)


@routeur.post("/groupes", status_code=201, dependencies=[Exploitant])
def creer_groupe(corps: GroupeNouveau, db: Base) -> dict[str, int]:
    return {"id": service.enregistrer_groupe(db, **corps.model_dump()).id}


@routeur.put("/groupes/{groupe_id}", dependencies=[Exploitant])
def modifier_groupe(groupe_id: int, corps: GroupeSaisi, db: Base) -> dict[str, int]:
    return {"id": service.enregistrer_groupe(db, groupe_id=groupe_id, **corps.model_dump()).id}


@routeur.delete("/groupes/{groupe_id}", status_code=204, dependencies=[Exploitant])
def supprimer_groupe(groupe_id: int, db: Base) -> None:
    service.supprimer_groupe(db, groupe_id)


@routeur.post("/parcellaire/apercu", dependencies=[Exploitant])
def apercu(corps: DossierRecu, db: Base) -> dict:
    return asdict(parcellaire.apercu(db, **corps.model_dump()))


@routeur.post("/parcellaire/import", status_code=201, dependencies=[Exploitant])
def importer(corps: ImportValide, db: Base) -> dict[str, int]:
    return {"parcelles": parcellaire.importer(db, **corps.model_dump())}
