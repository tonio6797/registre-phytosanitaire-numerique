"""PAR-15 : rattachements proposés d'après le plan cadastral. Plan et parcelles inventés."""

import base64
import gzip
import json
from dataclasses import replace
from threading import Thread

import pytest

from app.adapters import cadastre
from app.adapters.source import SourceInvalide
from app.domain.cadastre import proposer
from app.domain.geometrie import aire_m2
from tests.faux_ministere import casier_et_plan, creer_serveur, plan_cadastral


def carre(x, y, largeur=0.001, hauteur=0.001):
    """Un degré fait environ 111 km : un carré par défaut mesure à peu près 76 m sur 111 m."""
    coins = [(0, 0), (largeur, 0), (largeur, hauteur), (0, hauteur), (0, 0)]
    return [[[(4.8 + x + a, 47.0 + y + b) for a, b in coins]]]


def test_aire():
    assert aire_m2(carre(0, 0)) == pytest.approx(8462, rel=0.01)


def test_proposition():
    ilots = {1: carre(0, 0), 2: carre(0.001, 0)}
    nette = proposer(carre(0.0001, 0.0001, 0.0005, 0.0005), None, ilots)
    assert (nette.parcelle_id, nette.part, nette.a_verifier) == (1, 1.0, False)
    # À cheval : la plus recouverte, mais à vérifier.
    cheval = proposer(carre(0.0006, 0, 0.001, 0.001), None, ilots)
    assert (cheval.parcelle_id, cheval.a_verifier) == (2, True)
    assert cheval.part == pytest.approx(0.6, abs=0.05)
    assert proposer(carre(0.5, 0), None, ilots) is None
    # Effleurer un îlot ne suffit pas.
    assert proposer(carre(-0.0009, 0), None, ilots) is None
    assert proposer(carre(0, 0), None, {}) is None


def test_grande_parcelle_plantee_en_partie():
    """Un bois cadastré de quatre hectares, dont un coin de vigne."""
    grande = carre(-0.002, -0.002, 0.004, 0.0045)
    ilot = {1: carre(0, 0)}
    assert proposer(grande, None, ilot) is None
    assert proposer(grande, 8000, ilot).a_verifier is False


def test_identifiant():
    assert cadastre.identifiant("21054", "0A", "0012") == "210540000A0012"
    assert cadastre.identifiant("21054", "A", "12") == "210540000A0012"
    assert cadastre.identifiant("21054", "123 AB", "0012") == "21054123AB0012"
    assert cadastre.identifiant(None, "0A", "0012") is None
    assert cadastre.identifiant("21054", None, "0012") is None
    assert cadastre.identifiant("21054", "0A", "12 bis") is None
    assert (
        cadastre.adresse("https://x", "2A004")
        == "https://x/2A/2A004/cadastre-2A004-parcelles.json.gz"
    )
    assert "/974/97411/" in cadastre.adresse("https://x", "97411")


def test_lecture_du_plan():
    plan = plan_cadastral({"210540000A0012": carre(0, 0), "210540000A0013": carre(1, 0)})
    assert list(cadastre.lire(plan, {"210540000A0012", "210540000A9999"})) == ["210540000A0012"]
    trou = {"type": "MultiPolygon", "coordinates": carre(0, 0)}
    ligne = json.dumps({"id": "210540000A0012", "geometry": trou})
    assert cadastre.lire(gzip.compress(ligne.encode()), {"210540000A0012"})


@pytest.mark.parametrize(
    "contenu",
    [
        b"<html>",
        gzip.compress(b"{}"),
        gzip.compress(b'{"id":"210540000A0012","geometry":null}'),
        gzip.compress(b'{"id":"210540000A0012","geometry":{"type":"Point","coordinates":[1]}}'),
        gzip.compress(b"x" * 1000)[:-12],
    ],
)
def test_plan_illisible(contenu):
    with pytest.raises(SourceInvalide):
        cadastre.lire(contenu, {"210540000A0012"})


@pytest.fixture
def cadastre_local(app):
    """Sert les plans donnés, et note les adresses demandées."""
    serveurs = []

    def servir(contenus):
        demandes = []

        class Suivi(dict):
            def get(self, chemin, defaut=None):
                demandes.append(chemin)
                return super().get(chemin, defaut)

        serveur = creer_serveur(Suivi(contenus))
        Thread(target=serveur.serve_forever, daemon=True).start()
        serveurs.append(serveur)
        app.state.reglages = replace(
            app.state.reglages, adresse_cadastre=f"http://127.0.0.1:{serveur.server_port}/cadastre"
        )
        return demandes

    yield servir
    for serveur in serveurs:
        serveur.shutdown()
        serveur.server_close()


