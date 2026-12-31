"""Notice DGAL du 22 septembre 2026, §3.1 : traitements de surfaces (EXP-3).

https://agriculture.gouv.fr/telecharger/156242, consultée le 25 décembre 2026.

La notice fixe les intitulés et les formats, pas l'enveloppe : le tableau à plat est notre choix.
Les traitements lus sont ceux de la base, ou tout objet qui a les mêmes attributs.
"""

import csv
import io
import json
from collections.abc import Iterable
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from app.adapters.tableur import cellule_csv
from app.domain.controles import localisation_rpg

CHAMPS = (
    "idTraitement",
    "idIntervention",
    "siretApplicateur",
    "siretBeneficiaire",
    "nomProduit",
    "numeroAMMProduit",
    "dateIntervention",
    "heureDebut",
    "heureFin",
    "delaiRentree",
    "doseProduitValeur",
    "doseProduitUnite",
    "volumeDeBouillie",
    "uniteBouillie",
    "usageCible",
    "modeApplication",
    "surfaceTraitee",
    "surfaceUnite",
    "numIlot",
    "numParcelle",
    "codeCommuneInsee",
    "coordonneesGps",
    "cultureOepp",
    "codeBbch",
    "modeDeConduite",
    "commentaire",
)
# §4.2 : données complémentaires d'une enquête statistique (EXP-6).
CHAMPS_ENQUETE = (
    "idTraitement",
    "idIntervention",
    "siretBeneficiaire",
    "nomProduit",
    "numeroAMMProduit",
    "dateIntervention",
    "doseProduitValeur",
    "doseProduitUnite",
    "volumeDeBouillie",
    "uniteBouillie",
    "usageCible",
    "surfaceTraitee",
    "surfaceUnite",
    "numIlot",
    "numParcelle",
    "codeCommuneInsee",
    "coordonneesGps",
    "cultureOepp",
    "modeDeConduite",
    "campagne",
    "pacage",
    "surface",
    "partSurfaceTraitee",
    "destinationCulture",
)
# Précision de la culture dans Telepac.
DESTINATIONS = {"001": "raisin de cuve", "002": "raisin de table"}
VIGNE = "VITVI"
HECTARE = 10_000

type Ligne = dict[str, str | Decimal]


def _arrondi(valeur: Decimal, pas: str) -> Decimal:
    return valeur.quantize(Decimal(pas), ROUND_HALF_UP)


def _nombre(valeur: Decimal) -> str:
    texte = format(valeur, "f")
    return texte.rstrip("0").rstrip(".") if "." in texte else texte


def _hectares(m2: int) -> Decimal:
    return _arrondi(Decimal(m2) / HECTARE, "0.01")


def _surface(m2: int) -> tuple[Decimal, str]:
    """Sous un hectare, des m² : deux décimales d'hectare rendraient 40 m² nuls."""
    if m2 < HECTARE:
        return Decimal(m2), "m2"
    return _hectares(m2), "ha"


def _degres(valeur: float) -> str:
    return format(_arrondi(Decimal(str(valeur)), "0.00001"), "f")


def _localisation(t) -> dict[str, str | None]:
    sans_rpg = not localisation_rpg(t.ilot, t.numero, t.insee)
    if sans_rpg and t.latitude is not None and t.longitude is not None:
        return {"coordonneesGps": f"{_degres(t.latitude)} , {_degres(t.longitude)}"}
    # Incomplète, elle part quand même : ce qui est connu ne se perd pas (EXP-5).
    return {
        "numIlot": t.ilot and t.ilot.zfill(4),
        "numParcelle": t.numero and t.numero.zfill(3),
        "codeCommuneInsee": t.insee,
    }


def _commentaire(i) -> str:
    """Remarques de l'utilisateur, et mentions de la rentrée anticipée que la notice y place."""
    parties = [i.commentaire] if i.commentaire else []
    if i.rentree is not None:
        r = i.rentree
        moment = ""
        if r.get("moment"):
            moment = datetime.fromisoformat(r["moment"]).strftime(" le %d/%m/%Y à %H:%M")
        mentions = [f"Rentrée anticipée{moment}"]
        for cle, nom in (("lieu", "Lieu"), ("motif", "Motif"), ("mesures", "Mesures")):
            if r.get(cle):
                mentions.append(f"{nom} : {r[cle]}")
        parties.append(". ".join(m.rstrip(".") for m in mentions) + ".")
    return "\n".join(parties)


