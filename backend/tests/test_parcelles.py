"""PAR-1 à PAR-7, PAR-9, PAR-10 : import Telepac, parcelles et groupes."""

import base64
import re
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.adapters.communes import livrees
from app.adapters.source import SourceInvalide
from app.adapters.telepac import dossier as telepac
from app.domain import geometrie
from app.domain.surfaces import SurfaceInvalide, en_ares, lire_surface
from tests.conftest import SIRET_A

FIXTURES = Path(__file__).parent / "fixtures" / "telepac"
DOSSIER_2026 = (FIXTURES / "dossier_2026.xml").read_bytes()
DOSSIER_2027 = (FIXTURES / "dossier_2027.xml").read_bytes()


@pytest.fixture
def domaine(exploitant):
    corps = {"siret": SIRET_A, "nom": "Domaine d'essai", "type": "exploitation"}
    return exploitant.post("/api/etablissements", corps).json()["id"]


@pytest.fixture
def telepac_api(exploitant, domaine):
    class Api:
        def apercu(self, fichier=DOSSIER_2026, campagne=None):
            corps = {
                "etablissement_id": domaine,
                "fichier": base64.b64encode(fichier).decode(),
                "campagne": campagne,
            }
            return exploitant.post("/api/parcellaire/apercu", corps)

        def importer(self, fichier=DOSSIER_2026, campagne=None, **options):
            r = self.apercu(fichier, campagne)
            assert r.status_code == 200, r.text
            vu = r.json()
            corps = {
                "etablissement_id": domaine,
                "fichier": base64.b64encode(fichier).decode(),
                "campagne": vu["campagne"],
                "empreinte": vu["empreinte"],
            }
            return exploitant.post("/api/parcellaire/import", corps | options)

        def lire(self, campagne=None):
            suite = f"&campagne={campagne}" if campagne else ""
            url = f"/api/parcelles?etablissement_id={domaine}{suite}"
            return exploitant.get(url).json()

        def par_numero(self, campagne=None):
            return {f"{p['ilot']}-{p['numero']}": p for p in self.lire(campagne)["parcelles"]}

        def modifier(self, parcelle, **valeurs):
            corps = {"campagne": "2026", "nom": parcelle["nom"]} | valeurs
            return exploitant.put(f"/api/parcelles/{parcelle['id']}", corps)

    return Api()


# --- Géométrie


def test_projection_lambert93():
    """Valeurs de contrôle calculées avec PROJ (EPSG:2154 vers EPSG:4326)."""
    for (x, y), (longitude, latitude) in {
        (840000, 6660000): (4.843470997740879, 47.02552301374232),
        (1050000, 6840000): (7.746459878659954, 48.56551804543939),
    }.items():
        lue = geometrie.lambert93_vers_wgs84(x, y)
        assert lue == pytest.approx((longitude, latitude), abs=1e-9)


def _carre(x, y, cote):
    return [(x, y), (x + cote, y), (x + cote, y + cote), (x, y + cote), (x, y)]


def test_surface_trous_deduits():
    exterieur = [(Decimal(x), Decimal(y)) for x, y in _carre(0, 0, 100)]
    trou = [(Decimal(x), Decimal(y)) for x, y in reversed(_carre(10, 10, 10))]
    assert geometrie.surface_m2([[exterieur, trou]]) == 9900


def test_part_commune():
    a, moitie = [[_carre(0, 0, 10)]], [[_carre(5, 0, 10)]]
    assert geometrie.part_commune(a, a) == 1
    assert geometrie.part_commune(a, moitie) == pytest.approx(0.5, abs=0.05)
    assert geometrie.part_commune(a, [[_carre(50, 50, 10)]]) == 0


def test_point_representatif_evite_les_trous():
    anneau = [[_carre(0, 0, 10), _carre(2, 2, 6)]]
    point = geometrie.point_representatif(anneau)
    assert geometrie.contient(anneau, point)
    assert not geometrie.contient(anneau, (5, 5))


def test_surfaces_saisies():
    assert lire_surface("35") == lire_surface(" 35.00 a") == lire_surface("0,35", "ha") == 3500
    assert lire_surface("0,35 ha") == 3500, "l'unité tapée l'emporte"
    assert lire_surface("1 234,565") == 123457, "arrondi au mètre carré, sans flottant"
    assert en_ares(812) == "8,12 a"
    assert en_ares(1_234_500) == "12\u00a0345,00 a"
    for invalide in ("", "0", "abc", "-1", "1,2,3", "1000000", "10000 ha", "1e3"):
        with pytest.raises(SurfaceInvalide):
            lire_surface(invalide)


