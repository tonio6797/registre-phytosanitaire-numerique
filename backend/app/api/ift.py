"""Bilan IFT (IFT-1 à IFT-6) et ses fichiers (EXP-6, EXP-7)."""

from datetime import date

from fastapi import APIRouter, Response
from pydantic import BaseModel

from app.api.dependances import Base, Exploitant, ToutCompte
from app.domain import ift
from app.services import bilans
from app.services import ift as service

routeur = APIRouter(prefix="/api/ift", tags=["ift"], dependencies=[ToutCompte])


class TotauxLus(BaseModel):
    total: str
    segments: dict[ift.Segment, str]


class ParcelleLue(BaseModel):
    id: int
    nom: str
    surface_m2: int | None
    traitements: int
    ift: TotauxLus


class ParcelleNommee(BaseModel):
    id: int
    nom: str


class VendangePropreLue(BaseModel):
    jour: date
    parcelles: list[ParcelleNommee]


class VendangeLue(BaseModel):
    annee: int
    jour: date | None
    # Dates propres à certaines parcelles, qui passent avant celle de l'exploitation.
    propres: list[VendangePropreLue]


class BilanLu(BaseModel):
    annee: int
    annees: list[int]
    debut: date
    fin: date
    debut_suppose: bool
    fin_supposee: bool
    # Fins de vendange qui bornent la campagne, si elles ont pu avoir lieu.
    vendanges: list[VendangeLue]
    campagne_doses: int
    parcellaire_de: int | None
    surface_m2: int
    traitements: int
    hors_ift: list[str]
    par_convention: int
    # Vide : aucune surface connue, la moyenne ne se calcule pas.
    ift: TotauxLus | None
    parcelles: list[ParcelleLue]
    reserves: list[str]
    manques_enquete: list[str]


class CalculLu(BaseModel):
    id: str
    intervention_id: str
    jour: date
    produit: str
    cible: str | None
    segment: ift.Segment | None
    # Vide : hors IFT.
    ift: str | None
    operation: str
    remarques: list[str]


class DetailLu(BaseModel):
    annee: int
    debut: date
    fin: date
    campagne_doses: int
    parcelle: ParcelleLue
    calculs: list[CalculLu]


class CampagneLue(BaseModel):
    annee: int
    campagne_doses: int
    supposee: bool
    ift: TotauxLus | None


class Vendange(BaseModel):
    etablissement_id: int
    jour: date | None


class VendangePropre(Vendange):
    parcelles: list[int] = []
    # Date que l'on modifie, ou que l'on efface en laissant `jour` vide.
    remplace: date | None = None


def _totaux(totaux: ift.Totaux) -> TotauxLus:
    """Quatre décimales : l'écran arrondit, et une petite valeur reste visible."""
    return TotauxLus(
        total=f"{ift.arrondir(sum(totaux.values(), ift.ZERO), '0.0001'):f}",
        segments={s: f"{ift.arrondir(v, '0.0001'):f}" for s, v in totaux.items()},
    )


def _moyenne(b: service.Bilan) -> TotauxLus | None:
    return None if b.totaux is None else _totaux(b.totaux)


def _vendange(db: Base, etablissement_id: int, annee: int) -> VendangeLue:
    v = service.vendanges(db, etablissement_id)
    return VendangeLue(
        annee=annee,
        jour=v.exploitation.get(annee),
        propres=[
            VendangePropreLue(
                jour=jour, parcelles=[ParcelleNommee(id=id, nom=nom) for id, nom in lues]
            )
            for jour, lues in service.vendanges_propres(db, etablissement_id, annee)
        ],
    )


def _parcelle(p: service.BilanParcelle) -> ParcelleLue:
    return ParcelleLue(
        id=p.id,
        nom=p.nom,
        surface_m2=p.surface_m2,
        traitements=len(p.traitements),
        ift=_totaux(p.totaux),
    )


