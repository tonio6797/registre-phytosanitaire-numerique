"""Import d'un dossier Telepac : aperçu, puis enregistrement (PAR-1 à PAR-3, PAR-7, PAR-10)."""

import hashlib
import json
from dataclasses import asdict, dataclass

from sqlalchemy.orm import Session

from app.adapters.source import SourceInvalide
from app.adapters.telepac import dossier as telepac
from app.db.models import ImportParcellaire, Parcelle, ParcelleCampagne
from app.domain.geometrie import point_representatif
from app.domain.identifiants import normaliser_pacage
from app.domain.parcellaire import (
    Connue,
    Recue,
    Statut,
    est_vigne,
    libelle_culture,
    rapprocher,
)
from app.domain.surfaces import en_ares
from app.erreurs import ErreurMetier
from app.services import parcelles as service

ECART_SIGNALE_M2 = 100


@dataclass(frozen=True)
class LigneApercu:
    reference: str
    ilot: str
    numero: str
    insee: str | None
    culture: str
    bio: bool
    surface_m2: int | None
    surface_admissible_ares: int | None
    # Plus d'un are entre la surface retenue et la surface admissible.
    ecart: bool
    contour: list | None
    longitude: float | None
    latitude: float | None
    statut: Statut
    parcelle_id: int | None
    nom: str | None
    changements: list[str]
    candidates: list[dict]


@dataclass(frozen=True)
class Apercu:
    campagne: str
    # Identifie ce que l'utilisateur a vu : l'import refuse d'enregistrer autre chose.
    empreinte: str
    avertissements: list[str]
    # Celui du dossier, s'il manque à l'exploitation ou diffère du sien.
    pacage_propose: str | None
    pacage_actuel: str | None
    parcelles: list[LigneApercu]
    disparues: list[dict]
    ignorees: list[dict]


def _reference(ilot: str | None, numero: str | None) -> str:
    return f"{ilot}-{numero}"


def _description(lue: telepac.ParcelleLue) -> dict:
    contour = json.loads(json.dumps(lue.contour))
    longitude, latitude = point_representatif(contour) if contour else (None, None)
    return {
        "ilot": lue.ilot,
        "numero": lue.numero,
        "insee": lue.insee,
        "code_culture": lue.code_culture,
        "precision": lue.precision,
        "bio": lue.bio,
        "type_bio": lue.type_bio,
        "surface_contour_m2": lue.surface_m2,
        "surface_admissible_ares": lue.surface_admissible_ares,
        "contour": contour,
        "longitude": longitude,
        "latitude": latitude,
    }


def _reprises(avant: ParcelleCampagne | None, valeurs: dict) -> dict:
    """Une correction tient tant que la déclaration ne change pas sur ce point.

    Une valeur déclarée qui rejoint la correction la rend inutile.
    """
    surface = precision = bio = None
    if avant is not None:
        if avant.contour == valeurs["contour"]:
            surface = avant.surface_saisie_m2
        if avant.precision == valeurs["precision"]:
            precision = avant.precision_saisie
        if avant.bio == valeurs["bio"]:
            bio = avant.bio_saisi
    return {"surface_saisie_m2": surface, "precision_saisie": precision, "bio_saisi": bio}


def _changements(avant: ParcelleCampagne, valeurs: dict) -> list[str]:
    apres = ParcelleCampagne(**valeurs, **_reprises(avant, valeurs))
    changements = []
    if avant.ilot is None:
        changements.append("placée à la main jusqu'ici, reprise de Telepac")
    elif (avant.ilot, avant.numero) != (apres.ilot, apres.numero):
        changements.append(f"était l'îlot {avant.ilot}, parcelle {avant.numero}")
    if avant.surface_m2 != apres.surface_m2:
        a, b = (
            "inconnue" if s is None else en_ares(s) for s in (avant.surface_m2, apres.surface_m2)
        )
        a += " (corrigée à la main)" if avant.surface_saisie_m2 is not None else ""
        changements.append(f"surface {a}, devient {b}")
    elif avant.contour != apres.contour:
        changements.append("contour modifié")
    if avant.surface_admissible_ares != apres.surface_admissible_ares:
        changements.append("surface admissible modifiée")
    if avant.insee != apres.insee:
        changements.append(f"commune {avant.insee or 'inconnue'}, devient {apres.insee}")
    if avant.bio_retenu != apres.bio_retenu:
        suite = " (corrigé à la main)" if avant.bio_saisi is not None else ""
        changements.append(("devient bio" if apres.bio_retenu else "n'est plus bio") + suite)
    elif avant.type_bio != apres.type_bio:
        changements.append("type de conduite bio modifié")
    if avant.precision_retenue != apres.precision_retenue:
        a, b = (
            libelle_culture(v.code_culture, v.precision_retenue).lower() for v in (avant, apres)
        )
        a += " (corrigée à la main)" if avant.precision_saisie is not None else ""
        changements.append(f"culture {a}, devient {b}")
    return changements