# --- Lecture du XML


def test_lecture_dossier():
    lu = telepac.analyser(DOSSIER_2026)
    assert (lu.siret, lu.pacage, lu.campagne) == (SIRET_A, "021000001", "2026")
    parcelles = {(p.ilot, p.numero): p for p in lu.parcelles}
    assert len(parcelles) == 5
    trouee = parcelles["12", "2"]
    assert (trouee.surface_m2, trouee.surface_admissible_ares) == (3900, 35)
    assert len(trouee.contour[0]) == 2
    assert (trouee.bio, trouee.type_bio) == (True, "AB")
    corse = parcelles["20", "1"]
    assert (corse.insee, corse.precision, corse.bio) == ("2A004", "002", False)
    longitude, latitude = parcelles["12", "1"].contour[0][0][0]
    assert (longitude, latitude) == pytest.approx((4.8434710, 47.0255230), abs=1e-7)


def test_variante_de_format():
    """Autre espace de noms, îlots sous `ilots`, windows-1252."""
    lu = telepac.analyser(DOSSIER_2027)
    assert lu.campagne == "2027"
    assert len(lu.parcelles) == 5


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (b"PK\x03\x04", "ZIP.*Export dossier complet"),
        (b"%PDF-1.7", "PDF.*Export dossier complet"),
        (b"", "n'est pas un XML lisible"),
        (DOSSIER_2026[:2000], "n'est pas un XML lisible"),
        (b"<html></html>", "n'est pas un export Telepac"),
        (b'<!DOCTYPE a [<!ENTITY b "c">]><a>&b;</a>', "n'est pas un export Telepac"),
        (DOSSIER_2026.replace(b"<parcelle>", b"<x>").replace(b"</parcelle>", b"</x>"), "aucune"),
        (DOSSIER_2026.replace(b"840000.00,6660000.00", b"340000.00,120000.00"), "métropole"),
        (DOSSIER_2026.replace(b"840000.00,6660000.00", b"abc,def"), "illisible"),
        (DOSSIER_2026.replace(b"840000.00,6660000.00", b"NaN,6660000.00"), "illisible"),
        (DOSSIER_2026.replace(b">80<", b">0,8<"), "nombre entier d'ares"),
        (DOSSIER_2026.replace(b'parcelle="2"', b'parcelle="1"'), "même numéro"),
        (DOSSIER_2026.replace(b'numero-ilot="14"', b'numero-ilot=""'), "pas de numéro"),
    ],
)
def test_fichier_refuse(contenu, message):
    with pytest.raises(SourceInvalide, match=message):
        telepac.analyser(contenu)


# --- Aperçu et import


def test_apercu_n_ecrit_rien(telepac_api):
    vu = telepac_api.apercu().json()
    assert vu["campagne"] == "2026"
    assert vu["avertissements"] == []
    assert {p["reference"]: p["statut"] for p in vu["parcelles"]} == dict.fromkeys(
        ("12-1", "12-2", "14-1", "20-1"), "nouvelle"
    )
    assert [p["reference"] for p in vu["parcelles"] if p["ecart"]] == ["12-2"]
    assert vu["ignorees"] == [
        {"libelle": "Îlot 30, parcelle 1", "motif": "culture BTH, hors vigne"}
    ]
    assert telepac_api.lire()["parcelles"] == []


def test_import_puis_lecture(telepac_api):
    assert telepac_api.importer(noms={"12-1": " Clos du  Haut "}).json() == {"parcelles": 4}
    lu = telepac_api.lire()
    assert (lu["campagne"], lu["campagnes"]) == ("2026", ["2026"])
    assert datetime.fromisoformat(lu["importe_le"])
    parcelles = telepac_api.par_numero()
    assert parcelles["12-1"]["libelle"] == "Clos du Haut"
    assert parcelles["12-1"]["surface_m2"] == 8000
    assert parcelles["14-1"]["libelle"] == "Îlot 14, parcelle 1"
    assert (parcelles["20-1"]["insee"], parcelles["20-1"]["culture"]) == (
        "2A004",
        "Raisin de table",
    )


