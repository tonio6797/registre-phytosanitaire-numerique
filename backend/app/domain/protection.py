"""Délai de rentrée et distances de sécurité (PRO-7).

Règles de l'arrêté du 4 mai 2017 modifié, articles 3, 12, 14-1 et 14-2, lues le 25 décembre 2026 :
https://aida.ineris.fr/reglementation/arrete-040517-relatif-a-mise-marche-a-lutilisation-produits-phytopharmaceutiques
Seul le plein champ est traité : une vigne n'est pas en milieu fermé.
"""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

# Article 3, II et III.
RENTREE_GENERALE = 6
RENTREE_LA_PLUS_LONGUE = 48
MENTIONS_24 = frozenset({"H315", "H318", "H319"})
MENTIONS_48 = frozenset(
    "H317 H334 H340 H341 H350 H350i H351 H360F H360D H360FD H360Fd H360Df "
    "H361f H361d H361fd H362".split()
)
# E-Phy écrit parfois ces deux mentions sans leur suffixe : elles couvrent celles de la liste.
MENTIONS_48_ABREGEES = frozenset({"H360", "H361"})
# Article 14-1 : 20 mètres des lieux habités pour les traitements des parties aériennes.
MENTIONS_RIVERAINS = frozenset(
    "H300 H310 H330 H331 H334 H340 H350 H350i H360 H360F H360D H360FD H360Fd H360Df "
    "H370 H372".split()
)

# Ce qui peut suivre « 6 heures » sans changer le délai d'une vigne en plein champ.
_CHAMP = r"(?:pour les usages? |après application )?(?:en )?plein champs?"
_ABRI = (
    r"(?:,| et| ou) 8 heures (?:(?:pour les (?:usages|applications)|après application) )?"
    r"(?:en milieu fermé|sous abri)"
)
_SUITE_CONNUE = re.compile(
    rf"(?: {_CHAMP}(?:{_ABRI})?)?"
    r"(?: après traitement)?"
    r"(?: en (?:cohérence|application) (?:avec|de|par) l'arrêté)?"
    r"(?: \(non (?:pertinent|applicable) pour [^()]*(?:semences|plants|bulbes|fruits récoltés)\))?"
    r"(?:\.? - non applicable à la circulation sur les infrastructures linéaires [^.]*)?"
)


@dataclass(frozen=True)
class Rentree:
    # Vide : la phrase de l'autorisation ne se résume pas en un nombre d'heures.
    heures: int | None
    # Phrases de l'autorisation, telles qu'E-Phy les donne.
    texte: str | None
    explication: str


def nettoyer_condition(texte: str) -> str:
    """« Condition: - 48 heures » devient « 48 heures »."""
    propre = " ".join(texte.replace("\u00ad", "").split())
    return re.sub(r"^(Condition\s*:)?\s*(-\s+)?", "", propre)


def lire_heures(texte: str) -> int | None:
    """Nombre d'heures en plein champ. Rien si la phrase n'est pas d'une forme connue."""
    t = texte.lower().replace("arrêté du 4 mai 2017", "arrêté").rstrip(" .")
    # Un délai propre à une culture ou compté en jours demande de lire la phrase.
    if re.search(r"vigne|agrumes|exception|jours?\b", t):
        return None
    if re.fullmatch(r"non (nécessaire|applicable|pertinent)( pour ce type d'application)?", t):
        return 0
    if t.startswith("selon le produit"):
        if minimum := re.search(r"au (?:moins|minimum) ([0-9]+) heures", t):
            return int(minimum[1])
        return None if re.search(r"[0-9]", t) else 0
    if not (debut := re.match(r"([0-9]+) heures\b", t)):
        return None
    # Toute autre clause compte : « ou attendre le séchage complet », « pour les autres usages ».
    if not _SUITE_CONNUE.fullmatch(t[debut.end() :]):
        return None
    return int(debut[1])


def heures_a_garder(texte: str) -> int:
    """Durée prudente pour une phrase qui ne se résume pas : la plus longue qu'elle cite.

    Jamais moins que le plus long délai de l'arrêté. Sert à garder un avertissement affiché, pas à
    annoncer une heure de rentrée.
    """
    citees = re.findall(r"([0-9]+)\s*(heures?|h\b|jours?|j\b)", texte.lower())
    return max(
        [RENTREE_LA_PLUS_LONGUE] + [int(n) * (24 if u.startswith("j") else 1) for n, u in citees]
    )


def _regle(mentions: Collection[str]) -> tuple[int, list[str]]:
    if visees := sorted(set(mentions) & (MENTIONS_48 | MENTIONS_48_ABREGEES)):
        return RENTREE_LA_PLUS_LONGUE, visees
    if visees := sorted(set(mentions) & MENTIONS_24):
        return 24, visees
    return RENTREE_GENERALE, []


def delai_rentree(textes: Sequence[str], mentions: Collection[str]) -> Rentree:
    """L'autorisation d'abord, sans descendre sous le délai qu'imposent les mentions de danger."""
    minimum, visees = _regle(mentions)
    if not textes:
        if visees:
            return Rentree(minimum, None, f"Délai fixé par l'arrêté pour {', '.join(visees)}.")
        return Rentree(
            minimum, None, "Règle générale de l'arrêté : E-Phy n'indique pas de délai propre."
        )
    texte = " ".join(textes)
    lues = [lire_heures(t) for t in textes]
    heures = max(h for h in lues if h is not None) if None not in lues else None
    if heures is None:
        suite = f" L'arrêté impose au moins {minimum} heures pour {', '.join(visees)}."
        return Rentree(
            None, texte, "Délai fixé par l'autorisation du produit." + (suite if visees else "")
        )
    if visees and heures < minimum:
        return Rentree(
            minimum,
            texte,
            f"L'arrêté impose {minimum} heures pour {', '.join(visees)}. "
            "Le texte d'E-Phy est plus court : vérifiez l'étiquette.",
        )
    return Rentree(heures, texte, "Délai fixé par l'autorisation du produit.")


def fin_de_delai(fin: datetime, heures: int) -> datetime:
    """`fin` porte son fuseau. Compté en heures réelles, même au changement d'heure."""
    return (fin.astimezone(UTC) + timedelta(hours=heures)).astimezone(fin.tzinfo)


def vingt_metres_riverains(mentions: Collection[str]) -> bool:
    """Vrai si une mention impose 20 mètres en vigne (article 14-1).

    Faux ne veut pas dire 10 mètres : les perturbateurs endocriniens sont aussi à 20 mètres, et
    E-Phy ne les signale pas.
    """
    return bool(set(mentions) & MENTIONS_RIVERAINS)