def _version_proche(parcelle: Parcelle, campagne: str) -> ParcelleCampagne:
    """Pour comparer : la version en vigueur, sinon la première qui suit."""
    return service.version_en_vigueur(parcelle, campagne) or parcelle.versions[0]


def _lire(fichier: bytes) -> telepac.Dossier:
    if len(fichier) > telepac.TAILLE_MAX:
        raise ErreurMetier(
            f"Ce fichier est trop gros pour un dossier PAC. {telepac.QUEL_FICHIER}", "fichier"
        )
    try:
        return telepac.analyser(fichier)
    except SourceInvalide as erreur:
        raise ErreurMetier(str(erreur), "fichier") from None


def _pacage_lu(dossier) -> str | None:
    try:
        return normaliser_pacage(dossier.pacage or "")
    except ValueError:
        return None


def _pacage_propose(etablissement, dossier) -> str | None:
    lu = _pacage_lu(dossier)
    return lu if lu != etablissement.pacage else None


def _avertissements(db: Session, etablissement, dossier, campagne: str) -> list[str]:
    messages = []
    if dossier.siret and dossier.siret != etablissement.siret:
        messages.append(
            f"Le SIRET du dossier ({dossier.siret}) n'est pas celui de « {etablissement.nom} ». "
            "Vérifiez que c'est la bonne exploitation."
        )
    propose = _pacage_propose(etablissement, dossier)
    if dossier.pacage and not _pacage_lu(dossier):
        messages.append(
            f"Le numéro PACAGE du dossier ({dossier.pacage}) est illisible. "
            "Vérifiez que c'est la bonne exploitation."
        )
    elif propose and etablissement.pacage:
        messages.append(
            f"Le numéro PACAGE du dossier ({propose}) n'est pas celui de l'exploitation "
            f"({etablissement.pacage})."
        )
    if dossier.campagne and dossier.campagne != campagne:
        messages.append(
            f"Le fichier semble venir de la campagne {dossier.campagne}, pas {campagne}."
        )
    if service.dernier_import(db, etablissement.id, campagne):
        messages.append(
            f"Un dossier a déjà été importé pour {campagne} : ses parcelles seront mises à jour."
        )
    return messages


def apercu(
    db: Session, *, etablissement_id: int, fichier: bytes, campagne: str | None = None
) -> Apercu:
    """N'écrit rien. Sans campagne, prend celle que le fichier laisse deviner."""
    etablissement = service.exploitation(db, etablissement_id)
    dossier = _lire(fichier)
    campagne = service.lire_campagne(campagne or dossier.campagne or "")
    connues = {p.id: p for p in service.toutes(db, etablissement_id)}
    versions = {i: _version_proche(p, campagne) for i, p in connues.items()}

    def nommer(parcelle_id: int) -> dict:
        return {
            "id": parcelle_id,
            "nom": connues[parcelle_id].nom,
            "libelle": service.libelle(connues[parcelle_id], versions[parcelle_id]),
        }

    retenues, ignorees = [], []
    for lue in dossier.parcelles:
        if not est_vigne(lue.code_culture):
            motif = f"culture {lue.code_culture or 'non indiquée'}, hors vigne"
        elif lue.surface_m2 is None and lue.surface_admissible_ares is None:
            motif = "ni contour, ni surface"
        else:
            retenues.append(lue)
            continue
        ignorees.append({"libelle": f"Îlot {lue.ilot}, parcelle {lue.numero}", "motif": motif})
    rapprochements = rapprocher(
        [Recue((lue.ilot, lue.numero), lue.contour) for lue in retenues],
        [
            Connue(
                i,
                (v.ilot, v.numero) if v.ilot else None,
                v.contour,
                None if v.contour or v.longitude is None else (v.longitude, v.latitude),
            )
            for i, v in versions.items()
        ],
    )

    lignes = []
    for lue, rapprochement in zip(retenues, rapprochements, strict=True):
        valeurs = _description(lue)
        connue = rapprochement.parcelle_id
        reprises = _reprises(versions[connue] if connue else None, valeurs)
        version = ParcelleCampagne(**valeurs, **reprises)
        admissible = lue.surface_admissible_ares
        changements = _changements(versions[connue], valeurs) if connue else []
        if connue and service.est_retiree(connues[connue], campagne):
            changements.append("était retirée, revient")
        lignes.append(
            LigneApercu(
                reference=_reference(lue.ilot, lue.numero),
                ilot=lue.ilot,
                numero=lue.numero,
                insee=lue.insee,
                culture=libelle_culture(lue.code_culture, version.precision_retenue),
                bio=version.bio_retenu,
                surface_m2=version.surface_m2,
                surface_admissible_ares=admissible,
                ecart=(
                    version.surface_m2 is not None
                    and admissible is not None
                    and abs(version.surface_m2 - admissible * 100) > ECART_SIGNALE_M2
                ),
                contour=valeurs["contour"],
                longitude=valeurs["longitude"],
                latitude=valeurs["latitude"],
                statut=rapprochement.statut,
                parcelle_id=connue,
                nom=connues[connue].nom if connue else None,
                changements=changements,
                candidates=[nommer(i) for i in rapprochement.candidates],
            )
        )
    if not lignes:
        raise ErreurMetier("Ce dossier ne contient aucune parcelle de vigne.", "fichier")

    associees = {ligne.parcelle_id for ligne in lignes}
    disparues = [
        nommer(i)
        for i, parcelle in connues.items()
        if i not in associees
        and versions[i].ilot is not None
        and versions[i].campagne <= campagne
        and not service.est_retiree(parcelle, campagne)
    ]
    propose = _pacage_propose(etablissement, dossier)
    # L'accord de reprise porte sur les deux numéros affichés.
    pacages = [propose, etablissement.pacage]
    vu = [etablissement_id, campagne, [asdict(x) for x in lignes], disparues, ignorees, pacages]
    return Apercu(
        campagne=campagne,
        empreinte=hashlib.sha256(json.dumps(vu).encode()).hexdigest(),
        avertissements=_avertissements(db, etablissement, dossier, campagne),
        pacage_propose=propose,
        pacage_actuel=etablissement.pacage,
        parcelles=lignes,
        disparues=disparues,
        ignorees=ignorees,
    )


