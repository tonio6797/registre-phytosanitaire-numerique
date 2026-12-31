"""Parcellaire planté du casier viticole, en CSV (PAR-14).

Le service « Fiche de compte » des douanes le fournit. Ses colonnes ont été relevées sur un export
du 25 décembre 2026, mais ne sont décrites nulle part. Elles sont donc proposées d'après leur nom,
montrées avec des exemples, puis confirmées par l'utilisateur.
"""

import csv
import io
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.adapters.source import SourceInvalide
from app.domain.texte import normaliser

LIGNES_MAX = 20_000
LONGUEUR_MAX = 100
# Nombre de mètres carrés dans une unité. Une centiare vaut un mètre carré.
UNITES = {"ha": 10_000, "a": 100, "ca": 1}
SURFACE_MAX_M2 = 99_999_900

# Mots ignorés dans les en-têtes : « Libellé de la commune » se lit « libelle commune ».
OUTILS = {"de", "du", "des", "la", "le", "les", "l", "d"}
# Pour chaque donnée, des mots à trouver dans l'en-tête, du plus sûr au moins sûr.
RECHERCHES: dict[str, tuple[str, ...]] = {
    "cepage": ("libelle cepage", "nom cepage", "cepage"),
    "surface": (
        "superficie plantee",
        "surface plantee",
        "superficie plantation",
        "superficie",
        "surface",
        "contenance",
    ),
    "commune": ("nom commune", "libelle commune", "commune", "insee"),
    "section": ("section",),
    "numero": (
        "reference cadastrale",
        "numero parcelle",
        "n parcelle",
        "parcelle",
    ),
    "lieu_dit": ("lieu dit", "lieudit"),
    "ordre": ("numero ordre", "n ordre"),
    "annee": ("campagne plantation", "annee plantation", "date plantation", "plantation"),
}
# Référence complète des douanes : département et commune, préfixe, section, numéro. Les blancs, qui
# comblent un préfixe absent, sont déjà réduits à un seul.
REFERENCE = re.compile(r"([0-9][0-9AB])([0-9])([0-9]{3}) ?([0-9]{3})? ?([0-9A-Z]{1,2})([0-9]{4})")
# Campagne inconnue des douanes.
ANNEE_INCONNUE = re.compile(r"9999(\D+9999)?")
EXCLUS = ("porte greffe", "ecart", "densite", "autorisation", "nombre")


@dataclass(frozen=True)
class Colonne:
    nom: str
    exemples: list[str]


@dataclass(frozen=True)
class Tableau:
    colonnes: list[Colonne]
    lignes: list[list[str]]


@dataclass(frozen=True)
class Lecture:
    plantations: list[dict]
    # Lignes sans cépage : totaux, titres, lignes vides.
    sans_cepage: int = 0
    surfaces_illisibles: list[str] = field(default_factory=list)


def _decoder(contenu: bytes) -> str:
    if contenu.startswith((b"PK", b"\xd0\xcf")):
        raise SourceInvalide(
            "Ce fichier est un classeur Excel. Prenez le fichier .csv téléchargé sur le site des "
            "douanes, ou enregistrez ce classeur au format CSV."
        )
    if b"\0" in contenu:
        raise SourceInvalide("Ce fichier n'est pas un tableau CSV.")
    try:
        return contenu.decode("utf-8-sig")
    except UnicodeDecodeError:
        return contenu.decode("cp1252", errors="replace")


def _remplies(ligne: list[str]) -> int:
    return sum(bool(c) for c in ligne)


def lire_tableau(contenu: bytes) -> Tableau:
    texte = _decoder(contenu)

    def decouper(separateur: str) -> list[list[str]]:
        try:
            lecteur = csv.reader(io.StringIO(texte, newline=""), delimiter=separateur)
            lignes = [[" ".join(c.split()) for c in ligne] for ligne in lecteur]
        except csv.Error as erreur:
            raise SourceInvalide(f"Le fichier est illisible : {erreur}") from erreur
        return [ligne for ligne in lignes if any(ligne)]

    # Le bon séparateur est celui qui donne le tableau le plus large.
    essais = [decouper(s) for s in (";", "\t", ",")]
    lignes = max(essais, key=lambda e: max((_remplies(x) for x in e[:30]), default=0))
    largeur = max((_remplies(x) for x in lignes[:30]), default=0)
    if largeur < 2:
        raise SourceInvalide(
            "Ce fichier n'est pas un tableau CSV. Sur le site des douanes, téléchargez le "
            "parcellaire planté depuis la « Fiche de compte »."
        )
    if len(lignes) > LIGNES_MAX:
        raise SourceInvalide("Ce fichier compte trop de lignes pour un parcellaire.")
    # Des lignes de titre peuvent précéder l'en-tête, première ligne remplie sur toute la largeur.
    debut = next(i for i, x in enumerate(lignes[:30]) if _remplies(x) == largeur)
    entete, corps = lignes[debut], lignes[debut + 1 :]
    if not corps:
        raise SourceInvalide("Ce fichier ne contient aucune parcelle.")
    corps = [ligne + [""] * (len(entete) - len(ligne)) for ligne in corps]
    colonnes = []
    for i, nom in enumerate(entete):
        exemples = list(dict.fromkeys(x[i] for x in corps if x[i]))[:3]
        colonnes.append(
            Colonne(nom[:LONGUEUR_MAX] or f"Colonne {i + 1}", [e[:LONGUEUR_MAX] for e in exemples])
        )
    return Tableau(colonnes, corps)


