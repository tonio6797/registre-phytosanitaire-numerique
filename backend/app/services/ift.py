"""Bilan IFT d'une exploitation par campagne (IFT-1 à IFT-6).

Rien n'est enregistré : le bilan se recalcule d'après le registre, les doses officielles et les
dates de vendange. Une correction ou de nouvelles doses se voient donc aussitôt.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.adapters.ift.cibles import CORRESPONDANCE
from app.db.models import (
    DoseReference,
    FinVendange,
    FinVendangeParcelle,
    Intervention,
    Parcelle,
    ParcelleCampagne,
    Produit,
    Traitement,
)
from app.domain import campagne as campagnes
from app.domain import ift
from app.erreurs import ErreurMetier, Introuvable
from app.services import etablissements, interventions, parcelles


@dataclass(frozen=True)
class Traite:
    """Un traitement du registre et son calcul."""

    id: str
    intervention_id: str
    jour: date
    parcelle_id: int
    produit: str
    application: ift.Application
    calcul: ift.Calcul
    remarques: list[str]


@dataclass
class BilanParcelle:
    id: int
    nom: str
    # Vide : la parcelle ne peut pas entrer dans la moyenne de l'exploitation.
    surface_m2: int | None
    debut: date
    fin: date
    # Une fin de vendange propre à la parcelle borne sa campagne.
    bornes_propres: bool = False
    traitements: list[Traite] = field(default_factory=list)

    @property
    def totaux(self) -> ift.Totaux:
        return ift.additionner(t.calcul for t in self.traitements)


@dataclass(frozen=True)
class Campagne:
    """Bornes de l'exploitation. Une parcelle peut avoir les siennes."""

    annee: int
    debut: date
    fin: date
    # Bornes posées au 1er novembre, faute de date de vendange.
    debut_suppose: bool
    fin_supposee: bool


@dataclass(frozen=True)
class Bilan(Campagne):
    # Campagne des doses de référence employées. Différente de `annee` : résultat provisoire.
    campagne_doses: int
    # Premier parcellaire connu, s'il est postérieur à la campagne.
    parcellaire_de: int | None
    # Vide : aucune surface connue, donc pas de moyenne. Ce n'est pas un IFT nul.
    totaux: ift.Totaux | None
    parcelles: list[BilanParcelle]
    # Fins de vendange propres à des parcelles, sur les deux années qui bornent la campagne.
    propres: dict[int, dict[date, int]]

    @property
    def traitements(self) -> list[Traite]:
        return [t for p in self.parcelles for t in p.traitements]

    @property
    def surface_m2(self) -> int:
        return sum(p.surface_m2 or 0 for p in self.parcelles)


# --- Campagnes


def vendanges(db: Session, etablissement_id: int) -> campagnes.Vendanges:
    propres: dict[int, dict[int, date]] = defaultdict(dict)
    for parcelle_id, annee, jour in db.execute(
        select(FinVendangeParcelle.parcelle_id, FinVendangeParcelle.annee, FinVendangeParcelle.jour)
        .join(Parcelle, Parcelle.id == FinVendangeParcelle.parcelle_id)
        .where(Parcelle.etablissement_id == etablissement_id)
    ):
        propres[parcelle_id][annee] = jour
    return campagnes.Vendanges(interventions.fins_de_vendange(db, etablissement_id), dict(propres))


def _verifier_vendange(annee: int, jour: date | None) -> None:
    aujourd_hui = interventions.aujourd_hui()
    if not 2015 <= annee <= aujourd_hui.year:
        raise ErreurMetier("Cette vendange n'a pas encore eu lieu.", "jour")
    if jour is None:
        return
    if jour.year != annee or jour.month < 7:
        raise ErreurMetier(
            f"Indiquez le dernier jour de la vendange {annee}, entre juillet et décembre.", "jour"
        )
    if jour > aujourd_hui:
        raise ErreurMetier("Cette date est dans le futur.", "jour")