def importer(registre, fichier):
    corps = {"etablissement_id": registre.id, "fichier": base64.b64encode(fichier).decode()}
    vu = registre.compte.post("/api/cepages/apercu", corps).json()
    corps |= {"colonnes": vu["choix"], "unite": vu["unite"]}
    assert registre.compte.post("/api/cepages/import", corps).status_code == 201


def lister(registre):
    return registre.compte.get(f"/api/cepages?etablissement_id={registre.id}").json()


def test_rapprochement(registre, cadastre_local):
    casier, plans = casier_et_plan()
    importer(registre, casier)
    demandes = cadastre_local(plans)
    url = f"/api/cepages/cadastre?etablissement_id={registre.id}"
    vu = registre.compte.get(url).json()
    # Rien d'autre que les codes des communes ne part.
    assert demandes == [
        "/cadastre/21/21054/cadastre-21054-parcelles.json.gz",
        "/cadastre/21/21999/cadastre-21999-parcelles.json.gz",
    ]
    lignes = {p["id"]: p for p in lister(registre)}
    assert all(p["parcelle_id"] is None for p in lignes.values()), "rien n'est enregistré"
    lues = [
        (lignes[p["plantations"][0]]["numero"], len(p["plantations"]), p["a_verifier"])
        for p in vu["propositions"]
    ]
    assert lues == [("0001", 2, False), ("0002", 1, True)]
    assert vu["propositions"][0]["parcelle_id"] == registre.parcelles[0]
    assert vu["sans_correspondance"] == 1
    assert vu["absentes_du_plan"] == 1
    assert vu["communes_en_echec"] == ["COMMUNE SANS PLAN"]
    # Même sans proposition, une référence lue au plan peut être montrée sur la carte.
    traces = {lignes[t["plantations"][0]]["numero"]: t for t in vu["traces"]}
    assert set(traces) == {"0001", "0002", "0003"}
    assert len(traces["0001"]["plantations"]) == 2
    assert len(traces["0003"]["contour"][0][0]) >= 4

    liens = [
        {"plantations": p["plantations"], "parcelle_id": p["parcelle_id"]}
        for p in vu["propositions"]
    ]
    lot = {"etablissement_id": registre.id, "liens": liens}
    faux = lot | {"liens": [liens[0], liens[1] | {"parcelle_id": 9999}]}
    assert registre.compte.put("/api/cepages/rattachements/lot", faux).status_code == 422
    assert all(p["parcelle_id"] is None for p in lister(registre)), "tout ou rien"
    assert registre.compte.put("/api/cepages/rattachements/lot", lot).status_code == 204
    assert sum(p["parcelle_id"] is not None for p in lister(registre)) == 3
    # Ce qui est rattaché n'est plus proposé.
    encore = registre.compte.get(url).json()
    assert encore["propositions"] == []
    assert len(encore["traces"]) == 3, "ce qui est rattaché se vérifie encore sur la carte"


def test_deux_ecritures_de_la_meme_reference(registre, cadastre_local):
    cadastre_local(casier_et_plan()[1])
    lignes = (
        "Cépage;Commune;Section;Numéro parcelle\nMerlot N;21054;0A;1\nPinot noir N;21054;A;0001\n"
    )
    importer(registre, lignes.encode())
    vu = registre.compte.get(f"/api/cepages/cadastre?etablissement_id={registre.id}").json()
    (proposee,) = vu["propositions"]
    assert sorted(proposee["plantations"]) == sorted(p["id"] for p in lister(registre))


def test_references_incompletes(registre, cadastre_local):
    demandes = cadastre_local({})
    importer(registre, "Cépage;Commune;Numéro parcelle\nMerlot N;Beaune;0012\n".encode())
    vu = registre.compte.get(f"/api/cepages/cadastre?etablissement_id={registre.id}").json()
    assert (vu["incompletes"], vu["propositions"], demandes) == (1, [], [])


def test_reserve_a_l_exploitant(registre, connecte_comme):
    url = f"/api/cepages/cadastre?etablissement_id={registre.id}"
    assert connecte_comme("operateur").get(url).status_code == 403
