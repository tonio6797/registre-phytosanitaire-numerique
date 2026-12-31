"""Contours du plan cadastral, par commune (PAR-15).

Le fichier d'une commune est lu ligne à ligne, sans jamais l'avoir entier en mémoire : celui d'une
grande ville dépasse 25 Mo une fois décompressé. Il n'est pas conservé.
"""

import gzip
import io
import json
import re
import zlib
from collections.abc import Set

from app.adapters.source import SourceInvalide, telecharger
from app.domain.geometrie import Contour

TAILLE_MAX = 40_000_000
# Une parcelle par ligne. La plus longue lue faisait quelques dizaines de kilo-octets.
LIGNE_MAX = 5_000_000
DECOMPRESSEE_MAX = 400_000_000
IDENTIFIANT = re.compile(rb'"id" ?: ?"([0-9A-Z]{14})"')


def identifiant(insee: str | None, section: str | None, numero: str | None) -> str | None:
    """« 21054 », « 0A », « 0012 » donnent « 210540000A0012 ». Rien si c'est incomplet."""
    lue = re.fullmatch(r"(?:([0-9]{3}) )?([0-9A-Z]{1,2})", (section or "").upper())
    if not insee or not lue or not re.fullmatch(r"[0-9]{1,4}", numero or ""):
        return None
    prefixe, lettres = lue.groups()
    return f"{insee}{prefixe or '000'}{lettres:0>2}{numero:0>4}"


def adresse(base: str, insee: str) -> str:
    departement = insee[:3] if insee.startswith("97") else insee[:2]
    return f"{base}/{departement}/{insee}/cadastre-{insee}-parcelles.json.gz"


def _contour(geometrie: dict) -> Contour:
    polygones = geometrie["coordinates"]
    if geometrie["type"] == "Polygon":
        polygones = [polygones]
    elif geometrie["type"] != "MultiPolygon":
        raise ValueError(geometrie["type"])
    return [[[(float(x), float(y)) for x, y, *_ in a] for a in p] for p in polygones]


def lire(contenu: bytes, cherchees: Set[str]) -> dict[str, Contour]:
    """Les contours des parcelles demandées. Celles que le plan ne connaît pas sont absentes."""
    trouvees: dict[str, Contour] = {}
    vues = lu = 0
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(contenu)) as fichier:
            while ligne := fichier.readline(LIGNE_MAX):
                lu += len(ligne)
                if lu > DECOMPRESSEE_MAX:
                    raise SourceInvalide("Le plan cadastral reçu est anormalement gros.")
                lue = IDENTIFIANT.search(ligne)
                if not lue:
                    continue
                vues += 1
                if (cle := lue[1].decode()) in cherchees:
                    trouvees[cle] = _contour(json.loads(ligne.strip().rstrip(b","))["geometry"])
    except (OSError, EOFError, zlib.error, ValueError, KeyError, TypeError) as erreur:
        raise SourceInvalide("Le plan cadastral reçu est illisible.") from erreur
    if not vues:
        raise SourceInvalide("Le plan cadastral reçu est vide, ou son format a changé.")
    return trouvees


def contours(base: str, insee: str, cherchees: Set[str]) -> dict[str, Contour]:
    return lire(telecharger(adresse(base, insee), TAILLE_MAX), cherchees)
