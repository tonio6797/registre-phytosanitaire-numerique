"""Plantations du casier viticole, rattachées aux parcelles par l'exploitant (PAR-14)."""

import logging
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.orm import Session

from app.adapters import cadastre, cvi
from app.adapters.source import SourceInvalide
from app.db.models import Plantation
from app.domain.cadastre import proposer
from app.domain.geometrie import Contour
from app.domain.texte import normaliser
from app.erreurs import ErreurMetier
from app.services import parcelles

journal = logging.getLogger("registre")
TAILLE_MAX = 5_000_000
# Ce qui distingue deux plantations d'une même référence cadastrale.
DETAIL = ("cepage", "annee", "ordre")


@dataclass(frozen=True)
class Apercu:
    colonnes: list[cvi.Colonne]
    choix: dict[str, int | None]
    unite: str
    # Vide tant que la colonne du cépage n'est pas choisie.
    cepages: list[dict]
    plantations: int
    # Telle qu'elle sera enregistrée : la référence cadastrale a pu être découpée.
    premiere: dict | None
    surface_m2: int
    sans_cepage: int
    surfaces_illisibles: list[str]
    # Plantations déjà importées, que ce fichier remplacera.
    remplacees: int


@dataclass(frozen=True)
class Propose:
    plantations: list[int]
    parcelle_id: int
    # Part de la surface plantée qui tient dans la parcelle, en pour cent.
    part: int
    a_verifier: bool


@dataclass(frozen=True)
class Trace:
    """Contour d'une référence au plan cadastral, pour la montrer sur la carte."""

    plantations: list[int]
    contour: Contour


@dataclass(frozen=True)
class Rapprochement:
    """Rien n'est enregistré : c'est l'exploitant qui valide (PAR-15)."""

    propositions: list[Propose]
    # Références cadastrales sans proposition, et pourquoi.
    sans_correspondance: int
    absentes_du_plan: int
    incompletes: int
    communes_en_echec: list[str]
    traces: list[Trace]


def _cle(valeurs: dict) -> tuple[str, ...]:
    """Ce qui désigne la même plantation d'un fichier à l'autre, quelle que soit l'écriture."""
    insee, section, numero = valeurs["insee"], valeurs["section"], valeurs["numero"]
    if plan := cadastre.identifiant(insee, section, numero):
        lieu = (plan,)
    else:
        # Sans code de commune, au moins les zéros de tête : « 0A » et « A », « 0001 » et « 1 ».
        zeros = (normaliser(v or "").lstrip("0") for v in (section, numero))
        lieu = (insee or "", normaliser(valeurs["commune"] or ""), *zeros)
    return (*lieu, *(normaliser(valeurs[c] or "") for c in DETAIL))


def lister(db: Session, etablissement_id: int) -> list[Plantation]:
    return list(
        db.scalars(
            select(Plantation)
            .where(Plantation.etablissement_id == etablissement_id)
            .order_by(Plantation.commune, Plantation.section, Plantation.numero, Plantation.id)
        )
    )


def _lire(
    fichier: bytes, colonnes: dict[str, int | None] | None, unite: str | None
) -> tuple[cvi.Tableau, dict[str, int | None], str, cvi.Lecture]:
    if len(fichier) > TAILLE_MAX:
        raise ErreurMetier("Ce fichier est trop gros pour un parcellaire viticole.")
    try:
        tableau = cvi.lire_tableau(fichier)
    except SourceInvalide as erreur:
        raise ErreurMetier(str(erreur)) from None
    choix = cvi.proposer_colonnes(tableau) if colonnes is None else colonnes
    if set(choix) != set(cvi.RECHERCHES) or any(
        i is not None and not 0 <= i < len(tableau.colonnes) for i in choix.values()
    ):
        raise ErreurMetier("Une des colonnes choisies n'existe pas dans ce fichier.")
    unite = unite or cvi.proposer_unite(tableau, choix["surface"])
    if unite not in cvi.UNITES:
        raise ErreurMetier("Choisissez l'unité des surfaces.", "unite")
    if choix["cepage"] is None:
        return tableau, choix, unite, cvi.Lecture([])
    return tableau, choix, unite, cvi.lire_plantations(tableau, choix, unite)


def apercu(
    db: Session,
    etablissement_id: int,
    fichier: bytes,
    colonnes: dict[str, int | None] | None,
    unite: str | None,
) -> Apercu:
    parcelles.exploitation(db, etablissement_id)
    tableau, choix, unite, lues = _lire(fichier, colonnes, unite)
    par_cepage: dict[str, dict] = {}
    for p in lues.plantations:
        c = par_cepage.setdefault(
            p["cepage"], {"cepage": p["cepage"], "nombre": 0, "surface_m2": 0}
        )
        c["nombre"] += 1
        c["surface_m2"] += p["surface_m2"] or 0
    return Apercu(
        colonnes=tableau.colonnes,
        choix=choix,
        unite=unite,
        cepages=sorted(par_cepage.values(), key=lambda c: (-c["surface_m2"], c["cepage"])),
        plantations=len(lues.plantations),
        premiere=next(iter(lues.plantations), None),
        surface_m2=sum(c["surface_m2"] for c in par_cepage.values()),
        sans_cepage=lues.sans_cepage,
        surfaces_illisibles=lues.surfaces_illisibles[:5],
        remplacees=len(lister(db, etablissement_id)),
    )


