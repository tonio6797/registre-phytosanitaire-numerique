"""Parcelles, groupes et parcelles hors RPG (PAR-4 à PAR-7, PAR-9, PAR-13)."""

import re

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.db.models import (
    Etablissement,
    FinVendangeParcelle,
    Groupe,
    GroupeParcelle,
    ImportParcellaire,
    Parcelle,
    ParcelleCampagne,
    Plantation,
    Traitement,
    maintenant,
)
from app.domain.parcellaire import CULTURES_VIGNE
from app.domain.roles import TypeEtablissement
from app.domain.surfaces import SurfaceInvalide, lire_surface
from app.erreurs import ErreurMetier, Introuvable
from app.services import etablissements


def lire_campagne(valeur: str) -> str:
    if not re.fullmatch(r"20[0-9]{2}", valeur) or not 2015 <= int(valeur) <= maintenant().year + 2:
        raise ErreurMetier("Indiquez l'année de récolte. Exemple : 2027.", "campagne")
    return valeur


def lire_nom(valeur: str | None) -> str | None:
    nom = " ".join((valeur or "").split())
    if len(nom) > 80:
        raise ErreurMetier("Ce nom dépasse 80 caractères.", "nom")
    return nom or None


def exploitation(db: Session, etablissement_id: int) -> Etablissement:
    trouve = etablissements.obtenir(db, etablissement_id)
    if trouve.type != TypeEtablissement.EXPLOITATION:
        raise ErreurMetier("Un prestataire n'a pas de parcelles. Choisissez une exploitation.")
    return trouve


def toutes(db: Session, etablissement_id: int) -> list[Parcelle]:
    return list(
        db.scalars(
            select(Parcelle)
            .where(Parcelle.etablissement_id == etablissement_id, Parcelle.supprimee_le.is_(None))
            .options(selectinload(Parcelle.versions))
            .order_by(Parcelle.id)
        )
    )


def version_en_vigueur(parcelle: Parcelle, campagne: str) -> ParcelleCampagne | None:
    """La description de la campagne ou, à défaut, la plus récente avant elle."""
    return max(
        (v for v in parcelle.versions if v.campagne <= campagne),
        key=lambda v: v.campagne,
        default=None,
    )


def est_retiree(parcelle: Parcelle, campagne: str) -> bool:
    version = version_en_vigueur(parcelle, campagne)
    return version is not None and version.retiree


def libelle(parcelle: Parcelle, version: ParcelleCampagne) -> str:
    return parcelle.nom or f"Îlot {version.ilot}, parcelle {version.numero}"


def campagnes(parcelles: list[Parcelle]) -> list[str]:
    return sorted({v.campagne for p in parcelles for v in p.versions}, reverse=True)


def dernier_import(db: Session, etablissement_id: int, campagne: str) -> ImportParcellaire | None:
    return db.scalar(
        select(ImportParcellaire)
        .where(
            ImportParcellaire.etablissement_id == etablissement_id,
            ImportParcellaire.campagne == campagne,
        )
        .order_by(ImportParcellaire.id.desc())
        .limit(1)
    )


def obtenir(db: Session, parcelle_id: int) -> Parcelle:
    parcelle = db.get(Parcelle, parcelle_id)
    if parcelle is None or parcelle.supprimee_le is not None:
        raise Introuvable("Cette parcelle n'existe pas.")
    return parcelle


def _surface(texte: str, unite: str) -> int:
    try:
        return lire_surface(texte, unite)
    except SurfaceInvalide as erreur:
        raise ErreurMetier(str(erreur), "surface") from None


def _coordonnee(valeur: str | None, champ: str, limite: int) -> float:
    texte = (valeur or "").strip().replace(",", ".")
    if not re.fullmatch(r"-?[0-9]{1,3}(\.[0-9]{1,15})?", texte) or abs(float(texte)) > limite:
        raise ErreurMetier("Placez la parcelle sur la carte, ou saisissez ses coordonnées.", champ)
    return round(float(texte), 7)


def _precision(valeur: str | None) -> str:
    if ("VRC", valeur) not in CULTURES_VIGNE:
        raise ErreurMetier("Choisissez la destination de la récolte.", "precision")
    return valeur


def _corrections(version: ParcelleCampagne, precision: str | None, bio: bool | None) -> dict:
    """La déclaration reste telle quelle : seul l'écart avec elle est noté à côté (PAR-3)."""
    corrections = {}
    if precision is not None:
        differe = precision != version.precision
        corrections["precision_saisie"] = _precision(precision) if differe else None
    if bio is not None:
        corrections["bio_saisi"] = bio if bio != version.bio else None
    return corrections


