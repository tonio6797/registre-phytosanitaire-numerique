"""Catalogue E-Phy de l'Anses : archive ZIP de fichiers CSV (PRO-1).

Seuls les usages sur vigne et ceux des adjuvants sont gardés.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from app.adapters.source import Convertisseur, SourceInvalide, lignes
from app.domain.produits import decouper_usage
from app.domain.protection import nettoyer_condition
from app.domain.texte import normaliser

TAILLE_MAX = 60_000_000
TAILLE_FICHIER_MAX = 150_000_000
# À augmenter quand la lecture change : le même fichier est alors rechargé.
ANALYSE = 2

PRODUITS = "produits_utf8.csv"
USAGES = "produits_usages_utf8.csv"
PERMIS = "permis_de_commerce_parallele_utf8.csv"
MENTIONS = "produits_phrases_de_risque_utf8.csv"
CONDITIONS = "produits_condition_emploi_utf8.csv"
CULTURES = {"Vigne", "Adjuvants"}
ETATS = {"AUTORISE": True, "RETIRE": False}
PARALLELE = "PCP"

COLONNES_PRODUITS = (
    "type produit",
    "numero AMM",
    "nom produit",
    "seconds noms commerciaux",
    "titulaire",
    "gamme usage",
    "Substances actives",
    "fonctions",
    "Etat d’autorisation",
    "Date de retrait du produit",
)
COLONNES_USAGES = (
    "numero AMM",
    "identifiant usage",
    "etat usage",
    "dose retenue",
    "dose retenue unite",
    "stade cultural min (BBCH)",
    "delai avant recolte jour",
    "delai avant recolte bbch",
    "nombre max d'application",
    "intervalle minimum entre applications (jour)",
    "date fin utilisation",
    "condition emploi",
    "ZNT aquatique (en m)",
    "ZNT arthropodes non cibles (en m)",
    "ZNT plantes non cibles (en m)",
)
COLONNES_PERMIS = (
    "Nom du produit",
    "N° Permis",
    "Etat d’autorisation",
    "Détenteur PCP",
    "N° AMM de référence français",
)

# L'espace final est dans le fichier.
MENTION = "Libellé court phrase de risque "
CATEGORIE, CONDITION = "catégorie de condition d’emploi", "condition d’emploi libelle"
RENTREE = "Délai de rentrée"
# Seules les conditions affichées sont gardées (PRO-7). Étiquetage, stockage et rappel sur les
# résidus ne changent rien à l'application.
CATEGORIES = {
    RENTREE,
    "Protection de l'opérateur",
    "Protection du travailleur",
    "Autres mesures de protection",
    "Conditions d'emploi du matériel utilisé",
    "Utilisation",
    "Résistances",
    "Riverains",
    "Environnement milieu",
    "Environnement faune",
    "Environnement flore",
}


@dataclass(frozen=True)
class Catalogue:
    publie_le: date
    produits: list[dict]
    usages: list[dict]
    conditions: list[dict]
    # Numéros qui ne désignent pas un seul produit : mélanges « 2190686/2161101 ».
    ignores: int


def _ouvrir(archive: zipfile.ZipFile, nom: str) -> Iterator[str]:
    try:
        if archive.getinfo(nom).file_size > TAILLE_FICHIER_MAX:
            raise SourceInvalide(f"Le fichier {nom} est anormalement gros.")
        return io.TextIOWrapper(archive.open(nom), encoding="utf-8-sig", newline="")
    except KeyError:
        raise SourceInvalide(f"Le fichier {nom} manque dans l'archive E-Phy.") from None


def _etat(valeur: str) -> bool:
    try:
        return ETATS[valeur.strip()]
    except KeyError:
        raise SourceInvalide(f"État d'autorisation inconnu : « {valeur} ».") from None


def _bbch(valeur: str | None) -> str | None:
    """E-Phy perd le zéro de tête : « 5 » désigne le stade 05."""
    return valeur.zfill(2) if valeur else None


def _lire_usages(archive: zipfile.ZipFile, lire: Convertisseur) -> list[dict]:
    # Un même usage est parfois répété à l'identique.
    uniques: dict[tuple, dict] = {}
    for ligne in lignes(_ouvrir(archive, USAGES), ";", COLONNES_USAGES):
        libelle = lire.texte(ligne["identifiant usage"]) or ""
        culture, mode, cible = decouper_usage(libelle)
        if culture not in CULTURES:
            continue
        # L'Anses écrit « tade cultural max » dans ce fichier.
        stade_max = ligne.get("stade cultural max (BBCH)") or ligne.get("tade cultural max (BBCH)")
        unite = lire.texte(ligne["dose retenue unite"])
        usage = {
            "amm": ligne["numero AMM"].strip(),
            "libelle": libelle,
            "mode": mode,
            "cible": cible,
            "etat": lire.texte(ligne["etat usage"]) or "",
            "dose": lire.decimal(ligne["dose retenue"]),
            "unite": None if unite == "SANS DOSE" else unite,
            "stade_min": _bbch(lire.texte(ligne["stade cultural min (BBCH)"])),
            "stade_max": _bbch(lire.texte(stade_max)),
            "delai_recolte_jours": lire.entier(ligne["delai avant recolte jour"]),
            "delai_recolte_stade": _bbch(lire.texte(ligne["delai avant recolte bbch"])),
            "applications_max": lire.entier(ligne["nombre max d'application"]),
            "intervalle_jours": lire.entier(ligne["intervalle minimum entre applications (jour)"]),
            "fin_utilisation": lire.date(ligne["date fin utilisation"]),
            "condition": lire.texte(ligne["condition emploi"]),
            "znt_aquatique": lire.entier(ligne["ZNT aquatique (en m)"]),
            "znt_arthropodes": lire.entier(ligne["ZNT arthropodes non cibles (en m)"]),
            "znt_plantes": lire.entier(ligne["ZNT plantes non cibles (en m)"]),
        }
        uniques[tuple(usage.values())] = usage
    return list(uniques.values())


def _resumer(usages: list[dict]) -> dict[str, tuple[str, date | None]]:
    """Par AMM : l'état de l'usage le plus favorable, et la dernière date d'utilisation."""
    resume: dict[str, tuple[str, date | None]] = {}
    for usage in usages:
        etat, fin = resume.get(usage["amm"], ("retire", None))
        if usage["etat"].startswith("Autorisé"):
            etat = "autorise"
        dates = [d for d in (fin, usage["fin_utilisation"]) if d]
        resume[usage["amm"]] = (etat, max(dates, default=None))
    return resume


