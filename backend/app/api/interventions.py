"""Registre des interventions (INT-1 à INT-10, INT-12)."""

from dataclasses import asdict
from datetime import date, datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.adapters.dgal_references import stades_vigne
from app.api.dependances import Base, LaSession, ToutCompte, exiger
from app.db.models import Brouillon, Intervention
from app.domain.doses import UNITES_COURANTES, ecrire
from app.domain.roles import Role
from app.domain.saisie import Saisie
from app.services import interventions as service

routeur = APIRouter(prefix="/api", tags=["interventions"])

# Le lecteur consulte. L'opérateur enregistre et corrige, comme l'exploitant.
SAISIE = [Depends(exiger(Role.EXPLOITANT, Role.OPERATEUR), scope="function")]


class ProduitLu(BaseModel):
    ligne: int
    produit: str
    amm: str | None
    dose: str
    unite: str
    cible: str | None
    mode: str | None


class InterventionResumee(BaseModel):
    id: str
    numero: int
    date: date
    statut: str
    stade: str | None
    parcelles: list[str]
    surface_m2: int
    produits: list[ProduitLu]
    prestataire: str | None
    a_completer: int


class BrouillonLu(BaseModel):
    id: str
    auteur: str
    modifie_le: datetime
    saisie: Saisie


class RegistreLu(BaseModel):
    campagne: int
    campagnes: list[int]
    interventions: list[InterventionResumee]
    brouillons: list[BrouillonLu]


class VersionLue(BaseModel):
    numero: int
    action: str
    auteur: str
    le: datetime
    motif: str | None
    etat: dict


class InterventionLue(BaseModel):
    id: str
    campagne: int
    numero: int
    etablissement_id: int
    version: int
    statut: str
    etat: dict
    saisie: Saisie
    avertissements: list[str]
    a_completer: list[str]
    versions: list[VersionLue]


class NumeroLu(BaseModel):
    campagne: int
    # Celui du prochain traitement, si personne n'en enregistre un autre avant.
    numero: int


class ReprisesLues(BaseModel):
    parcelles: list[int]
    stade: str | None
    volume: str
    produits: list[ProduitLu]


class StadeLu(BaseModel):
    code: str
    libelle: str


class ReferencesLues(BaseModel):
    stades: list[StadeLu]
    unites: list[str]


class SaisieVerifiee(BaseModel):
    etablissement_id: int
    saisie: Saisie
    intervention_id: str | None = None


class Verification(BaseModel):
    avertissements: list[str]
    a_completer: list[str]
    rentree: str | None


class RentreeEnCours(BaseModel):
    id: str
    date: date
    parcelles: list[str]
    message: str


class InterventionNouvelle(BaseModel):
    etablissement_id: int
    cle: str
    saisie: Saisie
    brouillon: str | None = None


class InterventionCorrigee(BaseModel):
    version: int
    cle: str
    saisie: Saisie
    motif: str | None = None


class InterventionAnnulee(BaseModel):
    version: int
    cle: str
    motif: str = ""


class BrouillonGarde(BaseModel):
    etablissement_id: int
    saisie: Saisie


def _produit(p: dict) -> ProduitLu:
    return ProduitLu(**(p | {"dose": ecrire(p["dose"]).replace(",", ".")}))


def _resume(i: Intervention) -> InterventionResumee:
    lue = service.relire(i)
    return InterventionResumee(
        id=i.id,
        numero=i.numero,
        date=i.jour,
        statut=i.statut,
        stade=i.stade,
        parcelles=[x["parcelle"] for x in lue.parcelles],
        surface_m2=sum(x["surface_traitee_m2"] for x in lue.parcelles),
        produits=[_produit(p) for p in lue.produits],
        prestataire=i.prestataire_nom,
        a_completer=0 if i.statut == service.ANNULE else len(service.a_completer(lue)),
    )


def _lire(db: Base, i: Intervention) -> InterventionLue:
    lue = service.relire(i)
    vivante = i.statut != service.ANNULE
    return InterventionLue(
        id=i.id,
        campagne=i.campagne,
        numero=i.numero,
        etablissement_id=i.etablissement_id,
        version=i.version,
        statut=i.statut,
        etat=service.etat(i),
        saisie=service.saisie_de(i),
        avertissements=service.avertissements(db, lue, i.id) if vivante else [],
        a_completer=service.a_completer(lue) if vivante else [],
        versions=[
            VersionLue(
                numero=r.numero,
                action=r.action,
                auteur=r.auteur,
                le=r.le,
                motif=r.motif,
                etat=r.etat,
            )
            for r in reversed(i.revisions)
        ],
    )


def _brouillon(b: Brouillon) -> BrouillonLu:
    return BrouillonLu(id=b.id, auteur=b.compte.nom, modifie_le=b.modifie_le, saisie=b.saisie)


