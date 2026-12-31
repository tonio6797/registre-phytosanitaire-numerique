"""Comparaison de noms : accents, casse et ponctuation ne comptent pas."""

import re
import unicodedata


def normaliser(texte: str) -> str:
    sans_ligature = texte.lower().replace("œ", "oe").replace("æ", "ae")
    decompose = unicodedata.normalize("NFKD", sans_ligature)
    sans_accent = "".join(c for c in decompose if not unicodedata.combining(c))
    return " ".join(re.findall(r"[a-z0-9]+", sans_accent))


_ABREGES = {"st": "saint", "ste": "sainte"}


def mots_de_commune(texte: str) -> list[str]:
    return [_ABREGES.get(mot, mot) for mot in normaliser(texte).split()]


def _paires(mot: str) -> set[str]:
    borde = f" {mot}"
    return {borde[i : i + 2] for i in range(len(borde) - 1)}


def ressemblance(saisi: str, mot: str) -> float:
    """De 0 à 1. Le mot est coupé à la longueur saisie : la frappe peut être en cours."""
    a, b = _paires(saisi), _paires(mot[: len(saisi) + 1])
    return 2 * len(a & b) / (len(a) + len(b))