def _hors_rpg(
    *,
    surface: str,
    unite: str,
    precision: str | None,
    bio: bool | None,
    insee: str | None,
    latitude: str | None,
    longitude: str | None,
) -> dict:
    insee = (insee or "").strip().upper() or None
    if insee is not None and not re.fullmatch(r"[0-9][0-9AB][0-9]{3}", insee):
        raise ErreurMetier("Choisissez la commune dans la liste, ou tapez son code INSEE.", "insee")
    return {
        "surface_saisie_m2": _surface(surface, unite),
        "code_culture": "VRC",
        "precision": _precision(precision),
        "bio": bool(bio),
        "insee": insee,
        "latitude": _coordonnee(latitude, "latitude", 90),
        "longitude": _coordonnee(longitude, "longitude", 180),
    }


def creer(
    db: Session, *, etablissement_id: int, campagne: str, nom: str | None, **description
) -> Parcelle:
    """Parcelle hors RPG : un point et une surface (PAR-5)."""
    exploitation(db, etablissement_id)
    campagne = lire_campagne(campagne)
    nom = lire_nom(nom)
    if nom is None:
        raise ErreurMetier("Donnez un nom à cette parcelle.", "nom")
    version = ParcelleCampagne(campagne=campagne, **_hors_rpg(**description))
    parcelle = Parcelle(etablissement_id=etablissement_id, nom=nom, versions=[version])
    db.add(parcelle)
    db.flush()
    return parcelle


def modifier(
    db: Session,
    parcelle_id: int,
    *,
    campagne: str,
    nom: str | None,
    retiree: bool,
    surface: str,
    unite: str,
    precision: str | None,
    bio: bool | None,
    **lieu,
) -> Parcelle:
    parcelle = obtenir(db, parcelle_id)
    campagne = lire_campagne(campagne)
    version = version_en_vigueur(parcelle, campagne)
    if version is None:
        raise ErreurMetier("Cette parcelle n'existe pas encore pour cette campagne.", "campagne")
    nom = lire_nom(nom)
    if version.ilot is None:
        if nom is None:
            raise ErreurMetier("Donnez un nom à cette parcelle.", "nom")
        valeurs = _hors_rpg(
            surface=surface,
            unite=unite,
            precision=version.precision if precision is None else precision,
            bio=version.bio if bio is None else bio,
            **lieu,
        )
    else:
        # Numéros, commune et contour viennent de la déclaration : ils se corrigent dans Telepac.
        valeurs = _corrections(version, precision, bio)
        valeurs["surface_saisie_m2"] = _surface(surface, unite) if surface.strip() else None
    parcelle.nom = nom
    changer_version(parcelle, version, campagne, valeurs | {"retiree": retiree})
    db.flush()
    return parcelle


def supprimer(db: Session, parcelle_id: int) -> None:
    """Pour une parcelle créée par erreur. Un traitement, même annulé, l'interdit (PAR-13)."""
    parcelle = obtenir(db, parcelle_id)
    traitee = db.scalar(
        select(func.count()).select_from(Traitement).where(Traitement.parcelle_id == parcelle_id)
    )
    if traitee:
        raise ErreurMetier(
            "Cette parcelle figure dans le registre des traitements : elle ne peut pas être "
            "supprimée. Si vous ne l'exploitez plus, décochez « Parcelle exploitée ».",
            statut=409,
        )
    for lien in (GroupeParcelle, FinVendangeParcelle):
        db.execute(delete(lien).where(lien.parcelle_id == parcelle_id))
    db.execute(
        update(Plantation).where(Plantation.parcelle_id == parcelle_id).values(parcelle_id=None)
    )
    parcelle.supprimee_le = maintenant()


def modifier_lot(
    db: Session,
    *,
    etablissement_id: int,
    campagne: str,
    parcelles: list[int],
    precision: str | None,
    bio: bool | None,
) -> int:
    """Même culture ou même conduite pour plusieurs parcelles. Tout passe, ou rien (PAR-3)."""
    campagne = lire_campagne(campagne)
    if precision is None and bio is None:
        raise ErreurMetier("Choisissez ce qu'il faut changer : la culture, le bio ou les deux.")
    choisies = [p for p in toutes(db, etablissement_id) if p.id in set(parcelles)]
    if len(choisies) != len(set(parcelles)):
        raise ErreurMetier("Une des parcelles choisies n'existe pas.")
    if not choisies:
        raise ErreurMetier("Choisissez au moins une parcelle.")
    for parcelle in choisies:
        version = version_en_vigueur(parcelle, campagne)
        if version is None:
            raise ErreurMetier("Une des parcelles n'existe pas encore pour cette campagne.")
        if version.ilot is not None:
            valeurs = _corrections(version, precision, bio)
        else:
            valeurs = {} if precision is None else {"precision": _precision(precision)}
            valeurs |= {} if bio is None else {"bio": bio}
        changer_version(parcelle, version, campagne, valeurs)
    db.flush()
    return len(choisies)