def test_reimport_identique(telepac_api):
    telepac_api.importer(noms={"12-1": "Clos"})
    vu = telepac_api.apercu().json()
    assert {p["statut"] for p in vu["parcelles"]} == {"connue"}
    assert not any(p["changements"] for p in vu["parcelles"])
    assert vu["disparues"] == []
    assert "déjà été importé" in vu["avertissements"][0]
    telepac_api.importer()
    assert len(telepac_api.lire()["parcelles"]) == 4
    assert telepac_api.par_numero()["12-1"]["nom"] == "Clos", "PAR-6"


def test_campagne_suivante(telepac_api):
    """PAR-2, PAR-6, PAR-7 : renumérotée, coupée en deux, disparue, nouvelle."""
    telepac_api.importer(noms={"12-1": "Clos", "14-1": "Bande"})
    avant = telepac_api.lire("2026")
    ids = {r: p["id"] for r, p in telepac_api.par_numero().items()}

    vu = telepac_api.apercu(DOSSIER_2027).json()
    lignes = {p["reference"]: p for p in vu["parcelles"]}
    assert lignes["15-1"]["parcelle_id"] == ids["12-1"]
    assert lignes["15-1"]["changements"] == ["était l'îlot 12, parcelle 1"]
    assert lignes["12-2"]["changements"] == []
    for moitie in ("14-1", "14-2"):
        assert lignes[moitie]["statut"] == "doute"
        assert lignes[moitie]["candidates"] == [
            {"id": ids["14-1"], "nom": "Bande", "libelle": "Bande"}
        ]
    assert lignes["31-1"]["statut"] == "nouvelle"
    assert {d["id"] for d in vu["disparues"]} == {ids["14-1"], ids["20-1"]}

    indecis = telepac_api.importer(DOSSIER_2027)
    assert indecis.status_code == 422
    assert "déjà connue ou nouvelle" in indecis.json()["message"]
    double = {"14-1": ids["14-1"], "14-2": ids["14-1"]}
    assert "deux fois" in telepac_api.importer(DOSSIER_2027, choix=double).json()["message"]
    etrangere = {"14-1": ids["20-1"], "14-2": None}
    assert telepac_api.importer(DOSSIER_2027, choix=etrangere).status_code == 422
    assert telepac_api.lire()["campagnes"] == ["2026"], "rien n'est écrit"

    choix = {"14-1": None, "14-2": ids["14-1"]}
    assert telepac_api.importer(DOSSIER_2027, choix=choix).status_code == 201
    apres = telepac_api.par_numero()
    assert apres["15-1"]["nom"] == "Clos"
    assert (apres["14-2"]["id"], apres["14-2"]["nom"]) == (ids["14-1"], "Bande")
    assert apres["20-1"]["retiree"]
    assert not any(p["retiree"] for r, p in apres.items() if r != "20-1")
    # La campagne passée n'a pas bougé.
    assert telepac_api.lire("2026")["parcelles"] == avant["parcelles"]


def test_absente_puis_de_retour(telepac_api):
    """PAR-7 : un retour en 2028 n'efface pas l'absence de 2027."""
    telepac_api.importer()
    table = telepac_api.par_numero()["20-1"]["id"]
    telepac_api.importer(DOSSIER_2027, choix={"14-1": None, "14-2": None})
    doutes = [
        p["reference"]
        for p in telepac_api.apercu(DOSSIER_2026, "2028").json()["parcelles"]
        if p["statut"] == "doute"
    ]
    r = telepac_api.importer(DOSSIER_2026, "2028", choix=dict.fromkeys(doutes))
    assert r.status_code == 201, r.text

    def retiree(campagne):
        return {p["id"]: p["retiree"] for p in telepac_api.lire(campagne)["parcelles"]}[table]

    assert [retiree(c) for c in ("2026", "2027", "2028")] == [False, True, False]


def test_disparue_gardee(telepac_api):
    telepac_api.importer()
    table = telepac_api.par_numero()["20-1"]["id"]
    choix = {"14-1": None, "14-2": None}
    telepac_api.importer(DOSSIER_2027, choix=choix, gardees=[table])
    apres = {p["id"]: p for p in telepac_api.lire("2027")["parcelles"]}
    assert not apres[table]["retiree"]
    assert apres[table]["campagne"] == "2026", "dernière description connue"


