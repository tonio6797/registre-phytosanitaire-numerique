"""Campagnes à proposer dans l'en-tête (ADM-13)."""

from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import ImportParcellaire, Parcelle, ParcelleCampagne
from app.domain import campagne as regles
from app.services import etablissements, ift, interventions


@dataclass(frozen=True)
class Campagne:
    annee: int
    debut: date
    fin: date


@dataclass(frozen=True)
class Choix:
    # Affichée tant que la personne n'en choisit pas une autre.
    defaut: int
    # La plus récente d'abord.
    campagnes: list[Campagne]


def lire(db: Session, etablissement_id: int) -> Choix:
    """Celles qui ont un traitement ou un parcellaire, et celle en cours.

    Par défaut, la dernière traitée ou importée : en hiver, celle en cours est souvent vide.
    """
    etablissements.exploitation(db, etablissement_id)
    v = ift.vendanges(db, etablissement_id)
    en_cours = regles.campagne_de(interventions.aujourd_hui(), v.exploitation)
    # Le bilan IFT suit les vendanges, le numéro d'un traitement est figé : ils peuvent différer.
    traitees = {
        *ift.traitees(db, etablissement_id, v),
        *interventions.campagnes(db, etablissement_id),
    }
    importees = _annees(
        db,
        select(ImportParcellaire.campagne).where(
            ImportParcellaire.etablissement_id == etablissement_id
        ),
    )
    decrites = _annees(
        db,
        select(ParcelleCampagne.campagne)
        .join(Parcelle)
        .where(Parcelle.etablissement_id == etablissement_id, Parcelle.supprimee_le.is_(None)),
    )
    return Choix(
        defaut=max(traitees | importees or decrites or {en_cours}),
        campagnes=[
            Campagne(annee, *regles.bornes(annee, v.exploitation))
            for annee in sorted(traitees | importees | decrites | {en_cours}, reverse=True)
        ],
    )


def _annees(db: Session, choix) -> set[int]:
    return {int(c) for c in db.scalars(choix.distinct())}
