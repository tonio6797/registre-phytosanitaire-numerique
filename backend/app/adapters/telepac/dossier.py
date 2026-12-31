"""« Dossier complet (XML) » exporté de Telepac (PAR-1, PAR-3).

Le format n'est pas documenté. Les éléments sont cherchés par nom local, sans chemin fixe.
Le courriel, l'assureur et les demandes d'aides ne sont pas lus.
"""

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from app.adapters.source import SourceInvalide
from app.domain.geometrie import Contour, lambert93_vers_wgs84, surface_m2

TAILLE_MAX = 20_000_000
# Emprise de la métropole en Lambert-93, Corse comprise.
X_MIN, X_MAX, Y_MIN, Y_MAX = 0, 1_300_000, 6_000_000, 7_200_000

QUEL_FICHIER = "Dans Telepac, ouvrez « Import/Export », puis « Export dossier complet (XML) »."


@dataclass(frozen=True)
class ParcelleLue:
    ilot: str
    numero: str
    insee: str | None
    code_culture: str | None
    precision: str | None
    bio: bool
    type_bio: str | None
    surface_m2: int | None
    surface_admissible_ares: int | None
    contour: Contour | None


@dataclass(frozen=True)
class Dossier:
    siret: str | None
    pacage: str | None
    # Année lue dans le nom du format : à confirmer par l'utilisateur.
    campagne: str | None
    version_format: str
    parcelles: list[ParcelleLue]


class _SansDoctype(ET.TreeBuilder):
    """Un export Telepac n'a pas de DOCTYPE. Le refuser écarte les entités piégées."""

    def doctype(self, name, pubid, system):
        raise SourceInvalide(f"Ce fichier XML n'est pas un export Telepac. {QUEL_FICHIER}")


def _nom(element: ET.Element) -> str:
    return element.tag.rpartition("}")[2]


def _enfants(element: ET.Element | None, nom: str) -> list[ET.Element]:
    return [] if element is None else [e for e in element if _nom(e) == nom]


def _premier(element: ET.Element | None, *noms: str) -> ET.Element | None:
    """Suit un chemin d'enfants directs."""
    for nom in noms:
        element = next(iter(_enfants(element, nom)), None)
    return element


def _texte(element: ET.Element | None) -> str | None:
    return ((element.text or "").strip() or None) if element is not None else None


def _anneau(element: ET.Element, ou: str) -> list[tuple[Decimal, Decimal]]:
    texte = " ".join(e.text or "" for e in element.iter() if _nom(e) == "coordinates")
    try:
        points = [(Decimal(x), Decimal(y)) for x, y in (c.split(",") for c in texte.split())]
    except ValueError, InvalidOperation:
        raise SourceInvalide(f"Le contour de {ou} est illisible.") from None
    if not all(v.is_finite() for point in points for v in point):
        raise SourceInvalide(f"Le contour de {ou} est illisible.")
    if len(points) < 3:
        raise SourceInvalide(f"Le contour de {ou} est incomplet.")
    if not all(X_MIN < x < X_MAX and Y_MIN < y < Y_MAX for x, y in points):
        raise SourceInvalide(
            f"Le contour de {ou} est hors de la métropole. Seuls les dossiers de métropole, en "
            "coordonnées Lambert-93, sont pris en charge."
        )
    return points if points[0] == points[-1] else [*points, points[0]]


def _contour(parcelle: ET.Element, ou: str) -> tuple[Contour | None, int | None]:
    polygones = []
    geometrie = _premier(parcelle, "geometrie")
    for polygone in geometrie.iter() if geometrie is not None else ():
        if _nom(polygone) != "Polygon":
            continue
        exterieurs = _enfants(polygone, "outerBoundaryIs")
        if len(exterieurs) != 1:
            raise SourceInvalide(f"Le contour de {ou} est illisible.")
        trous = _enfants(polygone, "innerBoundaryIs")
        polygones.append([_anneau(a, ou) for a in (*exterieurs, *trous)])
    if not polygones:
        return None, None
    degres = [
        [
            [tuple(round(v, 7) for v in lambert93_vers_wgs84(float(x), float(y))) for x, y in a]
            for a in polygone
        ]
        for polygone in polygones
    ]
    return degres, surface_m2(polygones)


