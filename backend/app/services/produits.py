"""Recherche dans le catalogue local (PRO-2, PRO-3)."""

import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.adapters.ephy import catalogue
from app.db.models import ConditionEmploi, DoseReference, Produit, ProduitFavori, Usage
from app.domain.produits import Situation, encore_utilisable, situation
from app.domain.protection import Rentree, delai_rentree
from app.domain.texte import normaliser, ressemblance
from app.erreurs import Introuvable

LIMITE = 50
LONGUEUR_MIN = 2
RESSEMBLANCE_MIN = 0.6
MOT_MIN = 3


@dataclass(frozen=True)
class Resultats:
    produits: list[Produit]
    total: int
    # Vrai si aucun nom ne contient la saisie : ce sont des noms ressemblants.
    approches: bool


def situation_de(produit: Produit) -> Situation:
    return situation(produit.autorise, produit.usage_vigne)


def utilisable(produit: Produit, jour: date) -> bool:
    return encore_utilisable(situation_de(produit), produit.fin_utilisation, jour)


def compter_autorises(db: Session) -> int:
    """Professionnels et autorisés sur vigne : ce que l'écran annonce avant toute recherche."""
    choix = select(Produit).where(
        Produit.autorise, Produit.usage_vigne == "autorise", Produit.amateur.is_(False)
    )
    return db.scalar(select(func.count()).select_from(choix.subquery())) or 0


def _noms_approches(db: Session, mots: list[str]) -> dict[str, float]:
    """Pour chaque AMM, la ressemblance moyenne de ses mots avec ceux de la saisie."""
    colonnes = select(Produit.amm, Produit.recherche)
    noms = {amm: set(recherche.split()) for amm, recherche in db.execute(colonnes)}
    notes = [
        {
            mot: note
            for mot in set().union(*noms.values())
            if len(mot) >= MOT_MIN and (note := ressemblance(saisi, mot)) >= RESSEMBLANCE_MIN
        }
        for saisi in mots
    ]
    trouves = {}
    for amm, contenus in noms.items():
        meilleures = [max((n[m] for m in contenus if m in n), default=0) for n in notes]
        if all(meilleures):
            trouves[amm] = sum(meilleures) / len(meilleures)
    return trouves


def rechercher(db: Session, saisie: str, jour: date) -> Resultats:
    """Dans tout le catalogue. Ce qui sert à un vigneron passe devant (PRO-3)."""
    texte = normaliser(saisie[:100])
    if len(texte) < LONGUEUR_MIN:
        return Resultats([], 0, False)
    mots = texte.split()
    # La saisie normalisée n'a que des lettres et des chiffres : aucun joker à protéger.
    condition = and_(*(Produit.recherche.contains(mot) for mot in mots))
    compact = texte.replace(" ", "")
    if re.fullmatch(r"[0-9]+", compact):
        condition = or_(condition, Produit.amm.startswith(compact))
    produits = list(db.scalars(select(Produit).where(condition)))
    notes: dict[str, float] = {}
    # Un AMM faux désigne un autre produit : pas de rapprochement sur un numéro.
    if not produits and not compact.isdecimal():
        notes = _noms_approches(db, mots)
        produits = list(db.scalars(select(Produit).where(Produit.amm.in_(notes))))

    def ordre(p: Produit):
        nom = normaliser(p.nom)
        debut = p.amm.startswith(compact) or nom.startswith(texte)
        hors_vigne = p.usage_vigne is None or p.amateur
        return (-notes.get(p.amm, 0), hors_vigne, not utilisable(p, jour), not debut, nom, p.amm)

    produits.sort(key=ordre)
    return Resultats(produits[:LIMITE], len(produits), bool(notes))


def lire(db: Session, amm: str) -> Produit:
    produit = db.get(Produit, amm)
    if produit is None:
        raise Introuvable("Ce produit n'est pas dans le catalogue.")
    return produit


def favoris(db: Session, compte_id: int) -> list[tuple[ProduitFavori, Produit | None]]:
    """Par nom. Sans produit s'il n'est plus dans le catalogue."""
    choix = (
        select(ProduitFavori, Produit)
        .outerjoin(Produit, Produit.amm == ProduitFavori.amm)
        .where(ProduitFavori.compte_id == compte_id)
    )
    lignes = [(favori, produit) for favori, produit in db.execute(choix)]
    return sorted(lignes, key=lambda x: (normaliser((x[1] or x[0]).nom), x[0].amm))


def ajouter_favori(db: Session, compte_id: int, amm: str) -> None:
    db.merge(ProduitFavori(compte_id=compte_id, amm=amm, nom=lire(db, amm).nom))


def retirer_favori(db: Session, compte_id: int, amm: str) -> None:
    favori = db.get(ProduitFavori, (compte_id, amm))
    if favori is not None:
        db.delete(favori)


def usages(db: Session, produit: Produit) -> list[Usage]:
    """Un permis de commerce parallèle reprend les usages du produit français de référence."""
    return list(
        db.scalars(
            select(Usage)
            .where(Usage.amm == (produit.amm_reference or produit.amm))
            .order_by(Usage.etat, Usage.libelle, Usage.id)
        )
    )


def conditions(db: Session, produit: Produit) -> list[ConditionEmploi]:
    return list(
        db.scalars(
            select(ConditionEmploi)
            .where(ConditionEmploi.amm == (produit.amm_reference or produit.amm))
            .order_by(ConditionEmploi.id)
        )
    )


def rentree(produit: Produit, lues: list[ConditionEmploi]) -> Rentree | None:
    """Rien sans ses mentions ou ses conditions : annoncer 6 heures à tort serait dangereux."""
    # Les conditions ne sont chargées que pour la vigne et les adjuvants.
    if produit.mentions is None or produit.usage_vigne is None:
        return None
    textes = [c.texte for c in lues if c.categorie == catalogue.RENTREE]
    return delai_rentree(textes, produit.mentions.split())


def doses_reference(db: Session, produit: Produit) -> list[DoseReference]:
    """Celles de la dernière campagne qui connaît le produit.

    Un permis de commerce parallèle a les siennes : l'IFT officiel se calcule avec son numéro.
    """
    amm = produit.amm
    campagne = db.scalar(select(func.max(DoseReference.campagne)).where(DoseReference.amm == amm))
    return list(
        db.scalars(
            select(DoseReference)
            .where(DoseReference.amm == amm, DoseReference.campagne == campagne)
            .order_by(DoseReference.cible.is_not(None), DoseReference.cible)
        )
    )