def importer(
    db: Session,
    etablissement_id: int,
    fichier: bytes,
    colonnes: dict[str, int | None] | None,
    unite: str | None,
) -> dict[str, int]:
    """Remplace le parcellaire précédent. Une plantation inchangée garde son rattachement."""
    parcelles.exploitation(db, etablissement_id)
    lues = _lire(fichier, colonnes, unite)[3]
    if not lues.plantations:
        raise ErreurMetier("Choisissez la colonne qui donne le cépage.", "cepage")
    liens: dict[tuple[str, ...], set[int | None]] = defaultdict(set)
    for p in lister(db, etablissement_id):
        liens[_cle(vars(p))].add(p.parcelle_id)
    # SQLite redonnerait les identifiants libérés : un onglet resté ouvert rattacherait alors
    # d'autres plantations que celles qu'il affiche.
    suivant = (db.scalar(select(func.max(Plantation.id))) or 0) + 1
    lignes = []
    for id, p in enumerate(lues.plantations, suivant):
        anciennes = liens.get(_cle(p), set())
        # Deux parcelles pour la même clé : c'est à l'exploitant de choisir.
        lien = next(iter(anciennes)) if len(anciennes) == 1 else None
        lignes.append(p | {"id": id, "etablissement_id": etablissement_id, "parcelle_id": lien})
    db.execute(delete(Plantation).where(Plantation.etablissement_id == etablissement_id))
    db.execute(insert(Plantation), lignes)
    rattachees = sum(p["parcelle_id"] is not None for p in lignes)
    return {"plantations": len(lignes), "rattachees": rattachees}


def rattacher(
    db: Session, etablissement_id: int, plantations: list[int], parcelle_id: int | None
) -> None:
    connues = {p.id for p in lister(db, etablissement_id)}
    if not plantations or not set(plantations) <= connues:
        raise ErreurMetier("Ce parcellaire a changé entre-temps. Rechargez la page.", statut=409)
    if parcelle_id is not None and parcelle_id not in {
        p.id for p in parcelles.toutes(db, etablissement_id)
    }:
        raise ErreurMetier("Cette parcelle n'existe pas.")
    db.execute(
        update(Plantation).where(Plantation.id.in_(plantations)).values(parcelle_id=parcelle_id)
    )


def rapprocher(db: Session, etablissement_id: int, adresse: str) -> Rapprochement:
    """Propose une parcelle à chaque référence cadastrale qui n'en a pas encore.

    Seuls les codes des communes partent vers le service du cadastre, un fichier par commune.
    """
    parcelles.exploitation(db, etablissement_id)
    contours = {}
    for parcelle in parcelles.toutes(db, etablissement_id):
        version = max(parcelle.versions, key=lambda v: v.campagne, default=None)
        if version and not version.retiree and version.contour:
            contours[parcelle.id] = version.contour
    if not contours:
        raise ErreurMetier("Aucune parcelle n'a de contour. Importez d'abord Telepac.")
    # Par identifiant du plan : « 1 » et « 0001 » sont la même parcelle.
    references: dict[tuple[str, str], list[Plantation]] = defaultdict(list)
    illisibles = set()
    for p in lister(db, etablissement_id):
        cle = cadastre.identifiant(p.insee, p.section, p.numero)
        if p.insee and cle:
            references[p.insee, cle].append(p)
        elif p.parcelle_id is None:
            illisibles.add((p.insee, p.commune, p.section, p.numero))
    a_placer: dict[str, dict[str, list[Plantation]]] = defaultdict(dict)
    for (insee, cle), plantees in references.items():
        # Une référence déjà rattachée, même en partie, a été vue par l'exploitant.
        if all(p.parcelle_id is None for p in plantees):
            a_placer[insee][cle] = plantees
    # Les références déjà rattachées des communes lues sont aussi tracées : on peut les vérifier.
    par_commune: dict[str, dict[str, list[Plantation]]] = defaultdict(dict)
    for (insee, cle), plantees in references.items():
        if insee in a_placer:
            par_commune[insee][cle] = plantees
    propositions, sans, absentes, echecs, traces = [], 0, 0, [], []
    for insee, cherchees in a_placer.items():
        try:
            plan = cadastre.contours(adresse, insee, par_commune[insee].keys())
        except SourceInvalide as erreur:
            journal.warning("Plan cadastral non lu : %s", erreur)
            echecs.append(next(iter(cherchees.values()))[0].commune or insee)
            continue
        traces += [Trace([p.id for p in par_commune[insee][cle]], c) for cle, c in plan.items()]
        for cle, plantees in cherchees.items():
            if cle not in plan:
                absentes += 1
                continue
            surfaces = [p.surface_m2 for p in plantees]
            plantee = None if None in surfaces else sum(surfaces)
            trouvee = proposer(plan[cle], plantee, contours)
            if trouvee is None:
                sans += 1
                continue
            propositions.append(
                Propose(
                    [p.id for p in plantees],
                    trouvee.parcelle_id,
                    round(trouvee.part * 100),
                    trouvee.a_verifier,
                )
            )
    return Rapprochement(propositions, sans, absentes, len(illisibles), echecs, traces)


def rattacher_lot(db: Session, etablissement_id: int, choix: list[tuple[list[int], int]]) -> None:
    for plantations, parcelle_id in choix:
        rattacher(db, etablissement_id, plantations, parcelle_id)


def surface_plantee(plantees: list[Plantation]) -> int | None:
    """Total du casier pour une parcelle. Inconnu dès qu'une surface manque (PAR-16)."""
    surfaces = [p.surface_m2 for p in plantees]
    return sum(surfaces) if surfaces and None not in surfaces else None


def par_parcelle(db: Session, etablissement_id: int) -> dict[int, list[Plantation]]:
    trouvees = defaultdict(list)
    for p in lister(db, etablissement_id):
        if p.parcelle_id is not None:
            trouvees[p.parcelle_id].append(p)
    return trouvees