@routeur.get("/interventions", dependencies=[ToutCompte])
def lister(db: Base, etablissement_id: int, campagne: int | None = None) -> RegistreLu:
    """Par défaut, la dernière campagne où quelque chose est enregistré."""
    connues = service.campagnes(db, etablissement_id)
    choisie = campagne or next(iter(connues), None)
    if choisie is None:
        choisie, _ = service.prochain_numero(db, etablissement_id, service.aujourd_hui())
    return RegistreLu(
        campagne=choisie,
        campagnes=connues,
        interventions=[_resume(i) for i in service.lister(db, etablissement_id, choisie)],
        brouillons=[_brouillon(b) for b in service.brouillons(db, etablissement_id)],
    )


@routeur.get("/interventions/references", dependencies=[ToutCompte])
def references() -> ReferencesLues:
    return ReferencesLues(
        stades=[StadeLu(**asdict(s)) for s in stades_vigne()], unites=list(UNITES_COURANTES)
    )


@routeur.get("/interventions/rentrees", dependencies=[ToutCompte])
def rentrees(db: Base, etablissement_id: int) -> list[RentreeEnCours]:
    """Délais de rentrée en cours, pour l'accueil (ADM-11)."""
    return [
        RentreeEnCours(
            id=i.id, date=i.jour, parcelles=[x["parcelle"] for x in lue.parcelles], message=message
        )
        for i, lue, message in service.rentrees_en_cours(db, etablissement_id)
    ]


@routeur.get("/interventions/numero", dependencies=[ToutCompte])
def numero(db: Base, etablissement_id: int, jour: date) -> NumeroLu:
    """Numéro qu'aurait un traitement fait ce jour-là (INT-13)."""
    campagne, suivant = service.prochain_numero(db, etablissement_id, jour)
    return NumeroLu(campagne=campagne, numero=suivant)


@routeur.get("/interventions/reprises", dependencies=[ToutCompte])
def reprises(db: Base, etablissement_id: int) -> ReprisesLues:
    derniere, produits = service.reprises(db, etablissement_id)
    saisie = service.saisie_de(derniere) if derniere else None
    return ReprisesLues(
        parcelles=[p.id for p in saisie.parcelles] if saisie else [],
        stade=derniere.stade if derniere else None,
        volume=saisie.volume if saisie else "",
        produits=[_produit(p) for p in produits],
    )


@routeur.post("/interventions/verification", dependencies=SAISIE)
def verifier(corps: SaisieVerifiee, db: Base) -> Verification:
    """Ce qu'il faut savoir avant d'enregistrer. N'enregistre rien."""
    avant = service.obtenir(db, corps.intervention_id) if corps.intervention_id else None
    lue = service.lire(db, corps.etablissement_id, corps.saisie, avant)
    return Verification(
        avertissements=service.avertissements(db, lue, corps.intervention_id),
        a_completer=service.a_completer(lue),
        rentree=delai.message if (delai := service.rentree(db, lue)) else None,
    )


@routeur.post("/interventions", status_code=201, dependencies=SAISIE)
def creer(corps: InterventionNouvelle, db: Base, session: LaSession) -> dict[str, str]:
    i = service.creer(
        db,
        session.compte,
        etablissement_id=corps.etablissement_id,
        cle=corps.cle,
        saisie=corps.saisie,
        brouillon=corps.brouillon,
    )
    return {"id": i.id}


@routeur.get("/interventions/{intervention_id}", dependencies=[ToutCompte])
def lire(intervention_id: str, db: Base) -> InterventionLue:
    return _lire(db, service.obtenir(db, intervention_id))


@routeur.put("/interventions/{intervention_id}", dependencies=SAISIE)
def corriger(
    intervention_id: str, corps: InterventionCorrigee, db: Base, session: LaSession
) -> dict[str, str]:
    i = service.corriger(
        db,
        session.compte,
        intervention_id,
        version=corps.version,
        cle=corps.cle,
        motif=corps.motif,
        saisie=corps.saisie,
    )
    return {"id": i.id}


@routeur.post("/interventions/{intervention_id}/annulation", dependencies=SAISIE)
def annuler(
    intervention_id: str, corps: InterventionAnnulee, db: Base, session: LaSession
) -> dict[str, str]:
    i = service.annuler(db, session.compte, intervention_id, **corps.model_dump())
    return {"id": i.id}


@routeur.put("/brouillons/{brouillon_id}", dependencies=SAISIE)
def garder_brouillon(
    brouillon_id: str, corps: BrouillonGarde, db: Base, session: LaSession
) -> dict[str, str]:
    b = service.garder_brouillon(
        db,
        session.compte,
        id=brouillon_id,
        etablissement_id=corps.etablissement_id,
        saisie=corps.saisie,
    )
    return {"id": b.id}


@routeur.delete("/brouillons/{brouillon_id}", status_code=204, dependencies=SAISIE)
def supprimer_brouillon(brouillon_id: str, db: Base) -> None:
    service.supprimer_brouillon(db, brouillon_id)