def test_campagne_anterieure(telepac_api):
    """Importer 2026 après 2027 ne retire rien en 2027."""
    telepac_api.importer(DOSSIER_2027)
    choix = {"14-1": None}
    vu = telepac_api.apercu(DOSSIER_2026).json()
    assert vu["disparues"] == []
    assert telepac_api.importer(DOSSIER_2026, choix=choix).status_code == 201
    assert not any(p["retiree"] for p in telepac_api.lire("2027")["parcelles"])


def test_apercu_perime(telepac_api, exploitant, domaine):
    vu = telepac_api.apercu().json()
    telepac_api.importer()
    corps = {
        "etablissement_id": domaine,
        "fichier": base64.b64encode(DOSSIER_2026).decode(),
        "campagne": "2026",
        "empreinte": vu["empreinte"],
    }
    assert exploitant.post("/api/parcellaire/import", corps).status_code == 409


def test_avertissements(telepac_api):
    autre = DOSSIER_2026.replace(SIRET_A.encode(), b"35600000000048")
    vu = telepac_api.apercu(autre, "2027").json()
    assert "n'est pas celui de « Domaine d'essai »" in vu["avertissements"][0]
    assert "campagne 2026, pas 2027" in vu["avertissements"][1]


def test_pacage_repris_sur_accord(exploitant, telepac_api, domaine):
    """PAR-1, ADM-2 : le PACAGE du dossier est proposé, jamais repris sans accord."""

    def etablissement():
        return next(e for e in exploitant.get("/api/etablissements").json() if e["id"] == domaine)

    avant = etablissement()
    assert avant["pacage"] is None
    vu = telepac_api.apercu().json()
    assert (vu["pacage_propose"], vu["avertissements"]) == ("021000001", [])
    telepac_api.importer()
    assert etablissement() == avant

    telepac_api.importer(reprendre_pacage=True)
    assert etablissement() == avant | {"pacage": "021000001"}
    assert telepac_api.apercu().json()["pacage_propose"] is None

    # Différent : les deux numéros sont montrés, et l'ancien reste sans accord.
    autre = DOSSIER_2026.replace(b"021000001", b"021000002")
    vu = telepac_api.apercu(autre).json()
    assert vu["pacage_propose"] == "021000002"
    assert any("(021000002)" in a and "(021000001)" in a for a in vu["avertissements"])
    telepac_api.importer(autre)
    assert etablissement()["pacage"] == "021000001"

    # Illisible : rien à proposer, mais c'est dit. Absent : rien à signaler.
    vu = telepac_api.apercu(DOSSIER_2026.replace(b"021000001", b"12")).json()
    assert vu["pacage_propose"] is None
    assert any("(12) est illisible" in a for a in vu["avertissements"])
    vu = telepac_api.apercu(DOSSIER_2026.replace(b"021000001", b"")).json()
    assert vu["pacage_propose"] is None
    assert not any("PACAGE" in a for a in vu["avertissements"])


def test_pacage_change_depuis_l_apercu(exploitant, telepac_api, domaine):
    """PAR-1 : l'accord porte sur les deux numéros affichés, pas sur un autre."""
    apercu = telepac_api.apercu().json()
    etablissement = exploitant.get("/api/etablissements").json()[0]
    change = etablissement | {"pacage": "021000009"}
    assert exploitant.put(f"/api/etablissements/{domaine}", change).status_code == 200
    corps = {
        "etablissement_id": domaine,
        "fichier": base64.b64encode(DOSSIER_2026).decode(),
        "campagne": apercu["campagne"],
        "empreinte": apercu["empreinte"],
        "reprendre_pacage": True,
    }
    assert exploitant.post("/api/parcellaire/import", corps).status_code == 409
    assert exploitant.get("/api/etablissements").json()[0]["pacage"] == "021000009"
    assert telepac_api.apercu().json()["pacage_actuel"] == "021000009"


def test_fichier_invalide_dit_quoi_faire(telepac_api):
    refus = telepac_api.apercu(b"PK\x03\x04")
    assert refus.status_code == 422
    assert refus.json()["champ"] == "fichier"
    assert "Export dossier complet (XML)" in refus.json()["message"]
    ble = DOSSIER_2026.replace(b"VRC", b"BTH")
    assert "aucune parcelle de vigne" in telepac_api.apercu(ble).json()["message"]


# --- Corrections


