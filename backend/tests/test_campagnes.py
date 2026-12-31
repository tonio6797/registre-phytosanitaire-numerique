"""Choix de la campagne dans l'en-tête (ADM-13)."""

from datetime import date

import pytest

from app.services import interventions


@pytest.fixture
def lire(registre):
    def lire():
        r = registre.compte.get(f"/api/campagnes?etablissement_id={registre.id}")
        assert r.status_code == 200, r.text
        return r.json()

    return lire


def annees(lu):
    return lu["defaut"], [c["annee"] for c in lu["campagnes"]]


def test_adm13_sans_traitement_la_campagne_importee(lire):
    # Nous sommes en 2027, le dossier Telepac est de 2026.
    lu = lire()
    assert annees(lu) == (2026, [2027, 2026])
    assert lu["campagnes"][1] == {"annee": 2026, "debut": "2025-11-01", "fin": "2026-10-31"}


def test_adm13_la_derniere_traitee(registre, lire, monkeypatch):
    registre.creer(date="2025-05-12")
    assert annees(lire()) == (2026, [2027, 2026, 2025])
    registre.creer(date="2027-05-12")
    assert annees(lire()) == (2027, [2027, 2026, 2025])
    # L'hiver suivant, la nouvelle campagne est proposée mais ne remplace pas la précédente.
    monkeypatch.setattr(interventions, "aujourd_hui", lambda: date(2027, 12, 1))
    assert annees(lire()) == (2027, [2028, 2027, 2026, 2025])


def test_adm13_une_correction_de_parcelle_ne_change_pas_le_choix(registre, lire):
    corps = {
        "etablissement_id": registre.id,
        "campagne": "2027",
        "parcelles": registre.parcelles[:1],
        "precision": None,
        "bio": True,
    }
    r = registre.compte.put("/api/parcelles", corps)
    assert r.is_success, r.text
    assert annees(lire()) == (2026, [2027, 2026])


def test_adm13_bornes_selon_la_vendange(registre, lire):
    corps = {"etablissement_id": registre.id, "jour": "2026-09-20"}
    assert registre.compte.put("/api/ift/vendanges/2026", corps).status_code == 204
    par_annee = {c["annee"]: c for c in lire()["campagnes"]}
    assert (par_annee[2026]["fin"], par_annee[2027]["debut"]) == ("2026-09-20", "2026-09-21")


def test_adm13_pas_de_campagne_pour_un_prestataire(registre):
    corps = {"siret": "44306184100047", "nom": "ETA d'essai", "type": "prestataire"}
    id = registre.compte.post("/api/etablissements", corps).json()["id"]
    assert registre.compte.get(f"/api/campagnes?etablissement_id={id}").status_code == 422
