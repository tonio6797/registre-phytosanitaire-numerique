"""Communes de l'API Découpage administratif (PAR-5, PAR-12).

Une copie est livrée dans `app/referentiels/` : elle sert tant que l'API n'a pas répondu.
"""

import csv
import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.adapters.dgal_references import DOSSIER
from app.adapters.source import SourceInvalide

# Version du code de lecture : l'augmenter fait relire un fichier déjà chargé.
ANALYSE = 1
TAILLE_MAX = 20_000_000
_INSEE = re.compile(r"[0-9][0-9AB][0-9]{3}")
_POSTAL = re.compile(r"[0-9]{5}")


@dataclass(frozen=True)
class Commune:
    insee: str
    nom: str
    codes_postaux: tuple[str, ...]


def livrees() -> tuple[Commune, ...]:
    with (DOSSIER / "communes.csv").open(encoding="utf-8", newline="") as fichier:
        return tuple(
            Commune(ligne["insee"], ligne["nom"], tuple(ligne["codes_postaux"].split()))
            for ligne in csv.DictReader(fichier, delimiter=";")
        )


def _lire(ligne: object) -> Commune:
    if not isinstance(ligne, dict):
        raise SourceInvalide("Une commune est illisible : le format a changé.")
    insee, nom, postaux = (ligne.get(champ) for champ in ("code", "nom", "codesPostaux"))
    if (
        not isinstance(insee, str)
        or not _INSEE.fullmatch(insee)
        or not isinstance(nom, str)
        or not 0 < len(nom.strip()) <= 200
        or not isinstance(postaux, list)
        or not all(isinstance(p, str) and _POSTAL.fullmatch(p) for p in postaux)
    ):
        raise SourceInvalide(f"Commune illisible ({str(insee)[:20]}) : le format a changé.")
    return Commune(insee, nom.strip(), tuple(postaux))


def analyser(contenu: bytes) -> list[Commune]:
    try:
        lignes = json.loads(contenu)
    except ValueError as erreur:
        raise SourceInvalide("La liste des communes est illisible.") from erreur
    if not isinstance(lignes, list) or not lignes:
        raise SourceInvalide("La réponse ne contient aucune commune.")
    lues = [_lire(ligne) for ligne in lignes]
    if len({c.insee for c in lues}) != len(lues):
        raise SourceInvalide("Un code INSEE figure deux fois dans la liste des communes.")
    return lues


def disparues(avant: Iterable[Commune], apres: Iterable[Commune]) -> list[Commune]:
    """Les communes fusionnées, par exemple : une ancienne parcelle peut encore porter leur code."""
    codes = {c.insee for c in apres}
    return [c for c in avant if c.insee not in codes]