@routeur.get("")
def bilan(db: Base, etablissement_id: int, annee: int | None = None) -> BilanLu:
    b = service.bilan(db, etablissement_id, annee)
    v = service.vendanges(db, etablissement_id)
    return BilanLu(
        annee=b.annee,
        annees=service.annees(db, etablissement_id, v),
        debut=b.debut,
        fin=b.fin,
        debut_suppose=b.debut_suppose,
        fin_supposee=b.fin_supposee,
        vendanges=[
            _vendange(db, etablissement_id, n)
            for n in (b.annee - 1, b.annee)
            if n <= service.interventions.aujourd_hui().year
        ],
        campagne_doses=b.campagne_doses,
        parcellaire_de=b.parcellaire_de,
        surface_m2=b.surface_m2,
        traitements=len(b.traitements),
        hors_ift=sorted({t.produit for t in b.traitements if t.calcul.valeur is None}),
        par_convention=sum(
            t.calcul.valeur is not None and t.calcul.comparaison is None for t in b.traitements
        ),
        ift=_moyenne(b),
        parcelles=[_parcelle(p) for p in b.parcelles],
        reserves=bilans.reserves(b),
        manques_enquete=bilans.manques_enquete(db, etablissement_id, b.annee),
    )


@routeur.get("/campagnes")
def campagnes(db: Base, etablissement_id: int) -> list[CampagneLue]:
    return [
        CampagneLue(
            annee=b.annee,
            campagne_doses=b.campagne_doses,
            supposee=b.debut_suppose or b.fin_supposee,
            ift=_moyenne(b),
        )
        for b in service.comparaison(db, etablissement_id)
    ]


@routeur.get("/parcelles/{parcelle_id}")
def parcelle(db: Base, parcelle_id: int, etablissement_id: int, annee: int) -> DetailLu:
    b, p = service.parcelle(db, etablissement_id, annee, parcelle_id)
    return DetailLu(
        annee=b.annee,
        debut=p.debut,
        fin=p.fin,
        campagne_doses=b.campagne_doses,
        parcelle=_parcelle(p),
        calculs=[
            CalculLu(
                id=t.id,
                intervention_id=t.intervention_id,
                jour=t.jour,
                produit=t.produit,
                cible=t.application.cible,
                segment=t.calcul.segment,
                ift=None
                if t.calcul.valeur is None
                else f"{ift.arrondir(t.calcul.valeur, '0.0001'):f}",
                operation=ift.operation(t.application, t.calcul),
                remarques=t.remarques,
            )
            for t in p.traitements
        ],
    )


@routeur.put("/vendanges/{annee}", status_code=204, dependencies=[Exploitant])
def noter_vendange(db: Base, annee: int, corps: Vendange) -> None:
    service.noter_vendange(db, corps.etablissement_id, annee, corps.jour)


@routeur.get("/vendanges/{annee}")
def vendange(db: Base, annee: int, etablissement_id: int) -> VendangeLue:
    service.etablissements.exploitation(db, etablissement_id)
    return _vendange(db, etablissement_id, annee)


@routeur.put("/vendanges/{annee}/parcelles", status_code=204, dependencies=[Exploitant])
def noter_vendange_propre(db: Base, annee: int, corps: VendangePropre) -> None:
    service.noter_vendange_propre(
        db, corps.etablissement_id, annee, corps.jour, corps.parcelles, corps.remplace
    )


def _fichier(nom: str, contenu: bytes, type_mime: str) -> Response:
    entetes = {"Content-Disposition": f'attachment; filename="{nom}"'}
    return Response(contenu, media_type=type_mime, headers=entetes)


@routeur.get("/bilan.pdf")
def bilan_pdf(db: Base, etablissement_id: int, annee: int) -> Response:
    return _fichier(*bilans.en_pdf(db, etablissement_id, annee), "application/pdf")


@routeur.get("/bilan.csv")
def bilan_csv(db: Base, etablissement_id: int, annee: int) -> Response:
    return _fichier(*bilans.en_csv(db, etablissement_id, annee), "text/csv; charset=utf-8")


@routeur.get("/enquete.json")
def enquete(db: Base, etablissement_id: int, annee: int) -> Response:
    return _fichier(*bilans.enquete(db, etablissement_id, annee), "application/json")
