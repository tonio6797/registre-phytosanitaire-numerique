"""Contrôle des identifiants administratifs. Ils restent toujours du texte."""

import re

SIREN_LA_POSTE = "356000000"


class IdentifiantInvalide(ValueError):
    """Le message est destiné à l'utilisateur."""


def _chiffres(valeur: str, nom: str, longueur: int) -> str:
    compact = re.sub(r"[\s.\u00a0\u202f-]", "", valeur)
    if not re.fullmatch(r"[0-9]*", compact):
        raise IdentifiantInvalide(f"Le {nom} ne contient que des chiffres.")
    ecart = longueur - len(compact)
    if ecart > 0:
        raise IdentifiantInvalide(f"Le {nom} compte {longueur} chiffres. Il en manque {ecart}.")
    if ecart < 0:
        raise IdentifiantInvalide(
            f"Le {nom} compte {longueur} chiffres. Il y en a {-ecart} de trop."
        )
    return compact


def _somme_luhn(chiffres: str) -> int:
    total = 0
    for rang, caractere in enumerate(reversed(chiffres)):
        valeur = int(caractere) * (2 if rang % 2 else 1)
        total += valeur - 9 if valeur > 9 else valeur
    return total


def normaliser_siret(valeur: str) -> str:
    """Rend les 14 chiffres du SIRET, ou explique ce qui ne va pas."""
    siret = _chiffres(valeur, "SIRET", 14)
    valide = _somme_luhn(siret) % 10 == 0
    # Les établissements de La Poste suivent une règle propre : somme multiple de 5.
    if not valide and siret.startswith(SIREN_LA_POSTE):
        valide = sum(map(int, siret)) % 5 == 0
    if not valide or siret == "0" * 14:
        raise IdentifiantInvalide(
            "Ce SIRET n'existe pas : un chiffre est sans doute erroné. Vérifiez-le sur un document "
            "officiel."
        )
    return siret


def normaliser_pacage(valeur: str) -> str:
    return _chiffres(valeur, "numéro PACAGE", 9)


def numero_tva(siren: str) -> str:
    """Numéro de TVA français déduit du SIREN. Il ne prouve pas que l'entreprise est assujettie."""
    return f"FR{(12 + 3 * (int(siren) % 97)) % 97:02d}{siren}"


def normaliser_tva(valeur: str, siret: str) -> str:
    numero = re.sub(r"[\s.\u00a0\u202f-]", "", valeur).upper()
    if not re.fullmatch(r"FR[0-9A-Z]{2}[0-9]{9}", numero):
        raise IdentifiantInvalide("Le numéro de TVA s'écrit FR, 2 caractères, puis 9 chiffres.")
    if numero[4:] != siret[:9]:
        raise IdentifiantInvalide("Ce numéro de TVA ne correspond pas au SIRET.")
    if numero[2:4].isdecimal() and numero != numero_tva(siret[:9]):
        raise IdentifiantInvalide("La clé de ce numéro de TVA est fausse : vérifiez les chiffres.")
    return numero


def normaliser_code_postal(valeur: str) -> str:
    return _chiffres(valeur, "code postal", 5)


def normaliser_naf(valeur: str) -> str:
    compact = re.sub(r"[\s.]", "", valeur).upper()
    if not re.fullmatch(r"[0-9]{4}[A-Z]", compact):
        raise IdentifiantInvalide("Le code NAF compte 4 chiffres et une lettre, comme 01.21Y.")
    return f"{compact[:2]}.{compact[2:]}"
