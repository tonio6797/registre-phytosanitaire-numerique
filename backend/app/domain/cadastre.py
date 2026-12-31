"""À quelle parcelle culturale appartient une parcelle cadastrale ? (PAR-15)

Le plan cadastral et la déclaration PAC ne sont pas dessinés à la même précision, et une parcelle
cadastrale peut n'être plantée qu'en partie. Le résultat est donc une proposition.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from app.domain.geometrie import Contour, aire_m2, part_commune

# En dessous, deux contours voisins qui se chevauchent à peine.
MINIMUM = 0.2
# À partir d'ici, et sans deuxième parcelle au-dessus du minimum, la proposition est nette.
NETTE = 0.7


@dataclass(frozen=True)
class Proposition:
    parcelle_id: int
    # Part de la surface plantée qui tient dans la parcelle, de 0 à 1.
    part: float
    a_verifier: bool


def _commun_m2(a: Contour, b: Contour) -> float:
    """Le plus petit des deux est échantillonné : c'est le plus précis."""
    petit, grand = sorted((a, b), key=aire_m2)
    return part_commune(petit, grand) * aire_m2(petit)


def proposer(
    cadastrale: Contour, plantee_m2: int | None, parcelles: Mapping[int, Contour]
) -> Proposition | None:
    """La parcelle la plus recouverte, si elle l'est assez."""
    attendue = min(aire_m2(cadastrale), plantee_m2 or float("inf"))
    if attendue <= 0:
        return None
    parts = sorted(
        ((min(1.0, _commun_m2(cadastrale, c) / attendue), -id) for id, c in parcelles.items()),
        reverse=True,
    )
    if not parts or parts[0][0] < MINIMUM:
        return None
    part, id = parts[0]
    seconde = parts[1][0] if len(parts) > 1 else 0.0
    return Proposition(-id, part, part < NETTE or seconde >= MINIMUM)