def ligne(i, t) -> Ligne:
    """Un traitement, dans l'ordre de la notice. Un champ sans objet ou inconnu est omis."""
    surface, unite_surface = _surface(t.surface_traitee_m2)
    valeurs = {
        "idTraitement": t.id,
        "idIntervention": i.id,
        "siretApplicateur": i.prestataire_siret or i.exploitation_siret,
        "siretBeneficiaire": i.exploitation_siret if i.prestataire_siret else None,
        "nomProduit": t.produit,
        "numeroAMMProduit": t.amm,
        "dateIntervention": i.jour.strftime("%d/%m/%Y"),
        "heureDebut": i.heure_debut,
        "heureFin": i.heure_fin,
        "delaiRentree": i.rentree and i.rentree.get("delai"),
        "doseProduitValeur": _arrondi(t.dose, "0.0001"),
        "doseProduitUnite": t.unite,
        "volumeDeBouillie": None if i.volume is None else _arrondi(i.volume, "0.01"),
        "uniteBouillie": None if i.volume is None else "L/ha",
        "usageCible": t.cible,
        "modeApplication": t.mode,
        "surfaceTraitee": surface,
        "surfaceUnite": unite_surface,
        **_localisation(t),
        "cultureOepp": VIGNE,
        "codeBbch": i.stade,
        "modeDeConduite": "Oui" if t.bio else "Non",
        "commentaire": _commentaire(i),
    }
    return {c: valeurs[c] for c in CHAMPS if valeurs.get(c) not in (None, "")}


def _surfaces(traitee: int, totale: int | None) -> dict[str, str | Decimal | None]:
    """Les deux dans la même unité : `surfaceUnite` est la seule unité que la notice prévoit."""
    if not totale:
        surface, unite = _surface(traitee)
        return {"surfaceTraitee": surface, "surfaceUnite": unite}
    en_m2 = totale < HECTARE or _hectares(traitee) == 0
    return {
        "surfaceTraitee": Decimal(traitee) if en_m2 else _hectares(traitee),
        "surface": Decimal(totale) if en_m2 else _hectares(totale),
        "surfaceUnite": "m2" if en_m2 else "ha",
        "partSurfaceTraitee": _arrondi(Decimal(100 * traitee) / totale, "1"),
    }


def ligne_enquete(i, t, campagne: int) -> Ligne:
    """`modeDeCulture` ne vise que la laitue et la fraise : il est sans objet pour la vigne."""
    valeurs = ligne(i, t) | {
        # Dans une enquête, l'exploitation est toujours nommée, même sans prestataire.
        "siretBeneficiaire": i.exploitation_siret,
        "campagne": Decimal(campagne),
        "pacage": i.pacage,
        "destinationCulture": DESTINATIONS.get(t.precision),
        **_surfaces(t.surface_traitee_m2, t.surface_parcelle_m2),
    }
    return {c: valeurs[c] for c in CHAMPS_ENQUETE if valeurs.get(c) not in (None, "")}


def en_json(lignes: Iterable[Ligne]) -> bytes:
    """Écrit à la main pour garder les `Decimal` : le module `json` exigerait des flottants."""

    def objet(lue: Ligne) -> str:
        champs = (
            f"    {json.dumps(c)}: "
            + (_nombre(v) if isinstance(v, Decimal) else json.dumps(v, ensure_ascii=False))
            for c, v in lue.items()
        )
        return "  {\n" + ",\n".join(champs) + "\n  }"

    objets = ",\n".join(map(objet, lignes))
    return (f"[\n{objets}\n]\n" if objets else "[]\n").encode()


def _cellule(valeur: str | Decimal) -> str:
    return _nombre(valeur) if isinstance(valeur, Decimal) else cellule_csv(valeur)


def en_csv(lignes: Iterable[Ligne]) -> bytes:
    sortie = io.StringIO(newline="")
    ecrivain = csv.writer(sortie, delimiter=";")
    ecrivain.writerow(CHAMPS)
    for lue in lignes:
        ecrivain.writerow([_cellule(lue.get(c, "")) for c in CHAMPS])
    return sortie.getvalue().encode("utf-8-sig")
