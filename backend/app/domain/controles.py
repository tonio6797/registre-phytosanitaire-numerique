"""Écarts avec l'autorisation, et complétude pour l'export. Rien ici n'empêche d'enregistrer."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.domain.doses import depasse, ecrire

RETRAIT = "Retrait"


class UsageAutorise(Protocol):
    mode: str | None
    cible: str | None
    etat: str
    dose: Decimal | None
    unite: str | None
    stade_min: str | None
    stade_max: str | None
    delai_recolte_stade: str | None
    fin_utilisation: date | None


@dataclass(frozen=True)
class Application:
    produit: str
    cible: str | None
    mode: str | None
    dose: Decimal
    unite: str


def _jour(jour: date) -> str:
    return jour.strftime("%d/%m/%Y")


def retrait_depasse(
    nom: str, autorise: bool, retire_le: date | None, fin_utilisation: date | None, jour: date
) -> str | None:
    if autorise:
        return None
    if fin_utilisation is not None:
        if jour <= fin_utilisation:
            return None
        return f"{nom} est retiré : il n'était plus utilisable après le {_jour(fin_utilisation)}."
    if retire_le is not None:
        return None if jour < retire_le else f"{nom} est retiré depuis le {_jour(retire_le)}."
    return f"{nom} est retiré. Le catalogue ne donne pas de date."


def _utilisable(usage: UsageAutorise, jour: date) -> bool:
    return usage.etat != RETRAIT or (
        usage.fin_utilisation is not None and jour <= usage.fin_utilisation
    )


def usages_vises(
    application: Application, usages: Sequence[UsageAutorise], jour: date
) -> list[UsageAutorise]:
    """Même cible et même mode, à l'identique. Les usages en cours passent avant les retirés."""
    memes = [
        u for u in usages if (u.cible, u.mode) == (application.cible, application.mode) and u.cible
    ]
    return [u for u in memes if _utilisable(u, jour)] or memes


def applications_max(vises: Sequence[UsageAutorise]) -> int | None:
    """Rien si un des usages possibles n'a pas de limite connue."""
    maximums = [u.applications_max for u in vises if u.applications_max]
    return max(maximums) if maximums and len(maximums) == len(vises) else None


def _bornes(stade: str) -> tuple[int, int] | None:
    """« 65 » : 65 à 65. « Stade 6 » : 60 à 69."""
    if principal := re.fullmatch(r"Stade ([0-9])", stade):
        debut = int(principal[1]) * 10
        return debut, debut + 9
    return (int(stade), int(stade)) if re.fullmatch(r"[0-9]{2}", stade) else None


def _hors_stade(usage: UsageAutorise, stade: str) -> str | None:
    lu = _bornes(stade)
    debut = _bornes(usage.stade_min or "")
    fins = [b for s in (usage.stade_max, usage.delai_recolte_stade) if (b := _bornes(s or ""))]
    if lu is None:
        return None
    if debut and lu[1] < debut[0]:
        return f"au plus tôt au stade {usage.stade_min}"
    if fins and lu[0] > min(f[1] for f in fins):
        return f"au plus tard au stade {min(f[1] for f in fins):02d}"
    return None


def ecarts_usage(
    application: Application,
    usages: Sequence[UsageAutorise],
    jour: date,
    stade: str | None,
    volume: Decimal | None,
) -> list[str]:
    a = application
    if not a.cible or not usages:
        return []
    vises = usages_vises(a, usages, jour)
    if not vises:
        return [
            f"{a.produit} : le catalogue n'a pas d'usage « {a.cible} » identique. "
            "Dose et stade n'ont pas été comparés."
        ]
    ecarts = []
    if not any(_utilisable(u, jour) for u in vises):
        fins = [u.fin_utilisation for u in vises if u.fin_utilisation]
        suite = f" : il n'était plus utilisable après le {_jour(max(fins))}" if fins else ""
        ecarts.append(f"{a.produit} : l'usage « {a.cible} » est retiré{suite}.")

    doses = [(u.dose, u.unite) for u in vises if u.dose is not None and u.unite]
    comparees = [depasse(a.dose, a.unite, dose, unite, volume) for dose, unite in doses]
    # Plusieurs doses pour le même usage (âge de la vigne…) : la plus haute fait foi.
    if doses and all(c is True for c in comparees):
        limites = " ou ".join(dict.fromkeys(f"{ecrire(d)} {u}" for d, u in doses))
        ecarts.append(
            f"{a.produit} : {ecrire(a.dose)} {a.unite} dépasse la dose autorisée de {limites}. "
            "Vous pouvez enregistrer si c'est la dose appliquée."
        )
    elif doses and not any(c is False for c in comparees):
        limites = " ou ".join(dict.fromkeys(f"{ecrire(d)} {u}" for d, u in doses))
        ecarts.append(
            f"{a.produit} : la dose autorisée est de {limites}. "
            f"Elle ne se compare pas directement à {ecrire(a.dose)} {a.unite}."
        )

    if stade:
        hors = [_hors_stade(u, stade) for u in vises]
        if all(hors):
            ecarts.append(f"{a.produit} : cet usage est prévu {hors[0]}.")
    return ecarts


def localisation_rpg(ilot: str | None, numero: str | None, insee: str | None) -> bool:
    """La référence au RPG n'est utilisable qu'entière."""
    return bool(ilot and numero and insee)


def localisable(
    ilot: str | None,
    numero: str | None,
    insee: str | None,
    longitude: float | None,
    latitude: float | None,
) -> bool:
    return localisation_rpg(ilot, numero, insee) or None not in (longitude, latitude)


def manques(
    *,
    amm: str | None,
    cible: str | None,
    ilot: str | None,
    numero: str | None,
    insee: str | None,
    longitude: float | None,
    latitude: float | None,
) -> list[str]:
    """Ce qui manque à un traitement pour l'export. La même liste sert à l'écran et au fichier."""
    absents = []
    if not amm:
        absents.append("numéro d'AMM")
    if not cible:
        absents.append("cible")
    if not localisable(ilot, numero, insee, longitude, latitude):
        absents.append("localisation de la parcelle")
    return absents


def manques_rentree(rentree: dict[str, str]) -> list[str]:
    noms = {
        "delai": "délai",
        "moment": "moment",
        "lieu": "lieu",
        "motif": "motif",
        "mesures": "mesures de protection",
    }
    return [f"{nom} de la rentrée anticipée" for cle, nom in noms.items() if not rentree.get(cle)]