def noter_vendange(db: Session, etablissement_id: int, annee: int, jour: date | None) -> None:
    """Sans jour, la date est effacée : la campagne finit à nouveau le 31 octobre."""
    etablissements.exploitation(db, etablissement_id)
    _verifier_vendange(annee, jour)
    if jour is not None:
        db.merge(FinVendange(etablissement_id=etablissement_id, annee=annee, jour=jour))
    elif deja := db.get(FinVendange, (etablissement_id, annee)):
        db.delete(deja)


def noter_vendange_propre(
    db: Session,
    etablissement_id: int,
    annee: int,
    jour: date | None,
    choisies: list[int],
    remplace: date | None,
) -> None:
    """Donne sa date à chaque parcelle choisie, par exemple pour des vendanges tardives.

    `remplace` est la date que l'on modifie : les parcelles qui la portaient et ne sont plus
    choisies reprennent celle de l'exploitation. Sans jour ni parcelle, toutes la reprennent.
    """
    etablissements.exploitation(db, etablissement_id)
    _verifier_vendange(annee, jour)
    if jour is None and (choisies or remplace is None):
        raise ErreurMetier("Indiquez le dernier jour de la vendange.", "jour")
    connues = {p.id for p in parcelles.toutes(db, etablissement_id)}
    if not connues.issuperset(choisies):
        raise ErreurMetier("Une des parcelles choisies n'existe pas.")
    if jour is not None and not choisies:
        raise ErreurMetier("Choisissez au moins une parcelle.")
    if remplace is not None:
        db.execute(
            delete(FinVendangeParcelle).where(
                FinVendangeParcelle.annee == annee,
                FinVendangeParcelle.jour == remplace,
                FinVendangeParcelle.parcelle_id.in_(connues),
            )
        )
    if jour is not None:
        for parcelle_id in set(choisies):
            db.merge(FinVendangeParcelle(parcelle_id=parcelle_id, annee=annee, jour=jour))


def vendanges_propres(
    db: Session, etablissement_id: int, annee: int
) -> list[tuple[date, list[tuple[int, str]]]]:
    """Dates propres à des parcelles pour une vendange, avec leurs parcelles."""
    v = vendanges(db, etablissement_id)
    par_jour = defaultdict(list)
    for p in parcelles.toutes(db, etablissement_id):
        if (jour := v.parcelles.get(p.id, {}).get(annee)) and p.versions:
            version = parcelles.version_en_vigueur(p, str(annee)) or p.versions[0]
            par_jour[jour].append((p.id, parcelles.libelle(p, version)))
    return sorted(par_jour.items())


def traitees(db: Session, etablissement_id: int, v: campagnes.Vendanges) -> set[int]:
    """Campagnes qui ont un traitement, selon la vendange de chaque parcelle."""
    passages = db.execute(
        select(Intervention.jour, Traitement.parcelle_id)
        .join(Traitement, Traitement.intervention_id == Intervention.id)
        .where(
            Intervention.etablissement_id == etablissement_id,
            Intervention.statut == interventions.ENREGISTRE,
            Traitement.statut == interventions.ENREGISTRE,
        )
        .distinct()
    )
    return {campagnes.campagne_de(jour, v.pour(p)) for jour, p in passages}


def annees(db: Session, etablissement_id: int, v: campagnes.Vendanges) -> list[int]:
    """Campagnes qui ont un traitement, la plus récente d'abord. À défaut, celle en cours."""
    en_cours = campagnes.campagne_de(interventions.aujourd_hui(), v.exploitation)
    return sorted(traitees(db, etablissement_id, v) or {en_cours}, reverse=True)


# --- Référentiels


def _campagne_doses(db: Session, annee: int) -> int:
    """Celle de la campagne, sinon la dernière avant elle, sinon la première connue (IFT-5)."""
    connues = {int(c) for c in db.scalars(select(DoseReference.campagne).distinct())}
    if not connues:
        raise ErreurMetier(
            "Les doses de référence ne sont pas encore téléchargées. L'IFT sera calculé ensuite.",
            statut=409,
        )
    return max((c for c in connues if c <= annee), default=min(connues))