def _lire_mentions(archive: zipfile.ZipFile) -> dict[str, str]:
    mentions: dict[str, set[str]] = {}
    for ligne in lignes(_ouvrir(archive, MENTIONS), ";", ("numero AMM", MENTION)):
        if re.fullmatch(r"H[0-9]{3}[A-Za-z]{0,2}", mention := (ligne[MENTION] or "").strip()):
            mentions.setdefault(ligne["numero AMM"].strip(), set()).add(mention)
    if not mentions:
        raise SourceInvalide("L'archive E-Phy ne contient aucune mention de danger.")
    return {amm: " ".join(sorted(lues)) for amm, lues in mentions.items()}


def _lire_conditions(archive: zipfile.ZipFile, amms: set[str]) -> list[dict]:
    uniques: dict[tuple, dict] = {}
    colonnes = ("numero AMM", CATEGORIE, CONDITION)
    connues = set()
    for ligne in lignes(_ouvrir(archive, CONDITIONS), ";", colonnes):
        amm, categorie = ligne["numero AMM"].strip(), (ligne[CATEGORIE] or "").strip()
        connues.add(categorie)
        texte = nettoyer_condition(ligne[CONDITION] or "")
        if amm in amms and categorie in CATEGORIES and texte:
            uniques[amm, categorie, texte] = {"amm": amm, "categorie": categorie, "texte": texte}
    # Une catégorie renommée ferait croire qu'aucun produit n'a de délai propre.
    if RENTREE not in connues:
        raise SourceInvalide("L'archive E-Phy ne donne plus de délai de rentrée.")
    return list(uniques.values())


