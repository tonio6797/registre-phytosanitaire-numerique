"""Numéro de version (ADM-14)."""

import re
from pathlib import Path

from app.config import VERSION
from tests.conftest import MOT_DE_PASSE, Navigateur

RACINE = Path(__file__).parents[2]


def test_version_lisible_par_tous_les_roles_mais_pas_sans_compte(app, anonyme, exploitant):
    assert anonyme.get("/api/version").status_code == 401
    corps = {"nom": "Luc", "identifiant": "luc", "role": "lecteur", "mot_de_passe": MOT_DE_PASSE}
    assert exploitant.post("/api/comptes", corps).status_code == 201
    lecteur = Navigateur(app)
    lecteur.connecter("luc")
    for compte in (exploitant, lecteur):
        assert compte.get("/api/version").json() == {"version": VERSION}


def test_version_en_trois_nombres_et_decrite_dans_les_nouveautes():
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
    nouveautes = (RACINE / "NOUVEAUTES.md").read_text(encoding="utf-8")
    titres = re.findall(r"^## (\d+\.\d+\.\d+)", nouveautes, re.M)
    assert titres[0] == VERSION, "La première version de NOUVEAUTES.md est celle de l'application."
