"""ADM-2 : contrôle du SIRET et du PACAGE."""

import pytest

from app.domain.identifiants import IdentifiantInvalide, normaliser_pacage, normaliser_siret


@pytest.mark.parametrize(
    "saisie", ["73282932000074", "732 829 320 00074", " 732\u00a0829320.00074 "]
)
def test_siret_valide(saisie):
    assert normaliser_siret(saisie) == "73282932000074"


def test_siret_de_la_poste():
    # Somme des chiffres multiple de 5, clé de Luhn fausse.
    assert normaliser_siret("35600000000001"[:-1] + "1") == "35600000000001"
    with pytest.raises(IdentifiantInvalide):
        normaliser_siret("35600000000002")


@pytest.mark.parametrize(
    ("saisie", "message"),
    [
        ("732829320000", "Il en manque 2"),
        ("732829320000741", "Il y en a 1 de trop"),
        ("7328293200007A", "que des chiffres"),
        ("７3282932000074", "que des chiffres"),
        ("73282932000075", "n'existe pas"),
        ("00000000000000", "n'existe pas"),
        ("", "Il en manque 14"),
    ],
)
def test_siret_refuse(saisie, message):
    with pytest.raises(IdentifiantInvalide, match=message):
        normaliser_siret(saisie)


def test_pacage_garde_ses_zeros():
    assert normaliser_pacage("012 345 678") == "012345678"
