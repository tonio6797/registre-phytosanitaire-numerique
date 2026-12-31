"""Cultures OEPP et stades BBCH de la DGAL, convertis en CSV dans `app/referentiels/`."""

import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path

DOSSIER = Path(__file__).parents[1] / "referentiels"


@dataclass(frozen=True)
class Culture:
    code_dgal: str
    nom: str
    code_oepp: str
    non_agricole: str
    reference_bbch: str


@dataclass(frozen=True)
class Stade:
    # Deux chiffres, ou « Stade 6 » pour un stade principal.
    code: str
    libelle: str


def _lire(nom: str) -> list[dict]:
    with (DOSSIER / nom).open(encoding="utf-8", newline="") as fichier:
        return list(csv.DictReader(fichier, delimiter=";"))


@cache
def cultures() -> tuple[Culture, ...]:
    return tuple(Culture(**ligne) for ligne in _lire("cultures.csv"))


@cache
def stades_vigne() -> tuple[Stade, ...]:
    return tuple(Stade(**ligne) for ligne in _lire("stades_vigne.csv"))
