"""Campagne viticole : de la fin d'une vendange à la fin de la suivante (IFT-1).

Le guide méthodologique IFT (v3, §2.10) la définit « de la récolte du précédent à la récolte de la
campagne en cours ». Une campagne porte l'année de sa récolte.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta

# Sans date de vendange, la campagne suivante commence au 1er novembre : notre hypothèse.
FIN_PAR_DEFAUT = (10, 31)


def fin(annee: int, vendanges: Mapping[int, date]) -> date:
    """Dernier jour de la campagne."""
    return vendanges.get(annee) or date(annee, *FIN_PAR_DEFAUT)


def bornes(annee: int, vendanges: Mapping[int, date]) -> tuple[date, date]:
    return fin(annee - 1, vendanges) + timedelta(days=1), fin(annee, vendanges)


def campagne_de(jour: date, vendanges: Mapping[int, date]) -> int:
    return jour.year if jour <= fin(jour.year, vendanges) else jour.year + 1


@dataclass(frozen=True)
class Vendanges:
    """Fins de vendange de l'exploitation, et celles propres à certaines parcelles."""

    exploitation: Mapping[int, date] = field(default_factory=dict)
    parcelles: Mapping[int, Mapping[int, date]] = field(default_factory=dict)

    def pour(self, parcelle_id: int) -> Mapping[int, date]:
        """Année par année, la date de la parcelle passe avant celle de l'exploitation."""
        propres = self.parcelles.get(parcelle_id)
        return {**self.exploitation, **propres} if propres else self.exploitation

    def etendue(self, annee: int) -> tuple[date, date]:
        """Du premier au dernier jour de la campagne, toutes parcelles confondues."""
        toutes = [bornes(annee, self.exploitation)]
        toutes += [bornes(annee, self.pour(p)) for p in self.parcelles]
        return min(debut for debut, _ in toutes), max(fin for _, fin in toutes)
