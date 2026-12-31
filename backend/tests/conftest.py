import re

import pytest
from fastapi.testclient import TestClient

from app.config import Reglages
from app.main import creer_app
from app.services import referentiels

pytest_plugins = ["tests.registre"]

MOT_DE_PASSE = "vendange tardive 2027"
SIRET_A = "73282932000074"


class Navigateur:
    """Client qui renvoie le jeton CSRF, comme le fera le navigateur."""

    def __init__(self, app, adresse="https://registre.test"):
        self.http = TestClient(app, base_url=adresse)
        self.csrf = ""

    def demander(self, methode, chemin, **options):
        entetes = {"X-CSRF-Token": self.csrf} | options.pop("headers", {})
        return self.http.request(methode, chemin, headers=entetes, **options)

    def get(self, chemin):
        return self.demander("GET", chemin)

    def post(self, chemin, corps=None, **options):
        return self.demander("POST", chemin, json=corps, **options)

    def put(self, chemin, corps=None):
        return self.demander("PUT", chemin, json=corps)

    def delete(self, chemin):
        return self.demander("DELETE", chemin)

    def connecter(self, identifiant, mot_de_passe=MOT_DE_PASSE):
        reponse = self.post(
            "/api/session", {"identifiant": identifiant, "mot_de_passe": mot_de_passe}
        )
        if reponse.status_code == 201:
            self.csrf = reponse.json()["csrf"]
        return reponse


@pytest.fixture
def reglages(tmp_path):
    return Reglages(dossier_donnees=tmp_path / "data", planificateur_actif=False)


@pytest.fixture
def app(reglages):
    application = creer_app(reglages)
    with TestClient(application):
        yield application


@pytest.fixture
def anonyme(app):
    return Navigateur(app)


@pytest.fixture
def exploitant(app):
    navigateur = Navigateur(app)
    reponse = navigateur.post(
        "/api/initialisation",
        {
            "identifiant": "Claire",
            "nom": "Claire Martin",
            "mot_de_passe": MOT_DE_PASSE,
        },
    )
    assert reponse.status_code == 201, reponse.text
    navigateur.csrf = reponse.json()["csrf"]
    return navigateur


@pytest.fixture
def connecte_comme(app, exploitant):
    def connecter(role):
        cree = exploitant.post(
            "/api/comptes",
            {"identifiant": role, "nom": role, "role": role, "mot_de_passe": MOT_DE_PASSE},
        )
        assert cree.status_code == 201, cree.text
        navigateur = Navigateur(app)
        assert navigateur.connecter(role).status_code == 201
        return navigateur

    return connecter


@pytest.fixture
def liste_livree(app):
    """La liste des communes, posée au démarrage quand le planificateur est actif."""
    referentiels.installer_communes(app.state.ecriture)


def routes_api(app):
    """Toutes les routes déclarées, avec un paramètre plausible."""
    from app.api import (
        administration,
        comptes,
        entreprises,
        etablissements,
        exports,
        ift,
        interventions,
        parcelles,
        produits,
        session,
    )

    for module in (
        administration,
        comptes,
        entreprises,
        etablissements,
        exports,
        ift,
        interventions,
        parcelles,
        produits,
        session,
    ):
        for route in module.routeur.routes:
            for methode in route.methods:
                yield methode, re.sub(r"\{.*?\}", "1", route.path)