def proposer_colonnes(tableau: Tableau) -> dict[str, int | None]:
    """Une simple proposition, montrée avant tout import."""
    noms = [
        " ".join(m for m in normaliser(c.nom).split() if m not in OUTILS) for c in tableau.colonnes
    ]
    prises: set[int] = set()
    choix: dict[str, int | None] = {}
    for champ, recherches in RECHERCHES.items():
        trouvee = next(
            (
                i
                for mots in recherches
                for i, nom in enumerate(noms)
                if i not in prises
                and f" {mots} " in f" {nom} "
                and tableau.colonnes[i].exemples
                and not any(x in nom for x in EXCLUS)
            ),
            None,
        )
        choix[champ] = trouvee
        if trouvee is not None:
            prises.add(trouvee)
    return choix


def proposer_unite(tableau: Tableau, colonne: int | None) -> str:
    if colonne is None:
        return "ha"
    mots = normaliser(tableau.colonnes[colonne].nom).split()
    for unite, noms in {
        "ha": {"ha", "hectare", "hectares"},
        "a": {"a", "are", "ares"},
        "ca": {"ca", "centiare", "centiares", "m2"},
    }.items():
        if noms & set(mots):
            return unite
    decimales = any(re.search(r"[.,][0-9]", ligne[colonne]) for ligne in tableau.lignes)
    return "ha" if decimales else "ca"


def lire_surface(valeur: str, unite: str) -> int | None:
    """En mètres carrés. « 12 a 34 ca » se lit quelle que soit l'unité choisie."""
    propre = re.sub(r"\s", "", valeur.lower()).replace(",", ".")
    composee = re.fullmatch(r"(?:([0-9]+)ha)?(?:([0-9]+)a)?(?:([0-9]+)ca)?", propre)
    if propre and composee:
        total = sum(
            int(n) * m for n, m in zip(composee.groups(), UNITES.values(), strict=True) if n
        )
    elif re.fullmatch(r"[0-9]+(\.[0-9]+)?", propre):
        total = int((Decimal(propre) * UNITES[unite]).quantize(Decimal(1), ROUND_HALF_UP))
    else:
        return None
    return total if 1 <= total <= SURFACE_MAX_M2 else None


def decouper_reference(reference: str) -> tuple[str | None, str | None, str]:
    """« 210054 0A0012 » donne 21054, 0A et 0012. Une autre forme reste entière."""
    lue = REFERENCE.fullmatch(reference.upper())
    if not lue:
        return None, None, reference
    departement, zero, commune, prefixe, section, numero = lue.groups()
    # Outre-mer, la forme du code n'a pas été vue : ne pas la deviner.
    insee = departement + commune if zero == "0" else None
    return insee, (f"{prefixe} {section}" if prefixe and prefixe != "000" else section), numero


def lire_plantations(tableau: Tableau, colonnes: Mapping[str, int | None], unite: str) -> Lecture:
    plantations, sans_cepage, illisibles = [], 0, []
    for ligne in tableau.lignes:
        valeurs = {
            champ: ligne[i][:LONGUEUR_MAX] or None
            if (i := colonnes.get(champ)) is not None
            else None
            for champ in RECHERCHES
        }
        if not valeurs["cepage"]:
            sans_cepage += 1
            continue
        if valeurs["numero"] and not valeurs["section"]:
            valeurs["insee"], valeurs["section"], valeurs["numero"] = decouper_reference(
                valeurs["numero"]
            )
        if valeurs["annee"] and ANNEE_INCONNUE.fullmatch(valeurs["annee"]):
            valeurs["annee"] = None
        if not valeurs.get("insee"):
            seul = re.fullmatch(r"[0-9][0-9AB][0-9]{3}", valeurs["commune"] or "")
            valeurs["insee"] = seul[0] if seul else None
        surface = valeurs.pop("surface")
        valeurs["surface_m2"] = lire_surface(surface, unite) if surface else None
        if surface and valeurs["surface_m2"] is None:
            illisibles.append(surface)
        plantations.append(valeurs)
    return Lecture(plantations, sans_cepage, illisibles)
