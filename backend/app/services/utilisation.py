"""Produits utilisés pendant une campagne, et nombre d'applications (PRO-9).

E-Phy fixe un maximum par usage, et il vaut pour une même surface : on compare donc parcelle par
parcelle. Le total des passages de l'exploitation, lui, ne se compare à rien.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Intervention, Produit, Traitement
from app.domain import campagne as campagnes
from app.domain.controles import Application, applications_max, usages_vises
from app.domain.texte import normaliser
from app.services import etablissements, ift, interventions, produits


@dataclass(frozen=True)
class UsageFait:
    cible: str | None
    mode: str | None
    # Sur la parcelle qui en a reçu le plus.
    applications: int
    # Vide : le catalogue ne le précise pas, ou n'a pas d'usage identique.
    maximum: int | None
    # Celles qui ont reçu ce nombre d'applications.
    parcelles: list[str]


@dataclass(frozen=True)
class Utilise:
    amm: str | None
    # Tel que copié au dernier traitement.
    nom: str
    produit: Produit | None
    passages: int
    dernier: date
    usages: list[UsageFait]


@dataclass(frozen=True)
class Utilisation:
    annee: int
    produits: list[Utilise]


def _usages(db: Session, produit: Produit | None, lignes: list) -> list[UsageFait]:
    connus = produits.usages(db, produit) if produit else []
    par_usage: dict[tuple, dict[int, set[str]]] = defaultdict(lambda: defaultdict(set))
    derniers = {}
    noms = {}
    for x in lignes:
        par_usage[x.cible, x.mode][x.parcelle_id].add(x.intervention_id)
        derniers[x.cible, x.mode] = x
        noms[x.parcelle_id] = x.parcelle
    faits = []
    for (cible, mode), par_parcelle in par_usage.items():
        x = derniers[cible, mode]
        vises = usages_vises(Application(x.produit, cible, mode, x.dose, x.unite), connus, x.jour)
        plus = max(len(i) for i in par_parcelle.values())
        faits.append(
            UsageFait(
                cible=cible,
                mode=mode,
                applications=plus,
                maximum=applications_max(vises),
                parcelles=sorted(noms[p] for p, i in par_parcelle.items() if len(i) == plus),
            )
        )
    return sorted(faits, key=lambda u: (u.cible is None, u.cible or "", u.mode or ""))


def lire(db: Session, etablissement_id: int, annee: int | None = None) -> Utilisation:
    """Par défaut, la dernière campagne traitée."""
    etablissements.exploitation(db, etablissement_id)
    v = ift.vendanges(db, etablissement_id)
    if annee is None:
        annee = ift.annees(db, etablissement_id, v)[0]
    ift.verifier_annee(annee)
    t, i = Traitement, Intervention
    lignes = db.execute(
        select(
            t.intervention_id,
            t.produit,
            t.amm,
            t.dose,
            t.unite,
            t.cible,
            t.mode,
            t.parcelle_id,
            t.parcelle,
            i.jour,
        )
        .join(i, i.id == t.intervention_id)
        .where(
            i.etablissement_id == etablissement_id,
            i.statut == interventions.ENREGISTRE,
            t.statut == interventions.ENREGISTRE,
            i.jour.between(*v.etendue(annee)),
        )
        .order_by(i.jour, i.cree_le, t.ordre)
    ).all()
    # Sans AMM, seul un nom écrit à l'identique désigne le même produit.
    par_produit = defaultdict(list)
    for x in lignes:
        if campagnes.campagne_de(x.jour, v.pour(x.parcelle_id)) == annee:
            par_produit[x.amm or f"sans AMM {x.produit}"].append(x)
    utilises = []
    for siennes in par_produit.values():
        dernier = siennes[-1]
        produit = db.get(Produit, dernier.amm) if dernier.amm else None
        utilises.append(
            Utilise(
                amm=dernier.amm,
                nom=dernier.produit,
                produit=produit,
                passages=len({x.intervention_id for x in siennes}),
                dernier=dernier.jour,
                usages=_usages(db, produit, siennes),
            )
        )
    return Utilisation(
        annee=annee,
        produits=sorted(utilises, key=lambda u: (normaliser(u.nom), u.amm or "")),
    )
