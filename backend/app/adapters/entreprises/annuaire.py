"""Recherche dans l'annuaire public des entreprises (ADM-5).

https://recherche-entreprises.api.gouv.fr : sans clé, 7 requêtes par seconde au plus.
Seul le texte saisi par l'utilisateur est envoyé.
"""

import json
import re
import threading
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

from app.domain.identifiants import (
    IdentifiantInvalide,
    normaliser_naf,
    normaliser_siret,
    numero_tva,
)

ADRESSE = "https://recherche-entreprises.api.gouv.fr/search"
DELAI = 5
TAILLE_MAX = 2_000_000
LONGUEUR_MIN, LONGUEUR_MAX = 3, 120
NOMBRE_MAX = 8
# Cinq appels par seconde pour toute l'instance : l'API compte par adresse IP, pas par personne.
ESPACEMENT = 0.2
ATTENTE_MAX = 3


class AnnuaireIndisponible(Exception):
    pass


@dataclass(frozen=True)
class Proposition:
    siret: str
    nom: str
    enseigne: str | None
    adresse: str | None
    code_postal: str | None
    commune: str | None
    # Rempli seulement si le siège est ailleurs.
    siege: str | None
    forme_juridique: str | None
    code_naf: str | None
    # Calculé d'après le SIREN : l'annuaire ne dit pas si l'entreprise est assujettie.
    numero_tva: str
    ouvert: bool


# Catégories juridiques de l'Insee, vérifiées sur l'API le 24 décembre 2026.
# Les autres codes laissent le champ vide, à remplir à la main.
FORMES = {
    "1000": "Entrepreneur individuel",
    "5202": "SNC",
    "5499": "SARL",
    "5710": "SAS",
    "6316": "CUMA",
    "6317": "Société coopérative agricole",
    "6533": "GAEC",
    "6534": "GFA",
    "6540": "SCI",
    "6597": "SCEA",
    "6598": "EARL",
}


class _File:
    """Donne à chaque appel son heure de départ, sans garder le verrou pendant l'attente."""

    def __init__(self) -> None:
        self._verrou = threading.Lock()
        self._prochain = 0.0

    def attendre(self) -> None:
        with self._verrou:
            maintenant = time.monotonic()
            depart = max(maintenant, self._prochain)
            if depart - maintenant > ATTENTE_MAX:
                raise AnnuaireIndisponible
            self._prochain = depart + ESPACEMENT
        time.sleep(depart - maintenant)


_file = _File()


def _telecharger(texte: str) -> dict:
    _file.attendre()
    parametres = urllib.parse.urlencode(
        {
            "q": texte,
            "per_page": NOMBRE_MAX,
            "minimal": "true",
            "include": "siege,matching_etablissements",
            "limite_matching_etablissements": 5,
        }
    )
    requete = urllib.request.Request(  # noqa: S310 (adresse fixe en https)
        f"{ADRESSE}?{parametres}",
        headers={"User-Agent": "registre-phytosanitaire", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(requete, timeout=DELAI) as reponse:  # noqa: S310
            return json.loads(reponse.read(TAILLE_MAX))
    except (OSError, ValueError) as erreur:
        # OSError couvre les refus HTTP, les coupures et les délais dépassés.
        raise AnnuaireIndisponible from erreur


def _public(valeur: str | None) -> str | None:
    """Écarte les mentions « [NON-DIFFUSIBLE] » qui remplacent une donnée protégée."""
    if not valeur or "[" in valeur:
        return None
    return " ".join(valeur.split()) or None


def _adresse(etablissement: dict) -> tuple[str | None, str | None, str | None]:
    """Sépare la voie du code postal et de la commune, que l'annuaire donne d'un bloc."""
    bloc = _public(etablissement.get("adresse"))
    code_postal = _public(etablissement.get("code_postal"))
    commune = _public(etablissement.get("libelle_commune"))
    if bloc and code_postal and code_postal in bloc:
        # Le dernier code postal du bloc : un numéro de voie peut lui ressembler.
        bloc = bloc[: bloc.rindex(code_postal)].strip() or None
    return bloc, code_postal, commune


def _naf(entreprise: dict, etablissement: dict) -> str | None:
    """Le code de la NAF 2025, seul valable à partir du 1er janvier 2027."""
    for source in (etablissement, entreprise):
        try:
            return normaliser_naf(source.get("activite_principale_naf25") or "")
        except IdentifiantInvalide:
            continue
    return None


def _propositions(reponse: dict) -> list[Proposition]:
    trouvees: dict[str, Proposition] = {}
    for entreprise in reponse.get("results", []):
        nom = _public(entreprise.get("nom_complet")) or ""
        # Les établissements qui répondent à la recherche d'abord, le siège ensuite.
        siege = entreprise.get("siege") or {}
        etablissements = [
            *(entreprise.get("matching_etablissements") or []),
            siege,
        ]
        for etablissement in etablissements:
            try:
                siret = normaliser_siret(etablissement.get("siret") or "")
            except IdentifiantInvalide:
                continue
            enseignes = [e for e in etablissement.get("liste_enseignes") or [] if _public(e)]
            adresse, code_postal, commune = _adresse(etablissement)
            trouvees.setdefault(
                siret,
                Proposition(
                    siret=siret,
                    nom=nom,
                    enseigne=_public(enseignes[0]) if enseignes else None,
                    adresse=adresse,
                    code_postal=code_postal,
                    commune=commune,
                    siege=None if siret == siege.get("siret") else _public(siege.get("adresse")),
                    forme_juridique=FORMES.get(entreprise.get("nature_juridique") or ""),
                    code_naf=_naf(entreprise, etablissement),
                    numero_tva=numero_tva(siret[:9]),
                    ouvert=etablissement.get("etat_administratif") == "A",
                ),
            )
    return list(trouvees.values())


def rechercher(texte: str) -> list[Proposition]:
    texte = " ".join(texte.split())[:LONGUEUR_MAX]
    compact = re.sub(r"[\s.-]", "", texte)
    if re.fullmatch(r"[0-9]+", compact):
        # Un numéro incomplet ferait remonter des adresses au hasard.
        if len(compact) not in (9, 14):
            return []
        texte = compact
    if len(texte) < LONGUEUR_MIN:
        return []
    trouvees = _propositions(_telecharger(texte))
    if texte == compact and len(compact) == 14:
        # Fermé ou non, c'est l'établissement demandé.
        return [p for p in trouvees if p.siret == compact]
    return [p for p in trouvees if p.ouvert][:NOMBRE_MAX]