class _Contextes:
    """Ce qu'il faut savoir des produits d'une campagne, lu en trois requêtes."""

    def __init__(self, db: Session, campagne: int, amms: set[str]) -> None:
        de_la_campagne = DoseReference.campagne == str(campagne)
        self._doses: dict[str, list[DoseReference]] = defaultdict(list)
        for dose in db.scalars(
            select(DoseReference)
            .where(de_la_campagne, DoseReference.amm.in_(amms))
            .order_by(DoseReference.id)
        ):
            self._doses[dose.amm].append(dose)
        self._produits = {
            amm: (type, tuple(filter(None, (fonctions or "").split(" | "))))
            for amm, type, fonctions in db.execute(
                select(Produit.amm, Produit.type, Produit.fonctions).where(Produit.amm.in_(amms))
            )
        }
        segments: dict[str, set[str]] = defaultdict(set)
        for cible, segment in db.execute(
            select(DoseReference.cible, DoseReference.segment)
            .where(
                de_la_campagne,
                DoseReference.cible.is_not(None),
                DoseReference.type_dose == ift.CULTURE,
            )
            .distinct()
        ):
            segments[cible].add(segment)
        self._segments = {c: next(iter(s)) for c, s in segments.items() if len(s) == 1}

    def pour(self, amm: str | None, cible: str | None) -> ift.Contexte:
        type, fonctions = self._produits.get(amm or "", (None, ()))
        nom_ift = CORRESPONDANCE.get(cible or "")
        return ift.Contexte(
            references=self._doses.get(amm or "", ()),
            cible_ift=nom_ift,
            segment_cible=self._segments.get(nom_ift or cible or ""),
            type_produit=type,
            fonctions=fonctions,
        )


# --- Bilan


def _traites(
    db: Session, etablissement_id: int, annee: int, v: campagnes.Vendanges, campagne_doses: int
) -> list[Traite]:
    """Colonnes seules : une campagne peut compter des milliers de traitements."""
    t, i = Traitement, Intervention
    lignes = db.execute(
        select(
            t.id,
            t.intervention_id,
            i.jour,
            t.parcelle_id,
            t.produit,
            t.amm,
            t.dose,
            t.unite,
            i.volume,
            t.cible,
            t.mode,
            t.surface_traitee_m2,
            t.surface_parcelle_m2,
        )
        .join(i, i.id == t.intervention_id)
        .where(
            i.etablissement_id == etablissement_id,
            i.statut == interventions.ENREGISTRE,
            t.statut == interventions.ENREGISTRE,
            i.jour.between(*v.etendue(annee)),
        )
        .order_by(i.jour, i.heure_debut, i.cree_le, t.ordre)
    ).all()
    lignes = [x for x in lignes if campagnes.campagne_de(x.jour, v.pour(x.parcelle_id)) == annee]
    contextes = _Contextes(db, campagne_doses, {x.amm for x in lignes if x.amm})
    traites = []
    for x in lignes:
        application = ift.Application(
            amm=x.amm,
            dose=x.dose,
            unite=x.unite,
            volume=x.volume,
            cible=x.cible,
            mode=x.mode,
            surface_traitee_m2=x.surface_traitee_m2,
            surface_parcelle_m2=x.surface_parcelle_m2,
        )
        contexte = contextes.pour(x.amm, x.cible)
        calcul = ift.calculer(application, contexte)
        traites.append(
            Traite(
                id=x.id,
                intervention_id=x.intervention_id,
                jour=x.jour,
                parcelle_id=x.parcelle_id,
                produit=x.produit,
                application=application,
                calcul=calcul,
                remarques=ift.remarques(application, calcul, contexte),
            )
        )
    return traites


def _retenir(
    toutes: Iterable[Parcelle], annee: int, traitees: set[int]
) -> tuple[int | None, list[tuple[Parcelle, ParcelleCampagne]]]:
    """Parcelles exploitées pendant la campagne, et celles qui y ont été traitées."""
    toutes = [p for p in toutes if p.versions]
    connues = {int(v.campagne) for p in toutes for v in p.versions}
    # Registre commencé après cette campagne : le plus ancien parcellaire connu sert.
    repli = None if not connues or min(connues) <= annee else min(connues)
    retenues = []
    for p in toutes:
        v = parcelles.version_en_vigueur(p, str(repli or annee))
        if v is not None and not v.retiree:
            retenues.append((p, v))
        elif p.id in traitees:
            retenues.append((p, v or p.versions[0]))
    return repli, retenues


