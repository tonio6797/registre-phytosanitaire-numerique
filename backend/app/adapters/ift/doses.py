"""Doses de référence IFT de la vigne, publiées par le ministère (IFT-1)."""

import io
import json

from app.adapters.source import Convertisseur, SourceInvalide, lignes

VIGNE_GROUPE, VIGNE = "GCU4", "1194"
TAILLE_MAX = 10_000_000
ANALYSE = 1

UNITES = {
    "U0": None,
    "U1": "kg/ha",
    "U2": "kg/hL",
    "U3": "L/ha",
    "U4": "L/hL",
    "U5": "unité/ha",
    "U8": "unité/hL",
}
SEGMENTS = {
    "S1": "semences",
    "S3": "herbicides",
    "S4": "insecticides",
    "S5": "fongicides",
    "S6": "autres",
}
COLONNES = (
    "ID_campagne",
    "Code_AMM",
    "Biocontrole",
    "Type_dose",
    "Id_culture",
    "Id_cible",
    "Cible",
    "Id_Segment",
    "Dose_ref",
    "Id_unite_dose_ref",
)


def lire_campagnes(contenu: bytes) -> list[str]:
    """Identifiants des campagnes, de la plus récente à la plus ancienne."""
    try:
        campagnes = [c["idMetier"] for c in json.loads(contenu)]
    except (ValueError, KeyError, TypeError) as erreur:
        raise SourceInvalide("La liste des campagnes IFT est illisible.") from erreur
    if not campagnes or not all(isinstance(c, str) and c.isdecimal() for c in campagnes):
        raise SourceInvalide("La liste des campagnes IFT est inattendue.")
    return sorted(campagnes, reverse=True)


def _traduire(table: dict, code: str, quoi: str):
    if code not in table:
        raise SourceInvalide(f"{quoi} inconnu dans les doses IFT : « {code} ».")
    return table[code]


def analyser(contenu: bytes, campagne: str) -> list[dict]:
    try:
        texte = contenu.decode("utf-8-sig")
    except UnicodeDecodeError as erreur:
        raise SourceInvalide("Le fichier des doses IFT est illisible.") from erreur
    lire = Convertisseur()
    doses = []
    for ligne in lignes(io.StringIO(texte, newline=""), "\t", COLONNES):
        if (ligne["ID_campagne"], ligne["Id_culture"]) != (campagne, VIGNE):
            raise SourceInvalide("Le fichier reçu ne porte pas sur la vigne et la campagne.")
        doses.append(
            {
                "campagne": campagne,
                "amm": ligne["Code_AMM"].strip(),
                "type_dose": ligne["Type_dose"].strip(),
                "cible_id": lire.texte(ligne["Id_cible"]),
                "cible": lire.texte(ligne["Cible"]),
                "dose": lire.decimal(ligne["Dose_ref"]),
                "unite": _traduire(UNITES, ligne["Id_unite_dose_ref"], "Unité"),
                "segment": _traduire(SEGMENTS, ligne["Id_Segment"], "Segment"),
                "biocontrole": ligne["Biocontrole"] == "1",
            }
        )
    if not doses:
        raise SourceInvalide("Le fichier des doses IFT est vide.")
    lire.verifier(len(doses))
    return doses
