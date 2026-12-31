"""Téléchargement et lecture des fichiers officiels."""

import csv
import urllib.request
from collections.abc import Iterable, Iterator
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

DELAI = 60


class SourceInvalide(Exception):
    """Fichier inaccessible ou inattendu. Le message est destiné à l'utilisateur."""


def telecharger(adresse: str, taille_max: int) -> bytes:
    requete = urllib.request.Request(  # noqa: S310 (adresse fixée par les réglages)
        adresse, headers={"User-Agent": "registre-phytosanitaire"}
    )
    try:
        with urllib.request.urlopen(requete, timeout=DELAI) as reponse:  # noqa: S310
            contenu = reponse.read(taille_max + 1)
    except OSError as erreur:
        raise SourceInvalide(f"Le téléchargement a échoué : {erreur}") from erreur
    if len(contenu) > taille_max:
        raise SourceInvalide("Le fichier reçu est anormalement gros.")
    return contenu


def lignes(texte: Iterable[str], separateur: str, colonnes: Iterable[str]) -> Iterator[dict]:
    """Lit un CSV et exige les colonnes utiles : un format modifié doit se voir."""
    lecteur = csv.DictReader(texte, delimiter=separateur)
    absentes = set(colonnes) - set(lecteur.fieldnames or [])
    if absentes:
        raise SourceInvalide(f"Colonnes absentes du fichier : {', '.join(sorted(absentes))}.")
    try:
        yield from lecteur
    except (csv.Error, UnicodeDecodeError) as erreur:
        raise SourceInvalide(f"Le fichier est illisible : {erreur}") from erreur


class Convertisseur:
    """Convertit les cellules et compte celles qui sont illisibles, rendues vides."""

    def __init__(self) -> None:
        self.anomalies = 0

    def texte(self, valeur: str | None) -> str | None:
        return " ".join((valeur or "").split()) or None

    def _convertir(self, valeur: str | None, conversion):
        propre = self.texte(valeur)
        if propre is None:
            return None
        try:
            return conversion(propre)
        except ValueError, InvalidOperation:
            self.anomalies += 1
            return None

    def date(self, valeur: str | None) -> date | None:
        return self._convertir(valeur, lambda v: datetime.strptime(v, "%d/%m/%Y").date())

    def entier(self, valeur: str | None) -> int | None:
        # E-Phy écrit certains entiers « 14.0 ».
        return self._convertir(valeur, lambda v: int(v.removesuffix(".0")))

    def decimal(self, valeur: str | None) -> Decimal | None:
        def lire(texte: str) -> Decimal:
            nombre = Decimal(texte)
            if not nombre.is_finite() or nombre < 0:
                raise ValueError(texte)
            return nombre

        return self._convertir(valeur, lire)

    def verifier(self, total: int) -> None:
        """Quelques cellules illisibles passent. Au-delà de 1 %, le format a changé."""
        if self.anomalies * 100 > total:
            raise SourceInvalide(f"{self.anomalies} valeurs illisibles : le format a changé.")
