"""Un registre d'essai : catalogue réduit, exploitation et parcelles importées."""

import base64
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import insert

from app.adapters.ephy import catalogue
from app.db.models import ConditionEmploi, Produit, Usage
from app.services import interventions as service
from tests.faux_ministere import archive_ephy

SIRET_A = "73282932000074"
URL = "/api/interventions"
DOSSIER = Path(__file__).parent / "fixtures" / "telepac" / "dossier_2026.xml"
SIRET_ETA = "44306184100047"
KOCIDE = {
    "amm": "9700401",
    "nom": "KOCIDE 2000",
    "cible": "Mildiou(s)",
    "mode": "Trt Part.Aer.",
    "dose": "2,5",
    "unite": "kg/ha",
}
THIOVIT = KOCIDE | {
    "amm": "2000018",
    "nom": "THIOVIT JET MICROBILLES",
    "cible": "Oïdium(s)",
    "dose": "10",
}
NATIVO = KOCIDE | {
    "amm": "2090063",
    "nom": "NATIVO",
    "cible": "Oïdium(s)",
    "dose": "0.16",
}
SPOTLIGHT = {
    "amm": "2000327",
    "nom": "SPOTLIGHT PLUS",
    "cible": "Epamprage",
    "mode": "Trt Part.Aer.",
    "dose": "0,3",
    "unite": "L/hL",
}


@pytest.fixture
def registre(app, exploitant, monkeypatch):
    monkeypatch.setattr(service, "aujourd_hui", lambda: date(2027, 9, 1))
    lu = catalogue.analyser(archive_ephy())
    with app.state.ecriture.begin() as db:
        db.execute(insert(Produit), lu.produits)
        db.execute(insert(Usage), lu.usages)
        db.execute(insert(ConditionEmploi), lu.conditions)
    corps = {"siret": SIRET_A, "nom": "Domaine d'essai", "type": "exploitation"}
    domaine = exploitant.post("/api/etablissements", corps).json()["id"]
    corps = {
        "etablissement_id": domaine,
        "fichier": base64.b64encode(DOSSIER.read_bytes()).decode(),
        "campagne": None,
    }
    vu = exploitant.post("/api/parcellaire/apercu", corps).json()
    corps |= {"campagne": vu["campagne"], "empreinte": vu["empreinte"]}
    assert exploitant.post("/api/parcellaire/import", corps).status_code == 201

    class Registre:
        id = domaine
        compte = exploitant
        parcelles = [
            p["id"]
            for p in exploitant.get(f"/api/parcelles?etablissement_id={domaine}").json()[
                "parcelles"
            ]
        ]

        def saisie(self, *produits, parcelles=None, **valeurs):
            choisies = self.parcelles[:1] if parcelles is None else parcelles
            return {
                "date": "2027-05-12",
                "produits": list(produits or [THIOVIT]),
                "parcelles": [p if isinstance(p, dict) else {"id": p} for p in choisies],
            } | valeurs

        def envoyer(self, saisie, cle=None, compte=None, **options):
            corps = {"etablissement_id": domaine, "cle": cle or str(uuid4()), "saisie": saisie}
            return (compte or exploitant).post(URL, corps | options)

        def creer(self, *produits, **valeurs):
            r = self.envoyer(self.saisie(*produits, **valeurs))
            assert r.status_code == 201, r.text
            return self.lire(r.json()["id"])

        def lire(self, id):
            return exploitant.get(f"{URL}/{id}").json()

        def verifier(self, *produits, **valeurs):
            corps = {"etablissement_id": domaine, "saisie": self.saisie(*produits, **valeurs)}
            r = exploitant.post(f"{URL}/verification", corps)
            assert r.status_code == 200, r.text
            return r.json()

        def refus(self, *produits, **valeurs):
            r = self.envoyer(self.saisie(*produits, **valeurs))
            assert r.status_code == 422, r.text
            return r.json()["champ"]

        def corriger(self, fiche, saisie, cle=None, **options):
            corps = {"version": fiche["version"], "cle": cle or str(uuid4()), "saisie": saisie}
            return exploitant.put(f"{URL}/{fiche['id']}", corps | options)

        def annuler(self, fiche, motif="Saisi deux fois", cle=None):
            corps = {"version": fiche["version"], "cle": cle or str(uuid4()), "motif": motif}
            return exploitant.post(f"{URL}/{fiche['id']}/annulation", corps)

        def liste(self, campagne=""):
            suite = f"&campagne={campagne}" if campagne else ""
            return exploitant.get(f"{URL}?etablissement_id={domaine}{suite}").json()

    return Registre()
