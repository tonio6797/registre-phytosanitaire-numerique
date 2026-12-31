"""ADM-5 : recherche dans l'annuaire des entreprises."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.adapters.entreprises import annuaire
from tests.conftest import SIRET_A

URL = "/api/entreprises"
SIEGE, FERME = "35600000000048", "35600000000001"


def etablissement(siret, etat="A", adresse="1 RUE DU PRESSOIR 67000 STRASBOURG", enseignes=None):
    return {
        "siret": siret,
        "etat_administratif": etat,
        "adresse": adresse,
        "code_postal": "67000",
        "libelle_commune": "STRASBOURG",
        "activite_principale_naf25": "01.21Y",
        "liste_enseignes": enseignes,
    }


REPONSE = {
    "results": [
        {
            "nom_complet": "DOMAINE  DES ESSAIS",
            "nature_juridique": "6598",
            "siege": etablissement(SIEGE, enseignes=["CAVE D'ESSAI"]),
            "matching_etablissements": [etablissement(FERME, "F"), etablissement(SIEGE)],
        },
        {
            "nom_complet": "[NON-DIFFUSIBLE]",
            "siege": etablissement(SIRET_A, adresse="[NON-DIFFUSIBLE]", enseignes=["[X]"]),
            "matching_etablissements": None,
        },
        {"nom_complet": "SIRET ILLISIBLE", "siege": etablissement("123")},
    ]
}


@pytest.fixture
def demandes(monkeypatch):
    recues = []

    def telecharger(texte):
        recues.append(texte)
        return REPONSE

    monkeypatch.setattr(annuaire, "_telecharger", telecharger)
    return recues


def test_recherche_par_nom(exploitant, demandes):
    trouvees = exploitant.http.get(URL, params={"q": " domaine   essais "}).json()
    assert demandes == ["domaine essais"]
    assert [p["siret"] for p in trouvees] == [SIEGE, SIRET_A], "sans doublon ni fermé"
    assert trouvees[0]["nom"] == "DOMAINE DES ESSAIS"
    assert trouvees[0] == {
        "siret": SIEGE,
        "nom": "DOMAINE DES ESSAIS",
        "enseigne": None,
        "adresse": "1 RUE DU PRESSOIR",
        "code_postal": "67000",
        "commune": "STRASBOURG",
        "siege": None,
        "forme_juridique": "EARL",
        "code_naf": "01.21Y",
        "numero_tva": "FR39356000000",
        "ouvert": True,
    }
    protegee = trouvees[1]
    assert (protegee["nom"], protegee["adresse"], protegee["enseigne"]) == ("", None, None)


def test_siret_exact_meme_ferme(exploitant, demandes):
    trouvees = exploitant.http.get(URL, params={"q": "356 000 000 00001"}).json()
    assert demandes == [FERME]
    assert [(p["siret"], p["ouvert"]) for p in trouvees] == [(FERME, False)]
    assert trouvees[0]["siege"] == "1 RUE DU PRESSOIR 67000 STRASBOURG"


@pytest.mark.parametrize("texte", ["", "ab", "356 000", "3560000000004"])
def test_saisie_incomplete_non_envoyee(exploitant, demandes, texte):
    assert exploitant.http.get(URL, params={"q": texte}).json() == []
    assert demandes == []


def test_appels_espaces_pour_toute_l_instance():
    file = annuaire._File()

    def appel(_):
        file.attendre()
        return time.monotonic()

    with ThreadPoolExecutor(8) as fils:
        departs = sorted(fils.map(appel, range(8)))
    # Quota de l'API : 7 par seconde. Le huitième appel part donc plus d'une seconde après.
    assert departs[7] - departs[0] > 1


def test_file_trop_longue_refusee(monkeypatch):
    monkeypatch.setattr(annuaire.time, "sleep", lambda _: None)
    file = annuaire._File()
    with pytest.raises(annuaire.AnnuaireIndisponible):
        for _ in range(100):
            file.attendre()


def test_panne_annoncee(exploitant, monkeypatch):
    # Port fermé : une vraie erreur de réseau, sans sortir de la machine.
    monkeypatch.setattr(annuaire, "ADRESSE", "http://127.0.0.1:9/search")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    reponse = exploitant.http.get(URL, params={"q": "domaine"})
    assert reponse.status_code == 503
    assert "à la main" in reponse.json()["message"]