def test_surface_corrigee(telepac_api):
    """PAR-3 : la correction tient tant que le contour ne change pas."""
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-2"]
    assert telepac_api.modifier(parcelle, surface="35", unite="a").status_code == 200
    assert not any(p["ecart"] for p in telepac_api.apercu().json()["parcelles"])
    telepac_api.importer()
    lue = telepac_api.par_numero()["12-2"]
    assert (lue["surface_m2"], lue["surface_saisie"]) == (3500, True)
    assert lue["surface_contour_m2"] == 3900, "la fiche montre aussi celle du contour"

    deforme = DOSSIER_2026.replace(b"840160.00", b"840158.00")
    [ligne] = [p for p in telepac_api.apercu(deforme).json()["parcelles"] if p["changements"]]
    assert ligne["changements"] == [
        "surface 35,00 a (corrigée à la main), devient 37,40 a",
    ]
    telepac_api.importer(deforme)
    assert telepac_api.par_numero()["12-2"]["surface_saisie"] is False
    assert telepac_api.modifier(parcelle, surface="beaucoup").json()["champ"] == "surface"


def test_bio_et_culture_corriges(telepac_api):
    """PAR-3 : corrigeables sur une parcelle déclarée, sans perdre la déclaration."""
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-1"]
    assert (parcelle["bio"], parcelle["precision"], parcelle["corrections"]) == (True, "001", [])
    r = telepac_api.modifier(parcelle, bio=False, precision="003")
    assert r.status_code == 200, r.text
    corrigee = telepac_api.par_numero()["12-1"]
    assert (corrigee["bio"], corrigee["culture"]) == (False, "Vigne sans production")
    assert corrigee["corrections"] == ["raisin de cuve", "bio"]

    # Le même dossier ne les écrase pas, et l'aperçu les montre.
    [ligne] = [p for p in telepac_api.apercu().json()["parcelles"] if p["reference"] == "12-1"]
    assert (ligne["bio"], ligne["culture"], ligne["changements"]) == (
        False,
        "Vigne sans production",
        [],
    )
    telepac_api.importer()
    assert telepac_api.par_numero()["12-1"] == corrigee

    # Un champ absent ne change rien ; revenir à la déclaration efface la correction.
    telepac_api.modifier(parcelle)
    assert telepac_api.par_numero()["12-1"] == corrigee
    telepac_api.modifier(parcelle, bio=True, precision="001")
    assert telepac_api.par_numero()["12-1"] == parcelle
    assert telepac_api.modifier(parcelle, precision="999").json()["champ"] == "precision"


def test_correction_bio_par_campagne(telepac_api):
    """PAR-7 : corriger en 2027 ne change pas 2026."""
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-1"]
    telepac_api.modifier(parcelle, campagne="2027", bio=False)
    assert [telepac_api.par_numero(c)["12-1"]["bio"] for c in ("2026", "2027")] == [True, False]


def test_declaration_changee_apres_correction(telepac_api):
    """PAR-2 : quand la déclaration change, l'aperçu annonce ce que devient la correction."""
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["20-1"]
    assert (parcelle["bio"], parcelle["precision"]) == (False, "002")
    telepac_api.modifier(parcelle, precision="001")
    change = DOSSIER_2026.replace(b"<precision>002<", b"<precision>003<")
    [ligne] = [p for p in telepac_api.apercu(change).json()["parcelles"] if p["changements"]]
    assert ligne["changements"] == [
        "culture raisin de cuve (corrigée à la main), devient vigne sans production"
    ]


def test_modifier_une_campagne_ulterieure(telepac_api):
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-1"]
    telepac_api.modifier(parcelle, campagne="2027", surface="0,5")
    assert telepac_api.par_numero("2026")["12-1"]["surface_m2"] == 8000
    assert telepac_api.par_numero("2027")["12-1"]["surface_m2"] == 5000
    assert telepac_api.modifier(parcelle, campagne="2025").status_code == 422


def test_retirer_puis_remettre(telepac_api):
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-1"]
    telepac_api.modifier(parcelle, retiree=True)
    assert telepac_api.par_numero()["12-1"]["retiree"]
    telepac_api.modifier(parcelle, retiree=False)
    assert not telepac_api.par_numero()["12-1"]["retiree"]


def test_remettre_ne_change_pas_les_campagnes_passees(telepac_api):
    """PAR-7 : retirée en 2027, remise en 2028."""
    telepac_api.importer()
    parcelle = telepac_api.par_numero()["12-1"]
    telepac_api.modifier(parcelle, campagne="2027", retiree=True)
    telepac_api.modifier(parcelle, campagne="2028", retiree=False)
    vues = [telepac_api.par_numero(c)["12-1"]["retiree"] for c in ("2026", "2027", "2028")]
    assert vues == [False, True, False]