def analyser(contenu: bytes) -> Catalogue:
    try:
        with zipfile.ZipFile(io.BytesIO(contenu)) as archive:
            return _analyser(archive)
    except (zipfile.BadZipFile, UnicodeDecodeError) as erreur:
        raise SourceInvalide("Le fichier reçu n'est pas l'archive E-Phy attendue.") from erreur


def _analyser(archive: zipfile.ZipFile) -> Catalogue:
    lire = Convertisseur()
    usages = _lire_usages(archive, lire)
    mentions = _lire_mentions(archive)
    resume = _resumer(usages)
    produits: dict[str, dict] = {}
    ignores = 0
    for ligne in lignes(_ouvrir(archive, PRODUITS), ";", COLONNES_PRODUITS):
        amm = ligne["numero AMM"].strip()
        if not re.fullmatch(r"[0-9]{7}", amm):
            ignores += 1
            continue
        nom = lire.texte(ligne["nom produit"]) or ""
        noms = [n.strip() for n in ligne["seconds noms commerciaux"].split("|") if n.strip()]
        usage_vigne, fin_utilisation = resume.get(amm, (None, None))
        produits[amm] = {
            "amm": amm,
            "nom": nom,
            "autres_noms": " | ".join(noms) or None,
            "type": ligne["type produit"].strip(),
            "titulaire": lire.texte(ligne["titulaire"]),
            "fonctions": lire.texte(ligne["fonctions"]),
            "substances": lire.texte(ligne["Substances actives"]),
            "amateur": ligne["gamme usage"].startswith("Amateur"),
            "autorise": _etat(ligne["Etat d’autorisation"]),
            "retire_le": lire.date(ligne["Date de retrait du produit"]),
            "amm_reference": None,
            "usage_vigne": usage_vigne,
            "fin_utilisation": fin_utilisation,
            "mentions": mentions.get(amm, ""),
            "recherche": normaliser(" ".join([nom, *noms, amm])),
        }
    for ligne in lignes(_ouvrir(archive, PERMIS), ";", COLONNES_PERMIS):
        amm = ligne["N° Permis"].strip()
        autorise = _etat(ligne["Etat d’autorisation"])
        if not re.fullmatch(r"[0-9]{7}", amm):
            ignores += 1
            continue
        if deja := produits.get(amm):
            # Un permis a une ligne par produit importé.
            deja["autorise"] |= autorise and deja["type"] == PARALLELE
            continue
        reference = ligne["N° AMM de référence français"].strip()
        origine = produits.get(reference, {})
        nom = lire.texte(ligne["Nom du produit"]) or ""
        produits[amm] = {
            "amm": amm,
            "nom": nom,
            "autres_noms": None,
            "type": PARALLELE,
            "titulaire": lire.texte(ligne["Détenteur PCP"]),
            "fonctions": origine.get("fonctions"),
            "substances": origine.get("substances"),
            "amateur": origine.get("amateur", False),
            "autorise": autorise,
            "retire_le": None,
            "amm_reference": reference or None,
            "usage_vigne": origine.get("usage_vigne"),
            "fin_utilisation": origine.get("fin_utilisation"),
            "mentions": origine.get("mentions"),
            "recherche": normaliser(f"{nom} {amm}"),
        }
    usages = [u for u in usages if u["amm"] in produits]
    if not produits or not usages:
        raise SourceInvalide("L'archive E-Phy ne contient aucun produit pour la vigne.")
    lire.verifier(len(usages))
    publie_le = max(date(*fichier.date_time[:3]) for fichier in archive.infolist())
    conditions = _lire_conditions(archive, {u["amm"] for u in usages})
    return Catalogue(publie_le, list(produits.values()), usages, conditions, ignores)