def _parcelle(ilot: ET.Element, element: ET.Element) -> ParcelleLue:
    descriptif = _premier(element, "descriptif-parcelle")
    numero_ilot = (ilot.get("numero-ilot") or "").strip()
    numero = (descriptif.get("numero-parcelle") or "").strip() if descriptif is not None else ""
    if not re.fullmatch(r"[0-9]{1,4}", numero_ilot) or not re.fullmatch(r"[0-9]{1,3}", numero):
        raise SourceInvalide("Une parcelle du fichier n'a pas de numéro d'îlot ou de parcelle.")
    ou = f"la parcelle {numero} de l'îlot {numero_ilot}"
    culture = _premier(descriptif, "culture-principale")
    bio = _premier(descriptif, "agri-bio")
    admissible = _texte(_premier(element, "surface-admissible"))
    if admissible is not None and not re.fullmatch(r"[0-9]{1,7}", admissible):
        raise SourceInvalide(f"La surface de {ou} n'est pas un nombre entier d'ares.")
    insee = _texte(_premier(ilot, "commune"))
    if insee is not None and not re.fullmatch(r"[0-9][0-9AB][0-9]{3}", insee):
        raise SourceInvalide(f"Le code commune de {ou} est illisible.")
    contour, surface = _contour(element, ou)
    return ParcelleLue(
        ilot=numero_ilot,
        numero=numero,
        insee=insee,
        code_culture=_texte(_premier(culture, "code-culture")),
        precision=_texte(_premier(culture, "precision")),
        bio=bio is not None and bio.get("conduite-bio") == "true",
        type_bio=(bio.get("type-conduite-bio") if bio is not None else None) or None,
        surface_m2=surface,
        surface_admissible_ares=int(admissible) if admissible else None,
        contour=contour,
    )


def analyser(contenu: bytes) -> Dossier:
    if contenu.startswith(b"PK"):
        raise SourceInvalide(f"Ce fichier est un ZIP, il faut le XML. {QUEL_FICHIER}")
    if contenu.startswith(b"%PDF"):
        raise SourceInvalide(f"Ce fichier est un PDF, il faut le XML. {QUEL_FICHIER}")
    try:
        racine = ET.fromstring(contenu, ET.XMLParser(target=_SansDoctype()))  # noqa: S314
    except ET.ParseError, ValueError, LookupError:
        raise SourceInvalide(
            f"Ce fichier n'est pas un XML lisible, ou il est incomplet. {QUEL_FICHIER}"
        ) from None
    producteurs = [e for e in racine.iter() if _nom(e) == "producteur"]
    if not producteurs:
        raise SourceInvalide(f"Ce fichier XML n'est pas un export Telepac. {QUEL_FICHIER}")
    if len(producteurs) > 1:
        raise SourceInvalide("Ce fichier contient plusieurs exploitations. Exportez la vôtre.")
    [producteur] = producteurs
    parcelles = [
        _parcelle(ilot, parcelle)
        for ilot in producteur.iter()
        if _nom(ilot) == "ilot"
        for parcelle in ilot.iter()
        if _nom(parcelle) == "parcelle"
    ]
    if not parcelles:
        raise SourceInvalide(
            f"Ce dossier ne contient aucune parcelle. Vérifiez la campagne choisie. {QUEL_FICHIER}"
        )
    references = [(p.ilot, p.numero) for p in parcelles]
    if len(set(references)) != len(references):
        raise SourceInvalide("Deux parcelles du fichier portent le même numéro.")
    version = (producteur.get("fichier-xsd") or "").strip()[:80]
    annee = re.search(r"20[0-9]{2}", version)
    return Dossier(
        siret=_texte(_premier(producteur, "demandeur", "siret")),
        pacage=(producteur.get("numero-pacage") or "").strip() or None,
        campagne=annee[0] if annee else None,
        version_format=version,
        parcelles=parcelles,
    )