def test_supprimer_une_parcelle(exploitant, telepac_api, domaine):
    """PAR-13 : elle disparaît partout, son numéro ne resert pas, un import peut la recréer."""
    telepac_api.importer()
    avant = telepac_api.par_numero()
    id = avant["20-1"]["id"]
    membres = [id, avant["12-1"]["id"]]
    groupe = {"etablissement_id": domaine, "nom": "Riesling", "parcelles": membres}
    exploitant.post("/api/groupes", groupe)
    assert exploitant.delete(f"/api/parcelles/{id}").status_code == 204
    assert telepac_api.par_numero().keys() == avant.keys() - {"20-1"}
    assert telepac_api.lire()["groupes"][0]["parcelles"] == membres[1:]
    assert exploitant.delete(f"/api/parcelles/{id}").status_code == 404
    lot = {"etablissement_id": domaine, "campagne": "2026", "parcelles": [id], "bio": True}
    assert exploitant.put("/api/parcelles", lot).status_code == 422
    telepac_api.importer()
    assert telepac_api.par_numero()["20-1"]["id"] > max(p["id"] for p in avant.values())


# --- Hors RPG


@pytest.fixture
def hors_rpg(domaine):
    return {
        "etablissement_id": domaine,
        "campagne": "2026",
        "nom": "Vigne de la gare",
        "surface": "12",
        "unite": "a",
        "latitude": "47,0258",
        "longitude": "4.8440",
        "insee": "2a004",
    }


def test_hors_rpg(exploitant, telepac_api, hors_rpg):
    assert exploitant.post("/api/parcelles", hors_rpg).status_code == 201
    [lue] = telepac_api.lire()["parcelles"]
    assert (lue["ilot"], lue["contour"]) == (None, None)
    assert (lue["surface_m2"], lue["insee"]) == (1200, "2A004")
    assert (lue["latitude"], lue["longitude"]) == (47.0258, 4.844)
    for champ, valeur in {
        "nom": " ",
        "surface": "",
        "latitude": "",
        "longitude": "190",
        "insee": "123",
        "campagne": "27",
        "precision": "999",
    }.items():
        refus = exploitant.post("/api/parcelles", hors_rpg | {champ: valeur})
        assert (refus.status_code, refus.json()["champ"]) == (422, champ)


@pytest.mark.parametrize(
    ("texte", "premiere"),
    [
        ("21054", "Beaune"),
        ("2a004", "Ajaccio"),
        ("beaune", "Beaune"),
        ("st emilion", "Saint-Émilion"),
        ("Chateauneuf du p", "Châteauneuf-du-Pape"),
        ("97 105", "Basse-Terre"),
    ],
)
def test_commune_proposee(exploitant, liste_livree, texte, premiere):
    """PAR-5 : proposition par code INSEE ou par nom, sans réseau."""
    trouvees = exploitant.get(f"/api/communes?q={texte}").json()
    assert trouvees[0]["nom"] == premiere
    assert len(trouvees) <= 8


def test_commune_par_code_postal(exploitant, liste_livree):
    """PAR-5 : le code postal, souvent confondu, mène au code INSEE."""
    trouvees = exploitant.get("/api/communes?q=33330").json()
    assert {"insee": "33394", "nom": "Saint-Émilion", "codes_postaux": ["33330"]} in trouvees
    for vide in ("", "3", "zzzz", "--"):
        assert exploitant.get(f"/api/communes?q={vide}").json() == []


def test_liste_des_communes():
    liste = livrees()
    assert len(liste) > 34_000
    assert all(re.fullmatch(r"[0-9][0-9AB][0-9]{3}", c.insee) for c in liste)
    assert len({c.insee for c in liste}) == len(liste)


def test_hors_rpg_et_import(exploitant, telepac_api, hors_rpg):
    """Jamais « disparue ». Si elle tombe dans une parcelle déclarée, l'utilisateur tranche."""
    cree = exploitant.post("/api/parcelles", hors_rpg).json()["id"]
    vu = telepac_api.apercu().json()
    [doute] = [p for p in vu["parcelles"] if p["statut"] == "doute"]
    assert doute["reference"] == "12-1"
    assert doute["candidates"] == [
        {"id": cree, "nom": "Vigne de la gare", "libelle": "Vigne de la gare"}
    ]
    assert vu["disparues"] == []
    telepac_api.importer(choix={"12-1": cree})
    lue = telepac_api.par_numero()["12-1"]
    assert (lue["id"], lue["nom"], lue["surface_m2"]) == (cree, "Vigne de la gare", 8000)