def verifier_annee(annee: int) -> None:
    if not 2015 <= annee <= interventions.aujourd_hui().year + 1:
        raise ErreurMetier("Cette campagne n'existe pas.", "annee")


def _lire(
    p: Parcelle,
    version: ParcelleCampagne,
    annee: int,
    v: campagnes.Vendanges,
    traitements: list[Traite],
) -> BilanParcelle:
    propres = v.parcelles.get(p.id, {})
    debut, fin = campagnes.bornes(annee, v.pour(p.id))
    return BilanParcelle(
        id=p.id,
        nom=parcelles.libelle(p, version),
        surface_m2=version.surface_m2,
        debut=debut,
        fin=fin,
        bornes_propres=annee in propres or annee - 1 in propres,
        traitements=traitements,
    )


def _supposee(annee: int, v: campagnes.Vendanges, ids: Iterable[int]) -> bool:
    """Vrai si l'hypothèse sert encore à une parcelle au moins."""
    return annee not in v.exploitation and any(annee not in v.pour(p) for p in ids)


def _calculer(
    db: Session,
    etablissement_id: int,
    annee: int,
    v: campagnes.Vendanges,
    toutes: list[Parcelle],
) -> Bilan:
    verifier_annee(annee)
    campagne_doses = _campagne_doses(db, annee)
    par_parcelle = defaultdict(list)
    for t in _traites(db, etablissement_id, annee, v, campagne_doses):
        par_parcelle[t.parcelle_id].append(t)
    repli, retenues = _retenir(toutes, annee, set(par_parcelle))
    lues = [_lire(p, version, annee, v, par_parcelle[p.id]) for p, version in retenues]
    # Sans parcelle, seule la date de l'exploitation compte (0 n'est le numéro d'aucune).
    ids = [p.id for p in lues] or [0]
    debut, fin = campagnes.bornes(annee, v.exploitation)
    propres = {
        n: dict(
            sorted(Counter(v.parcelles[p][n] for p in ids if n in v.parcelles.get(p, {})).items())
        )
        for n in (annee - 1, annee)
    }
    mesurees = [(p.surface_m2, p.totaux) for p in lues if p.surface_m2]
    return Bilan(
        annee=annee,
        debut=debut,
        fin=fin,
        debut_suppose=_supposee(annee - 1, v, ids),
        fin_supposee=_supposee(annee, v, ids),
        campagne_doses=campagne_doses,
        parcellaire_de=repli,
        totaux=ift.ponderer(mesurees) if mesurees else None,
        parcelles=lues,
        propres=propres,
    )


def bilan(db: Session, etablissement_id: int, annee: int | None = None) -> Bilan:
    """Par défaut, la dernière campagne qui a un traitement."""
    etablissements.exploitation(db, etablissement_id)
    v = vendanges(db, etablissement_id)
    if annee is None:
        annee = annees(db, etablissement_id, v)[0]
    return _calculer(db, etablissement_id, annee, v, parcelles.toutes(db, etablissement_id))


def parcelle(
    db: Session, etablissement_id: int, annee: int, parcelle_id: int
) -> tuple[Bilan, BilanParcelle]:
    """Le détail d'une parcelle : une ligne par traitement (IFT-4)."""
    lu = bilan(db, etablissement_id, annee)
    trouvee = next((p for p in lu.parcelles if p.id == parcelle_id), None)
    if trouvee is None:
        raise Introuvable("Cette parcelle n'était pas exploitée pendant cette campagne.")
    return lu, trouvee


def comparaison(db: Session, etablissement_id: int) -> list[Bilan]:
    """Toutes les campagnes traitées, la plus récente d'abord (IFT-6)."""
    etablissements.exploitation(db, etablissement_id)
    v = vendanges(db, etablissement_id)
    toutes = parcelles.toutes(db, etablissement_id)
    return [
        _calculer(db, etablissement_id, annee, v, toutes)
        for annee in annees(db, etablissement_id, v)
    ]
