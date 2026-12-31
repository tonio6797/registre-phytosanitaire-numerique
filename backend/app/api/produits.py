"""Catalogue des produits, pour tous les comptes (PRO-2, PRO-3, PRO-5, PRO-7)."""

from datetime import date, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from pydantic import BaseModel, BeforeValidator, ConfigDict

from app.adapters.ephy import catalogue
from app.api.dependances import Base, LaSession, ToutCompte
from app.db.models import Produit
from app.domain.produits import Situation
from app.domain.protection import vingt_metres_riverains
from app.services import produits as service
from app.services import referentiels, utilisation

routeur = APIRouter(prefix="/api/produits", tags=["produits"], dependencies=[ToutCompte])

# Les nombres décimaux voyagent en texte : JavaScript les arrondirait.
DecimalTexte = Annotated[str, BeforeValidator(lambda v: format(v, "f"))]


class ProduitTrouve(BaseModel):
    amm: str
    nom: str
    autres_noms: list[str]
    type: str
    fonctions: str | None
    amateur: bool
    situation: Situation
    utilisable: bool
    retire_le: date | None
    fin_utilisation: date | None


class ResultatsLus(BaseModel):
    catalogue_du: date | None
    autorises: int
    total: int
    approches: bool
    produits: list[ProduitTrouve]


class FavoriLu(BaseModel):
    amm: str
    nom: str
    # Absent si le produit n'est plus dans le catalogue.
    produit: ProduitTrouve | None


class UsageFaitLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cible: str | None
    mode: str | None
    applications: int
    maximum: int | None
    parcelles: list[str]


class UtiliseLu(BaseModel):
    amm: str | None
    nom: str
    # Absent si le produit n'est pas, ou plus, dans le catalogue.
    produit: ProduitTrouve | None
    passages: int
    dernier: date
    usages: list[UsageFaitLu]


class UtilisationLue(BaseModel):
    annee: int
    produits: list[UtiliseLu]


class UsageLu(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    libelle: str
    mode: str | None
    cible: str | None
    etat: str
    dose: DecimalTexte | None
    unite: str | None
    stade_min: str | None
    stade_max: str | None
    delai_recolte_jours: int | None
    delai_recolte_stade: str | None
    applications_max: int | None
    intervalle_jours: int | None
    fin_utilisation: date | None
    condition: str | None
    znt_aquatique: int | None
    znt_arthropodes: int | None
    znt_plantes: int | None


class DoseLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    campagne: str
    type_dose: str
    cible: str | None
    dose: DecimalTexte | None
    unite: str | None
    segment: str
    biocontrole: bool


class RentreeLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    heures: int | None
    texte: str | None
    explication: str


class ConditionLue(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    categorie: str
    texte: str


class ProduitLu(ProduitTrouve):
    catalogue_du: date | None
    titulaire: str | None
    substances: str | None
    amm_reference: str | None
    usages: list[UsageLu]
    doses_reference: list[DoseLue]
    # Absents si le catalogue ne donne pas, ou pas encore, les mentions de danger.
    rentree: RentreeLue | None
    # Faux : 10 ou 20 mètres, selon un classement que le catalogue ne donne pas.
    riverains_20m: bool | None
    conditions: list[ConditionLue]


def _aujourd_hui() -> date:
    return datetime.now(ZoneInfo("Europe/Paris")).date()


def _resume(produit: Produit, jour: date) -> dict:
    return {
        "amm": produit.amm,
        "nom": produit.nom,
        "autres_noms": produit.autres_noms.split(" | ") if produit.autres_noms else [],
        "type": produit.type,
        "fonctions": produit.fonctions,
        "amateur": produit.amateur,
        "situation": service.situation_de(produit),
        "utilisable": service.utilisable(produit, jour),
        "retire_le": produit.retire_le,
        "fin_utilisation": produit.fin_utilisation,
    }


@routeur.get("")
def rechercher(db: Base, q: str = "") -> ResultatsLus:
    jour = _aujourd_hui()
    trouves = service.rechercher(db, q, jour)
    return ResultatsLus(
        catalogue_du=referentiels.date_catalogue(db),
        autorises=service.compter_autorises(db),
        total=trouves.total,
        approches=trouves.approches,
        produits=[ProduitTrouve(**_resume(p, jour)) for p in trouves.produits],
    )


@routeur.get("/favoris")
def favoris(db: Base, session: LaSession) -> list[FavoriLu]:
    jour = _aujourd_hui()
    return [
        FavoriLu(
            amm=favori.amm,
            nom=produit.nom if produit else favori.nom,
            produit=ProduitTrouve(**_resume(produit, jour)) if produit else None,
        )
        for favori, produit in service.favoris(db, session.compte_id)
    ]


@routeur.get("/utilises")
def utilises(db: Base, etablissement_id: int, annee: int | None = None) -> UtilisationLue:
    """Produits d'une campagne, et nombre d'applications (PRO-9)."""
    jour = _aujourd_hui()
    lue = utilisation.lire(db, etablissement_id, annee)
    return UtilisationLue(
        annee=lue.annee,
        produits=[
            UtiliseLu(
                amm=u.amm,
                nom=u.nom,
                produit=ProduitTrouve(**_resume(u.produit, jour)) if u.produit else None,
                passages=u.passages,
                dernier=u.dernier,
                usages=[UsageFaitLu.model_validate(x) for x in u.usages],
            )
            for u in lue.produits
        ],
    )


@routeur.put("/{amm}/favori", status_code=204)
def ajouter_favori(amm: str, db: Base, session: LaSession) -> None:
    service.ajouter_favori(db, session.compte_id, amm)


@routeur.delete("/{amm}/favori", status_code=204)
def retirer_favori(amm: str, db: Base, session: LaSession) -> None:
    service.retirer_favori(db, session.compte_id, amm)


@routeur.get("/{amm}")
def lire(amm: str, db: Base) -> ProduitLu:
    produit = service.lire(db, amm)
    conditions = service.conditions(db, produit)
    mentions = produit.mentions
    return ProduitLu(
        **_resume(produit, _aujourd_hui()),
        catalogue_du=referentiels.date_catalogue(db),
        titulaire=produit.titulaire,
        substances=produit.substances,
        amm_reference=produit.amm_reference,
        usages=service.usages(db, produit),
        doses_reference=service.doses_reference(db, produit),
        rentree=service.rentree(produit, conditions),
        riverains_20m=None if mentions is None else vingt_metres_riverains(mentions.split()),
        conditions=[c for c in conditions if c.categorie != catalogue.RENTREE],
    )
