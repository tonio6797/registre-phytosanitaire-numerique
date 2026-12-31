"""Exploitations et prestataires (ADM-2, ADM-8)."""

import re
from collections.abc import Callable

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.db.models import (
    Brouillon,
    Etablissement,
    FinVendange,
    FinVendangeParcelle,
    Groupe,
    GroupeParcelle,
    ImportParcellaire,
    Intervention,
    Parcelle,
    Plantation,
    Revision,
    maintenant,
)
from app.domain.identifiants import (
    IdentifiantInvalide,
    normaliser_code_postal,
    normaliser_naf,
    normaliser_pacage,
    normaliser_siret,
    normaliser_tva,
)
from app.domain.roles import TypeEtablissement
from app.erreurs import ErreurMetier, Introuvable


def _texte(longueur: int) -> Callable[[str], str]:
    def controle(valeur: str) -> str:
        if len(valeur) > longueur:
            raise IdentifiantInvalide(f"Ce texte dépasse {longueur} caractères.")
        return valeur

    return controle


def _courriel(valeur: str) -> str:
    if len(valeur) > 254 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", valeur):
        raise IdentifiantInvalide("Ce courriel est incomplet. Exemple : contact@domaine.fr.")
    return valeur


def _telephone(valeur: str) -> str:
    if not re.fullmatch(r"\+?[0-9 .()-]{6,29}", valeur):
        raise IdentifiantInvalide("Le téléphone ne contient que des chiffres, et + au début.")
    return valeur


def _controles(siret: str) -> dict[str, Callable[[str], str]]:
    return {
        "forme_juridique": _texte(120),
        "capital": _texte(60),
        "adresse": _texte(200),
        "code_postal": normaliser_code_postal,
        "commune": _texte(120),
        "siege": _texte(300),
        "numero_tva": lambda valeur: normaliser_tva(valeur, siret),
        "code_naf": normaliser_naf,
        "ville_rcs": _texte(120),
        "telephone": _telephone,
        "courriel": _courriel,
    }


def _facultatif(valeur: str | None, champ: str, controle: Callable[[str], str]) -> str | None:
    propre = " ".join((valeur or "").split())
    if not propre:
        return None
    try:
        return controle(propre)
    except IdentifiantInvalide as erreur:
        raise ErreurMetier(str(erreur), champ) from None


def lister(db: Session) -> list[Etablissement]:
    return list(
        db.scalars(
            select(Etablissement)
            .where(Etablissement.supprime_le.is_(None))
            .order_by(Etablissement.actif.desc(), Etablissement.type, Etablissement.nom)
        )
    )


def obtenir(db: Session, etablissement_id: int) -> Etablissement:
    etablissement = db.get(Etablissement, etablissement_id)
    if etablissement is None or etablissement.supprime_le is not None:
        raise Introuvable("Cet établissement n'existe pas.")
    return etablissement


def exploitation(db: Session, etablissement_id: int) -> Etablissement:
    """Même inactive : son registre se garde et se présente encore."""
    trouve = obtenir(db, etablissement_id)
    if trouve.type != TypeEtablissement.EXPLOITATION:
        raise ErreurMetier("Choisissez une exploitation : le registre est le sien.")
    return trouve


def _a_un_registre(db: Session, etablissement_id: int) -> bool:
    parcelle = select(Parcelle.id).where(
        Parcelle.etablissement_id == etablissement_id, Parcelle.supprimee_le.is_(None)
    )
    return db.scalar(parcelle.limit(1)) is not None or any(
        db.scalar(select(m.id).where(m.etablissement_id == etablissement_id).limit(1)) is not None
        for m in (Intervention, Brouillon)
    )