def reprendre_surfaces(
    db: Session, etablissement_id: int, campagne: str, choix: list[tuple[int, int, int | None]]
) -> int:
    """Surfaces du casier viticole choisies par l'exploitant. Tout passe, ou rien (PAR-16).

    Chaque choix : la parcelle, la surface que l'écran montrait, et celle du casier maintenant.
    """
    campagne = lire_campagne(campagne)
    connues = {p.id: p for p in toutes(db, etablissement_id)}
    if not choix:
        raise ErreurMetier("Choisissez au moins une parcelle.")
    for parcelle_id, montree, casier in choix:
        parcelle = connues.get(parcelle_id)
        version = parcelle and version_en_vigueur(parcelle, campagne)
        if not version:
            raise ErreurMetier("Une des parcelles choisies n'existe pas pour cette campagne.")
        if casier != montree:
            raise ErreurMetier(
                "Le casier viticole a changé depuis. Rechargez la page pour voir ses surfaces.",
                statut=409,
            )
        changer_version(parcelle, version, campagne, {"surface_saisie_m2": casier})
    db.flush()
    return len(choix)


def changer_version(
    parcelle: Parcelle, version: ParcelleCampagne, campagne: str, valeurs: dict
) -> None:
    """Change la description à partir de `campagne`, sans toucher aux précédentes (PAR-7)."""
    if all(getattr(version, champ) == valeur for champ, valeur in valeurs.items()):
        return
    if version.campagne != campagne:
        version = copier_version(parcelle, version, campagne)
    for champ, valeur in valeurs.items():
        setattr(version, champ, valeur)


def copier_version(
    parcelle: Parcelle, version: ParcelleCampagne, campagne: str
) -> ParcelleCampagne:
    """Les campagnes passées gardent leur description (PAR-7)."""
    copie = ParcelleCampagne(
        **{
            colonne.key: getattr(version, colonne.key)
            for colonne in ParcelleCampagne.__table__.columns
            if colonne.key not in {"id", "parcelle_id", "campagne"}
        },
        campagne=campagne,
    )
    parcelle.versions.append(copie)
    return copie


def groupes(db: Session, etablissement_id: int) -> list[Groupe]:
    return list(
        db.scalars(
            select(Groupe)
            .where(Groupe.etablissement_id == etablissement_id)
            .options(selectinload(Groupe.parcelles))
            .order_by(Groupe.nom)
        )
    )


def _obtenir_groupe(db: Session, groupe_id: int) -> Groupe:
    groupe = db.get(Groupe, groupe_id)
    if groupe is None:
        raise Introuvable("Ce groupe n'existe pas.")
    return groupe


def enregistrer_groupe(
    db: Session,
    *,
    nom: str,
    parcelles: list[int],
    etablissement_id: int | None = None,
    groupe_id: int | None = None,
) -> Groupe:
    if groupe_id is not None:
        groupe = _obtenir_groupe(db, groupe_id)
    else:
        groupe = Groupe(etablissement_id=exploitation(db, etablissement_id or 0).id)
    propre = " ".join(nom.split())
    if not 1 <= len(propre) <= 60:
        raise ErreurMetier("Donnez au groupe un nom de 60 caractères au plus.", "nom")
    for autre in groupes(db, groupe.etablissement_id):
        if autre is not groupe and autre.nom.casefold() == propre.casefold():
            raise ErreurMetier(f"Le groupe « {autre.nom} » existe déjà.", "nom", 409)
    membres = [p for p in toutes(db, groupe.etablissement_id) if p.id in set(parcelles)]
    if len(membres) != len(set(parcelles)):
        raise ErreurMetier("Une des parcelles choisies n'existe pas.")
    if not membres:
        raise ErreurMetier("Choisissez au moins une parcelle.")
    groupe.nom, groupe.parcelles = propre, membres
    db.add(groupe)
    db.flush()
    return groupe


def supprimer_groupe(db: Session, groupe_id: int) -> None:
    """Un groupe n'est qu'un raccourci : ses parcelles restent."""
    db.delete(_obtenir_groupe(db, groupe_id))