# --- Groupes


def test_groupes(exploitant, telepac_api, domaine):
    telepac_api.importer()
    ids = [p["id"] for p in telepac_api.lire()["parcelles"]]
    corps = {"etablissement_id": domaine, "nom": "Riesling", "parcelles": ids[:2]}
    groupe = exploitant.post("/api/groupes", corps).json()["id"]
    assert exploitant.post("/api/groupes", corps | {"nom": "riesling"}).status_code == 409
    assert exploitant.post("/api/groupes", corps | {"nom": "A", "parcelles": []}).status_code == 422
    inconnue = corps | {"nom": "A", "parcelles": [999]}
    assert exploitant.post("/api/groupes", inconnue).status_code == 422
    url = f"/api/groupes/{groupe}"
    assert exploitant.put(url, {"nom": "Coteau", "parcelles": ids[1:]}).status_code == 200
    [lu] = telepac_api.lire()["groupes"]
    assert (lu["nom"], sorted(lu["parcelles"])) == ("Coteau", ids[1:])
    assert exploitant.delete(url).status_code == 204
    assert telepac_api.lire()["groupes"] == []
    assert len(telepac_api.lire()["parcelles"]) == 4


def test_modifier_une_selection(exploitant, telepac_api, domaine, hors_rpg):
    """PAR-3 : culture et bio de plusieurs parcelles à la fois, déclarées ou non."""
    telepac_api.importer()
    a_la_main = exploitant.post("/api/parcelles", hors_rpg).json()["id"]
    corrigee = telepac_api.par_numero()["12-2"]
    telepac_api.modifier(corrigee, surface="0,35")
    ids = [telepac_api.par_numero()["12-1"]["id"], corrigee["id"], a_la_main]
    corps = {"etablissement_id": domaine, "campagne": "2027", "parcelles": ids}

    def lire(campagne):
        return {p["id"]: p for p in telepac_api.lire(campagne)["parcelles"]}

    avant = lire("2026")
    r = exploitant.put("/api/parcelles", corps | {"precision": "003"})
    assert r.json() == {"parcelles": 3}, r.text
    assert lire("2026") == avant, "PAR-7"
    apres = lire("2027")
    for i in avant:
        assert apres[i]["bio"] == avant[i]["bio"], "le bio n'était pas demandé"
        assert apres[i]["surface_m2"] == avant[i]["surface_m2"]
        assert apres[i]["precision"] == ("003" if i in ids else avant[i]["precision"])

    # Revenir à la déclaration efface la correction, sans toucher à la culture.
    exploitant.put("/api/parcelles", corps | {"bio": False})
    assert {lire("2027")[i]["bio"] for i in ids} == {False}
    exploitant.put("/api/parcelles", corps | {"bio": True})
    assert lire("2027")[ids[0]]["corrections"] == ["raisin de cuve"]


def test_modifier_une_selection_refus(exploitant, telepac_api, domaine):
    """Tout passe, ou rien."""
    telepac_api.importer()
    avant = telepac_api.lire()
    ids = [p["id"] for p in avant["parcelles"]]
    corps = {"etablissement_id": domaine, "campagne": "2026", "parcelles": ids, "bio": False}
    for faux in (
        {"parcelles": [*ids, 999]},
        {"parcelles": []},
        {"bio": None},
        {"precision": "999"},
        {"campagne": "2025"},
    ):
        assert exploitant.put("/api/parcelles", corps | faux).status_code == 422, faux
    assert telepac_api.lire() == avant


def test_nom_de_la_commune(exploitant, liste_livree, telepac_api, hors_rpg):
    """PAR-11 : le filtre par commune montre un nom. Un code inconnu reste affiché tel quel."""
    telepac_api.importer()
    cree = exploitant.post("/api/parcelles", hors_rpg | {"insee": "21054"}).json()["id"]
    noms = {p["id"]: (p["insee"], p["commune"]) for p in telepac_api.lire()["parcelles"]}
    assert noms.pop(cree) == ("21054", "Beaune")
    assert ("21999", None) in noms.values()