def enregistrer(
    db: Session,
    *,
    siret: str,
    nom: str,
    type: str,
    pacage: str | None,
    actif: bool = True,
    etablissement_id: int | None = None,
    **coordonnees: str | None,
) -> Etablissement:
    """Crée ou modifie. Un établissement qui ne sert plus est archivé."""
    cible = Etablissement() if etablissement_id is None else obtenir(db, etablissement_id)
    try:
        siret = normaliser_siret(siret)
    except IdentifiantInvalide as erreur:
        raise ErreurMetier(str(erreur), "siret") from None
    nom = " ".join(nom.split())
    if not 1 <= len(nom) <= 160:
        raise ErreurMetier("Indiquez un nom de 160 caractères au plus.", "nom")
    try:
        type = TypeEtablissement(type).value
    except ValueError:
        raise ErreurMetier("Choisissez exploitation ou prestataire.", "type") from None
    pacage = _facultatif(pacage, "pacage", normaliser_pacage)
    # Tout est contrôlé avant la moindre affectation.
    valeurs = {
        champ: _facultatif(coordonnees.pop(champ, None), champ, controle)
        for champ, controle in _controles(siret).items()
    }
    if coordonnees:
        raise TypeError(f"Champs inconnus : {', '.join(coordonnees)}")

    doublon = db.scalar(select(Etablissement).where(Etablissement.siret == siret))
    if doublon is not None and doublon is not cible:
        raise ErreurMetier(f"Ce SIRET est déjà celui de « {doublon.nom} ».", "siret", 409)

    if (
        cible.type == TypeEtablissement.EXPLOITATION
        and type != cible.type
        and _a_un_registre(db, cible.id)
    ):
        raise ErreurMetier(
            "Cette exploitation a des parcelles ou des traitements : elle ne peut pas devenir "
            "prestataire, son registre ne pourrait plus être exporté.",
            "type",
            409,
        )

    cible.siret, cible.nom, cible.type = siret, nom, type
    cible.pacage, cible.actif = pacage, actif
    for champ, valeur in valeurs.items():
        setattr(cible, champ, valeur)
    db.add(cible)
    db.flush()
    return cible


def supprimer(db: Session, etablissement_id: int) -> None:
    """Pour un établissement créé par erreur (ADM-8).

    Un traitement, même annulé, ou une version corrigée qui le cite l'interdit. Un brouillon aussi :
    c'est peut-être un traitement réel qui reste à enregistrer.
    """
    cible = obtenir(db, etablissement_id)

    def cite(modele, *conditions) -> bool:
        return bool(db.scalar(select(func.count()).select_from(modele).where(or_(*conditions))))

    if cite(
        Intervention,
        Intervention.etablissement_id == etablissement_id,
        Intervention.prestataire_id == etablissement_id,
    ) or cite(Revision, Revision.etat["prestataire_id"].as_integer() == etablissement_id):
        raise ErreurMetier(
            "Cet établissement figure dans le registre des traitements : il ne peut pas être "
            "supprimé. S'il ne sert plus, décochez « Établissement utilisé ».",
            statut=409,
        )
    if cite(
        Brouillon,
        Brouillon.etablissement_id == etablissement_id,
        Brouillon.saisie["prestataire_id"].as_integer() == etablissement_id,
    ):
        raise ErreurMetier(
            "Un brouillon de traitement utilise cet établissement. Enregistrez-le ou supprimez-le "
            "d'abord, dans Traitements.",
            statut=409,
        )

    parcelles = select(Parcelle.id).where(Parcelle.etablissement_id == etablissement_id)
    for lien in (GroupeParcelle, FinVendangeParcelle):
        db.execute(delete(lien).where(lien.parcelle_id.in_(parcelles)))
    for modele in (Plantation, Groupe, ImportParcellaire, FinVendange):
        db.execute(delete(modele).where(modele.etablissement_id == etablissement_id))
    db.execute(
        update(Parcelle)
        .where(Parcelle.etablissement_id == etablissement_id, Parcelle.supprimee_le.is_(None))
        .values(supprimee_le=maintenant())
    )
    # Le SIRET est libéré : la même entreprise peut être ajoutée de nouveau.
    cible.siret, cible.nom = f"supprime{cible.id:06d}", "Établissement supprimé"
    for champ in ("pacage", *_controles("")):
        setattr(cible, champ, None)
    cible.actif, cible.supprime_le = False, maintenant()
