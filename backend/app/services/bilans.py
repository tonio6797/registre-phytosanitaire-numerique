"""Fichiers d'une campagne : bilan IFT (EXP-7) et données pour une enquête statistique (EXP-6)."""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.adapters.dgal import notice_2026_09 as notice
from app.adapters.ift import bilan as fichier
from app.db.models import Intervention, Traitement
from app.domain import campagne as campagnes
from app.domain import ift as moteur
from app.services import etablissements, exports, ift, interventions


def reserves(b: ift.Bilan) -> list[str]:
    """Ce qui peut encore faire changer le résultat."""
    phrases = []
    if b.campagne_doses != b.annee:
        phrases.append(
            f"Provisoire : les doses de la campagne {b.annee} ne sont pas "
            f"disponibles, celles de {b.campagne_doses} sont employées."
        )
    supposees = [
        str(annee)
        for annee, supposee in ((b.annee - 1, b.debut_suppose), (b.annee, b.fin_supposee))
        if supposee
    ]
    if supposees:
        phrases.append(
            f"Fin de vendange {' et '.join(supposees)} non indiquée : "
            "la campagne change au 1er novembre, par hypothèse."
        )
    for annee, dates in b.propres.items():
        phrases += [
            f"Fin de vendange {annee} le {jour:%d/%m/%Y} pour {n} parcelle{'s' if n > 1 else ''}."
            for jour, n in dates.items()
        ]
    if b.parcellaire_de is not None:
        phrases.append(f"Surfaces du parcellaire {b.parcellaire_de}, le plus ancien connu.")
    if sans := sum(p.surface_m2 is None for p in b.parcelles):
        s = "s" if sans > 1 else ""
        phrases.append(f"{sans} parcelle{s} sans surface, hors de la moyenne de l'exploitation.")
    if exclus := sorted({t.produit for t in b.traitements if t.calcul.valeur is None}):
        phrases.append(f"Produits qui n'entrent pas dans l'IFT : {', '.join(exclus)}.")
    return phrases


def _composer(db: Session, etablissement_id: int, annee: int) -> tuple[str, fichier.Bilan]:
    e = etablissements.exploitation(db, etablissement_id)
    b = ift.bilan(db, etablissement_id, annee)
    parcelles = [
        fichier.ParcelleBilan(
            nom=p.nom,
            surface_m2=p.surface_m2,
            totaux=p.totaux,
            campagne=(p.debut, p.fin) if p.bornes_propres else None,
            lignes=[
                fichier.Ligne(
                    id=t.id,
                    jour=t.jour,
                    produit=t.produit,
                    amm=t.application.amm,
                    cible=t.application.cible,
                    segment=t.calcul.segment,
                    valeur=t.calcul.valeur,
                    operation=moteur.operation(t.application, t.calcul),
                    remarques=t.remarques,
                )
                for t in p.traitements
            ],
        )
        for p in b.parcelles
    ]
    return f"ift_{e.siret}_{annee}", fichier.Bilan(
        siret=e.siret,
        nom=e.nom,
        mentions=exports.mentions(e),
        annee=annee,
        debut=b.debut,
        fin=b.fin,
        edite_le=datetime.now(interventions.PARIS),
        campagne_doses=b.campagne_doses,
        surface_m2=b.surface_m2,
        totaux=b.totaux,
        reserves=reserves(b),
        parcelles=parcelles,
    )


def en_pdf(db: Session, etablissement_id: int, annee: int) -> tuple[str, bytes]:
    nom, b = _composer(db, etablissement_id, annee)
    return f"{nom}.pdf", fichier.en_pdf(b)


def en_csv(db: Session, etablissement_id: int, annee: int) -> tuple[str, bytes]:
    nom, b = _composer(db, etablissement_id, annee)
    return f"{nom}.csv", fichier.en_csv(b)


# --- Enquête statistique (EXP-6)


def _traitements(db: Session, etablissement_id: int, annee: int):
    """Ceux de la campagne, selon la fin de vendange de chaque parcelle."""
    v = ift.vendanges(db, etablissement_id)
    lignes = db.execute(
        select(Intervention, Traitement)
        .join(Traitement, Traitement.intervention_id == Intervention.id)
        .where(
            Intervention.etablissement_id == etablissement_id,
            Intervention.statut == interventions.ENREGISTRE,
            Traitement.statut == interventions.ENREGISTRE,
            Intervention.jour.between(*v.etendue(annee)),
        )
        .order_by(Intervention.jour, Intervention.heure_debut, Intervention.cree_le)
        .order_by(Traitement.ordre)
    )
    return [
        (i, t) for i, t in lignes if campagnes.campagne_de(i.jour, v.pour(t.parcelle_id)) == annee
    ]


def manques_enquete(db: Session, etablissement_id: int, annee: int) -> list[str]:
    """Données que la notice demande pour une enquête et que le registre n'a pas."""
    lignes = _traitements(db, etablissement_id, annee)
    comptes = (
        ("sans cible", sum(not t.cible for _, t in lignes)),
        ("sans numéro d'AMM", sum(not t.amm for _, t in lignes)),
        ("sans numéro PACAGE", sum(not i.pacage for i, _ in lignes)),
        ("sans surface de parcelle", sum(not t.surface_parcelle_m2 for _, t in lignes)),
        (
            "sans destination de la récolte",
            sum(t.precision not in notice.DESTINATIONS for _, t in lignes),
        ),
    )
    return [f"{n} traitement{'s' if n > 1 else ''} {quoi}" for quoi, n in comptes if n]


def enquete(db: Session, etablissement_id: int, annee: int) -> tuple[str, bytes]:
    e = etablissements.exploitation(db, etablissement_id)
    ift.verifier_annee(annee)
    lignes = [
        notice.ligne_enquete(i, t, annee) for i, t in _traitements(db, etablissement_id, annee)
    ]
    return f"enquete_{e.siret}_{annee}.json", notice.en_json(lignes)