def importer(
    db: Session,
    *,
    etablissement_id: int,
    fichier: bytes,
    campagne: str,
    empreinte: str,
    noms: dict[str, str],
    choix: dict[str, int | None],
    gardees: list[int],
    reprendre_pacage: bool = False,
) -> int:
    """Enregistre ce que l'aperçu montrait. `choix` tranche les doutes : une parcelle, ou aucune."""
    vu = apercu(db, etablissement_id=etablissement_id, fichier=fichier, campagne=campagne)
    if vu.empreinte != empreinte:
        raise ErreurMetier(
            "Le parcellaire a changé depuis l'aperçu. Choisissez à nouveau le fichier.", statut=409
        )
    connues = {p.id: p for p in service.toutes(db, etablissement_id)}
    descriptions = {
        _reference(lue.ilot, lue.numero): _description(lue) for lue in _lire(fichier).parcelles
    }
    utilisees = {ligne.parcelle_id for ligne in vu.parcelles if ligne.parcelle_id}
    for ligne in vu.parcelles:
        cible = ligne.parcelle_id
        if ligne.statut is Statut.DOUTE:
            ou = f"l'îlot {ligne.ilot}, parcelle {ligne.numero}"
            if ligne.reference not in choix:
                raise ErreurMetier(f"Dites si {ou}, est une parcelle déjà connue ou nouvelle.")
            cible = choix[ligne.reference]
            if cible is not None and cible not in {c["id"] for c in ligne.candidates}:
                raise ErreurMetier(f"La parcelle choisie pour {ou}, n'est pas proposée.")
            if cible in utilisees:
                raise ErreurMetier("La même parcelle est choisie deux fois. Corrigez un des choix.")
            if cible is not None:
                utilisees.add(cible)
        if cible is None:
            parcelle = Parcelle(etablissement_id=etablissement_id)
            db.add(parcelle)
        else:
            parcelle = connues[cible]
        if ligne.reference in noms:
            parcelle.nom = service.lire_nom(noms[ligne.reference])
        _decrire(parcelle, descriptions[ligne.reference], campagne)
    for disparue in vu.disparues:
        if disparue["id"] not in utilisees and disparue["id"] not in gardees:
            parcelle = connues[disparue["id"]]
            version = service.version_en_vigueur(parcelle, campagne)
            service.changer_version(parcelle, version, campagne, {"retiree": True})
    if reprendre_pacage and vu.pacage_propose:
        service.exploitation(db, etablissement_id).pacage = vu.pacage_propose
    db.add(
        ImportParcellaire(
            etablissement_id=etablissement_id,
            campagne=campagne,
            empreinte=hashlib.sha256(fichier).hexdigest(),
            version_format=_lire(fichier).version_format,
            parcelles=len(vu.parcelles),
        )
    )
    db.flush()
    return len(vu.parcelles)


def _decrire(parcelle: Parcelle, valeurs: dict, campagne: str) -> None:
    avant = service.version_en_vigueur(parcelle, campagne)
    valeurs = valeurs | _reprises(avant, valeurs) | {"retiree": False}
    if avant is not None and avant.campagne == campagne:
        for champ, valeur in valeurs.items():
            setattr(avant, champ, valeur)
    else:
        parcelle.versions.append(ParcelleCampagne(campagne=campagne, **valeurs))
