"""Rapprochement d'un parcellaire importé avec les parcelles déjà connues (PAR-2, PAR-6)."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from app.domain.geometrie import Contour, Point, contient, part_commune

# Recouvrement réciproque à partir duquel c'est la même parcelle, même renumérotée.
MEME_PARCELLE = 0.8
# Le même numéro confirme un contour retouché.
MEME_NUMERO = 0.5
# En dessous, deux voisines dont les contours se chevauchent à peine.
A_VERIFIER = 0.2

CULTURES_VIGNE = {
    ("VRC", "001"): "Raisin de cuve",
    ("VRC", "002"): "Raisin de table",
    ("VRC", "003"): "Vigne sans production",
}


def est_vigne(code: str | None) -> bool:
    return code == "VRC"


def libelle_culture(code: str | None, precision: str | None) -> str:
    return CULTURES_VIGNE.get((code or "", precision or ""), "Vigne")


class Statut(StrEnum):
    NOUVELLE = "nouvelle"
    CONNUE = "connue"
    DOUTE = "doute"


@dataclass(frozen=True)
class Connue:
    id: int
    # Vide pour une parcelle hors RPG.
    reference: tuple[str, str] | None
    contour: Contour | None
    point: Point | None


@dataclass(frozen=True)
class Recue:
    reference: tuple[str, str]
    contour: Contour | None


@dataclass(frozen=True)
class Rapprochement:
    statut: Statut
    parcelle_id: int | None = None
    # Pour un doute, de la plus à la moins vraisemblable.
    candidates: tuple[int, ...] = ()


def rapprocher(recues: Sequence[Recue], connues: Sequence[Connue]) -> list[Rapprochement]:
    """Associe ce qui est certain. Le reste est soumis à l'utilisateur."""
    # Pour chaque couple : recouvrement réciproque, et plus grande des deux parts.
    communs: dict[tuple[int, int], tuple[float, float]] = {}
    for i, recue in enumerate(recues):
        for j, connue in enumerate(connues):
            if recue.contour and connue.contour:
                parts = (
                    part_commune(recue.contour, connue.contour),
                    part_commune(connue.contour, recue.contour),
                )
                communs[i, j] = min(parts), max(parts)
            elif recue.contour and connue.point and contient(recue.contour, connue.point):
                # Parcelle placée à la main, déclarée depuis : probable, pas certain.
                communs[i, j] = 0.0, 1.0

    def meme_numero(i: int, j: int) -> bool:
        return recues[i].reference == connues[j].reference

    associees: dict[int, int] = {}

    def associer(couples: list[tuple[int, int]]) -> None:
        for i, j in couples:
            if i not in associees and j not in associees.values():
                associees[i] = j

    par_recouvrement = sorted(communs, key=lambda c: (-communs[c][0], not meme_numero(*c)))
    associer([c for c in par_recouvrement if communs[c][0] >= MEME_PARCELLE])
    associer([c for c in par_recouvrement if communs[c][0] >= MEME_NUMERO and meme_numero(*c)])
    associer(
        [
            (i, j)
            for i, recue in enumerate(recues)
            for j, connue in enumerate(connues)
            # Sans contour à comparer, le numéro est le seul indice.
            if meme_numero(i, j) and not (recue.contour and connue.contour)
        ]
    )

    resultats = []
    for i in range(len(recues)):
        if i in associees:
            resultats.append(Rapprochement(Statut.CONNUE, connues[associees[i]].id))
            continue
        candidates = [
            j
            for j in range(len(connues))
            if j not in associees.values()
            and (meme_numero(i, j) or communs.get((i, j), (0, 0))[1] >= A_VERIFIER)
        ]
        candidates.sort(key=lambda j: (-communs.get((i, j), (0, 0))[1], not meme_numero(i, j)))
        if candidates:
            ids = tuple(connues[j].id for j in candidates)
            resultats.append(Rapprochement(Statut.DOUTE, candidates=ids))
        else:
            resultats.append(Rapprochement(Statut.NOUVELLE))
    return resultats
