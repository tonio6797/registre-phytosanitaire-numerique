"""EXP-1 à EXP-5 : un test par champ de la notice, aller-retour JSON, CSV, PDF et complétude."""

import csv
import io
import json
import zipfile
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pypdf import PdfReader
from sqlalchemy import update

from app.adapters.dgal import notice_2026_09 as notice
from app.db.models import ParcelleCampagne, Traitement
from tests.registre import KOCIDE, SIRET_A, SIRET_ETA, THIOVIT

PERIODE = "debut=2027-01-01&fin=2027-12-31"


def lire(intervention=None, **traitement):
    """La ligne exportée d'un traitement complet, avec les différences voulues."""
    i = {
        "id": "7d1c2e88-31a4-4a55-8a0f-51b0a6c9e201",
        "exploitation_siret": SIRET_A,
        "prestataire_siret": None,
        "jour": date(2027, 5, 2),
        "heure_debut": None,
        "heure_fin": None,
        "stade": None,
        "volume": None,
        "rentree": None,
        "commentaire": None,
    } | (intervention or {})
    t = {
        "id": "0b9f4a52-6c1e-4f0e-9d3b-2f6f3c1f7a10",
        "produit": "PRODUIT EXEMPLE",
        "amm": "0012345",
        "dose": Decimal("2.5"),
        "unite": "kg/ha",
        "cible": "Mildiou(s)",
        "mode": "Trt Part.Aer.",
        "ilot": "12",
        "numero": "1",
        "insee": "2A004",
        "longitude": 4.8,
        "latitude": 47.1,
        "bio": False,
        "surface_traitee_m2": 12_400,
    } | traitement
    return notice.ligne(SimpleNamespace(**i), SimpleNamespace(**t))


# --- Un test par champ de la notice


def test_intitules_de_la_notice():
    """EXP-3 : §3.1 de la notice du 22 septembre 2026, recopié, dans son ordre."""
    assert " ".join(notice.CHAMPS) == (
        "idTraitement idIntervention siretApplicateur siretBeneficiaire nomProduit "
        "numeroAMMProduit dateIntervention heureDebut heureFin delaiRentree doseProduitValeur "
        "doseProduitUnite volumeDeBouillie uniteBouillie usageCible modeApplication "
        "surfaceTraitee surfaceUnite numIlot numParcelle codeCommuneInsee coordonneesGps "
        "cultureOepp codeBbch modeDeConduite commentaire"
    )


RENTREE = {
    "delai": "04:30",
    "moment": "2027-05-02T14:05",
    "lieu": "Rang 3",
    "motif": "",
    "mesures": "",
}
CAS = {
    "idTraitement": [({}, {}, "0b9f4a52-6c1e-4f0e-9d3b-2f6f3c1f7a10")],
    "idIntervention": [({}, {}, "7d1c2e88-31a4-4a55-8a0f-51b0a6c9e201")],
    "siretApplicateur": [
        ({}, {}, SIRET_A),
        ({"prestataire_siret": SIRET_ETA}, {}, SIRET_ETA),
    ],
    "siretBeneficiaire": [
        ({}, {}, None),
        ({"prestataire_siret": SIRET_ETA}, {}, SIRET_A),
    ],
    "nomProduit": [({}, {}, "PRODUIT EXEMPLE")],
    "numeroAMMProduit": [({}, {}, "0012345"), ({}, {"amm": None}, None)],
    "dateIntervention": [({}, {}, "02/05/2027")],
    "heureDebut": [({}, {}, None), ({"heure_debut": "08:05"}, {}, "08:05")],
    "heureFin": [({}, {}, None), ({"heure_fin": "23:59"}, {}, "23:59")],
    "delaiRentree": [
        ({}, {}, None),
        ({"rentree": RENTREE}, {}, "04:30"),
        ({"rentree": RENTREE | {"delai": ""}}, {}, None),
    ],
    "doseProduitValeur": [
        ({}, {}, Decimal("2.5")),
        ({}, {"dose": Decimal("0.0001")}, Decimal("0.0001")),
        ({}, {"dose": Decimal("9999.9999")}, Decimal("9999.9999")),
    ],
    "doseProduitUnite": [({}, {}, "kg/ha"), ({}, {"unite": "L/hL"}, "L/hL")],
    "volumeDeBouillie": [({}, {}, None), ({"volume": Decimal("150.25")}, {}, Decimal("150.25"))],
    "uniteBouillie": [({}, {}, None), ({"volume": Decimal("150")}, {}, "L/ha")],
    "usageCible": [({}, {}, "Mildiou(s)"), ({}, {"cible": None}, None)],
    "modeApplication": [({}, {}, "Trt Part.Aer."), ({}, {"mode": None}, None)],
    "surfaceTraitee": [
        ({}, {}, Decimal("1.24")),
        # L'arrondi au centième d'hectare rendrait une petite parcelle nulle.
        ({}, {"surface_traitee_m2": 40}, Decimal("40")),
        ({}, {"surface_traitee_m2": 9_999}, Decimal("9999")),
        ({}, {"surface_traitee_m2": 10_000}, Decimal("1")),
        ({}, {"surface_traitee_m2": 12_350}, Decimal("1.24")),
    ],
    "surfaceUnite": [({}, {}, "ha"), ({}, {"surface_traitee_m2": 9_999}, "m2")],
    "numIlot": [({}, {}, "0012"), ({}, {"ilot": None}, None)],
    "numParcelle": [({}, {}, "001"), ({}, {"numero": None}, None)],
    "codeCommuneInsee": [({}, {}, "2A004"), ({}, {"insee": None}, None)],
    "coordonneesGps": [
        # Seulement sans référence au RPG.
        ({}, {}, None),
        ({}, {"ilot": None, "numero": None}, "47.10000 , 4.80000"),
        (
            {},
            {"ilot": None, "latitude": 44.1234567, "longitude": -0.00004},
            "44.12346 , -0.00004",
        ),
        ({}, {"ilot": None, "latitude": None, "longitude": None}, None),
    ],
    "cultureOepp": [({}, {}, "VITVI")],
    "codeBbch": [
        ({}, {}, None),
        ({"stade": "09"}, {}, "09"),
        ({"stade": "Stade 6"}, {}, "Stade 6"),
    ],
    "modeDeConduite": [({}, {}, "Non"), ({}, {"bio": True}, "Oui")],
    "commentaire": [
        ({}, {}, None),
        ({"commentaire": "Vent faible"}, {}, "Vent faible"),
        (
            {"commentaire": "Vent faible", "rentree": RENTREE},
            {},
            "Vent faible\nRentrée anticipée le 02/05/2027 à 14:05. Lieu : Rang 3.",
        ),
    ],
}


@pytest.mark.parametrize("champ", notice.CHAMPS)
def test_champ_de_la_notice(champ):
    """EXP-3 : présence, format et omission. Un champ ajouté sans cas fait échouer ce test."""
    for intervention, traitement, attendu in CAS[champ]:
        lue = lire(intervention, **traitement)
        assert lue.get(champ) == attendu
        assert (champ in lue) == (attendu is not None)


def test_localisation_partielle_conservee():
    """EXP-5 : sans point ni référence entière, ce qui est connu part quand même."""
    lue = lire(ilot="12", numero=None, latitude=None)
    assert (lue["numIlot"], lue["codeCommuneInsee"]) == ("0012", "2A004")
    assert "numParcelle" not in lue and "coordonneesGps" not in lue


def test_aller_retour_json():
    """EXP-3 : relu, le fichier rend exactement les mêmes valeurs, sans passer par un flottant."""
    lignes = [
        lire({"commentaire": 'Guillemets " et\nligne, œillet ≥ 2'}),
        lire(dose=Decimal("0.1000"), surface_traitee_m2=1),
    ]
    contenu = notice.en_json(lignes).decode("utf-8")
    assert json.loads(contenu, parse_float=Decimal, parse_int=Decimal) == lignes
    assert '"doseProduitValeur": 0.1,' in contenu and '"numeroAMMProduit": "0012345"' in contenu
    assert json.loads(notice.en_json([])) == []


def test_csv_pour_tableur():
    """EXP-3 : toutes les colonnes, zéros de tête gardés, formules neutralisées."""
    formule = '=HYPERLINK("http://exemple.test";"x")'
    contenu = notice.en_csv([lire({"commentaire": formule}, produit="@nom; bis"), lire()])
    assert contenu.startswith(b"\xef\xbb\xbfidTraitement;")
    lues = list(csv.DictReader(io.StringIO(contenu.decode("utf-8-sig")), delimiter=";"))
    assert tuple(lues[0]) == notice.CHAMPS
    assert (lues[0]["commentaire"], lues[0]["nomProduit"]) == (f"'{formule}", "'@nom; bis")
    assert (lues[1]["numIlot"], lues[1]["numeroAMMProduit"]) == ("0012", "0012345")
    assert (lues[1]["doseProduitValeur"], lues[1]["siretBeneficiaire"]) == ("2.5", "")


# --- L'export complet


def ouvrir(registre, periode=PERIODE, compte=None):
    r = (compte or registre.compte).get(
        f"/api/exports/registre.zip?etablissement_id={registre.id}&{periode}"
    )
    assert r.status_code == 200, r.text
    archive = zipfile.ZipFile(io.BytesIO(r.content))
    noms = {n.rpartition(".")[2]: n for n in archive.namelist()}
    pages = PdfReader(io.BytesIO(archive.read(noms["pdf"]))).pages
    return SimpleNamespace(
        reponse=r,
        noms=sorted(noms.values()),
        json=json.loads(archive.read(noms["json"])),
        csv=list(
            csv.DictReader(
                io.StringIO(archive.read(noms["csv"]).decode("utf-8-sig")), delimiter=";"
            )
        ),
        pages=[" ".join(p.extract_text().split()) for p in pages],
    )


def apercu(registre, suite=f"&{PERIODE}"):
    r = registre.compte.get(f"/api/exports?etablissement_id={registre.id}{suite}")
    assert r.status_code == 200, r.text
    return r.json()


def test_export_en_un_clic(registre, connecte_comme):
    """EXP-1 : un ZIP avec les trois fichiers, pour la période et le SIRET, à tout compte."""
    registre.creer(KOCIDE, THIOVIT, parcelles=registre.parcelles[:3], date="2027-05-12")
    avant = registre.creer(date="2027-04-20")
    registre.creer(date="2026-06-01")
    annulee = registre.creer(date="2027-07-01")
    assert registre.annuler(annulee).status_code == 200
    lu = ouvrir(registre, compte=connecte_comme("lecteur"))
    base = f"registre_{SIRET_A}_2027-01-01_2027-12-31"
    assert lu.reponse.headers["content-disposition"] == f'attachment; filename="{base}.zip"'
    assert lu.reponse.headers["cache-control"] == "no-store"
    assert lu.noms == [f"{base}.csv", f"{base}.json", f"{base}.pdf"]
    # Un traitement par produit et par parcelle, du plus ancien au plus récent.
    assert len(lu.json) == len(lu.csv) == 7
    assert lu.json[0]["idIntervention"] == avant["id"]
    assert [x["idTraitement"] for x in lu.json] == [x["idTraitement"] for x in lu.csv]
    assert len({x["idTraitement"] for x in lu.json}) == 7
    assert {x["dateIntervention"] for x in lu.json} == {"20/04/2027", "12/05/2027"}
    seul = ouvrir(registre, "debut=2027-05-12&fin=2027-05-12")
    assert len(seul.json) == 6


def test_export_apres_correction(registre):
    """EXP-1, INT-8 : la dernière version seule, avec les mêmes identifiants."""
    fiche = registre.creer(KOCIDE, THIOVIT)
    avant = {x["nomProduit"]: x["idTraitement"] for x in ouvrir(registre).json}
    ligne = fiche["saisie"]["produits"][0] | {"dose": "2"}
    corrige = registre.corriger(fiche, fiche["saisie"] | {"produits": [ligne]})
    assert corrige.status_code == 200, corrige.text
    (reste,) = ouvrir(registre).json
    assert reste["doseProduitValeur"] == 2
    assert reste["idTraitement"] == avant["KOCIDE 2000"]


def test_pdf_lisible(registre):
    """EXP-2, ADM-6 : établissement, période, traitements par date, pagination, édition."""
    fiche = {
        "siret": SIRET_A,
        "nom": "Domaine <b>d'essai & fils",
        "type": "exploitation",
        "adresse": "1 rue du Pressoir",
        "code_postal": "21190",
        "commune": "Volnay",
        "ville_rcs": "Dijon",
    }
    assert registre.compte.put(f"/api/etablissements/{registre.id}", fiche).status_code == 200
    registre.creer(
        date="2027-06-02", commentaire="Buses <img src='http://exemple.test/x'> ≥ 2 bars"
    )
    for _ in range(12):
        registre.creer(date="2027-04-20", stade="11", parcelles=registre.parcelles)
    lu = ouvrir(registre)
    assert len(lu.pages) > 2
    premiere, tout = lu.pages[0], " ".join(lu.pages)
    for attendu in (
        "Domaine <b>d'essai & fils",
        f"SIRET : {SIRET_A}",
        "Adresse : 1 rue du Pressoir, 21190 Volnay",
        "RCS : Dijon",
        "du 01/01/2027 au 31/12/2027",
        "13 interventions",
    ):
        assert attendu in premiere, premiere
    assert "Téléphone" not in premiere and "incomplet" not in premiere
    for numero, page in enumerate(lu.pages, 1):
        assert f"Page {numero} / {len(lu.pages)}" in page
        assert "Édité le" in page and f"SIRET {SIRET_A}" in page
    assert tout.index("20/04/2027") < tout.index("02/06/2027")
    # Le texte saisi n'est jamais lu comme une balise.
    assert "Buses <img src='http://exemple.test/x'> >= 2 bars" in tout
    assert "THIOVIT JET MICROBILLES" in tout and "2000018" in tout and "BBCH 11" in tout


def test_pdf_textes_tres_longs(registre):
    """EXP-2 : le plus long commentaire admis et des mots sans espace restent imprimables."""
    registre.creer(
        THIOVIT | {"amm": None, "nom": "X" * 200, "cible": "Y" * 100},
        commentaire="Z" * 1000 + "\n" * 999 + "Z",
    )
    assert "Z" in ouvrir(registre).pages[-1] or len(ouvrir(registre).pages) > 1


def test_export_vide(registre):
    lu = ouvrir(registre, "debut=2020-01-01&fin=2020-12-31")
    assert (lu.json, lu.csv) == ([], [])
    assert "Aucun traitement enregistré sur la période." in lu.pages[0]


def test_traitements_incomplets(registre):
    """EXP-4, EXP-5 : chaque lacune est listée, puis exportée et signalée."""
    registre.creer(date="2027-04-20")
    purin = KOCIDE | {"amm": None, "nom": "Purin d'ortie"}
    fiche = registre.creer(purin, THIOVIT, parcelles=registre.parcelles[:2])
    vu = apercu(registre)
    assert (vu["debut"], vu["fin"]) == ("2027-01-01", "2027-12-31")
    assert (vu["interventions"], vu["traitements"], vu["traitements_incomplets"]) == (2, 5, 2)
    (incomplete,) = vu["incompletes"]
    assert incomplete["id"] == fiche["id"]
    assert incomplete["manques"] == ["Purin d'ortie : numéro d'AMM"]
    lu = ouvrir(registre)
    assert len(lu.json) == 5
    assert sum("numeroAMMProduit" not in x for x in lu.json) == 2
    assert "2 traitements sont incomplets." in lu.pages[0]
    assert "manquant" in " ".join(lu.pages).split("Purin d'ortie", 1)[1]


def test_rentree_incomplete(registre):
    """EXP-4, INT-7 : une mention absente touche tous les traitements de l'intervention."""
    registre.creer(KOCIDE, THIOVIT, rentree={"delai": "04:30", "motif": "Palissage"})
    vu = apercu(registre)
    assert vu["traitements_incomplets"] == 2
    assert "lieu de la rentrée anticipée" in vu["incompletes"][0]["manques"]
    assert "lieu : manquant ; motif : Palissage" in " ".join(ouvrir(registre).pages)


def test_localisation_absente_puis_completee(registre, app):
    """EXP-4 : la correction complète une localisation absente, sans toucher aux autres."""
    lieu = {"ilot": None, "numero": None, "insee": None, "longitude": None, "latitude": None}
    choisie = ParcelleCampagne.parcelle_id == registre.parcelles[0]
    with app.state.ecriture.begin() as db:
        connue = db.query(ParcelleCampagne).filter(choisie).first()
        connu = {c: getattr(connue, c) for c in lieu}
        db.execute(update(ParcelleCampagne).where(choisie).values(**lieu))
    fiche = registre.creer(parcelles=registre.parcelles[:2])
    assert apercu(registre)["traitements_incomplets"] == 1
    with app.state.ecriture.begin() as db:
        db.execute(update(ParcelleCampagne).where(choisie).values(**connu))
        autre = ParcelleCampagne.parcelle_id == registre.parcelles[1]
        db.execute(update(ParcelleCampagne).where(autre).values(ilot="999"))
    # Rien ne change tout seul : il faut une correction, qui garde l'ancienne version.
    assert apercu(registre)["traitements_incomplets"] == 1
    assert registre.corriger(fiche, fiche["saisie"]).status_code == 200
    assert apercu(registre)["incompletes"] == []
    assert "0999" not in {x["numIlot"] for x in ouvrir(registre).json}
    assert len(registre.lire(fiche["id"])["versions"]) == 2


def test_periode(registre):
    registre.creer(date="2026-06-01")
    registre.creer(date="2027-05-12")
    assert apercu(registre, "&debut=2026-06-01&fin=2026-06-01")["traitements"] == 1
    assert apercu(registre, "&debut=2026-06-02&fin=2027-05-11")["traitements"] == 0
    for chemin in ("", "/registre.zip"):
        r = registre.compte.get(
            f"/api/exports{chemin}?etablissement_id={registre.id}&debut=2027-02-01&fin=2027-01-01"
        )
        assert (r.status_code, r.json()["champ"]) == (422, "fin")


def test_brouillons_annonces(registre):
    """EXP-4 : un brouillon n'est pas exporté, l'écran le dit."""
    registre.creer()
    for jour, id in (("2027-05-01", "a"), ("", "b"), ("2025-05-01", "c")):
        cle = f"7d1c2e88-31a4-4a55-8a0f-51b0a6c9e20{id}"
        corps = {"etablissement_id": registre.id, "saisie": registre.saisie(date=jour)}
        assert registre.compte.put(f"/api/brouillons/{cle}", corps).status_code == 200
    assert apercu(registre)["brouillons"] == 2


def test_exploitation_inactive_et_prestataire(registre):
    """EXP-1 : le registre d'un établissement fermé se présente encore."""
    registre.creer()
    corps = {"siret": SIRET_A, "nom": "Domaine d'essai", "type": "exploitation", "actif": False}
    assert registre.compte.put(f"/api/etablissements/{registre.id}", corps).status_code == 200
    assert len(ouvrir(registre).json) == 1
    corps = {"siret": SIRET_ETA, "nom": "ETA", "type": "prestataire"}
    eta = registre.compte.post("/api/etablissements", corps).json()["id"]
    assert registre.compte.get(f"/api/exports?etablissement_id={eta}&{PERIODE}").status_code == 422
    assert registre.compte.get(f"/api/exports?etablissement_id=999&{PERIODE}").status_code == 404


def test_valeurs_figees(registre, app):
    """Règle 3 : le SIRET et l'AMM exportés sont ceux du traitement, pas ceux d'aujourd'hui."""
    registre.creer()
    corps = {"siret": SIRET_ETA, "nom": "Nouveau nom", "type": "exploitation"}
    assert registre.compte.put(f"/api/etablissements/{registre.id}", corps).status_code == 200
    lu = ouvrir(registre)
    assert lu.json[0]["siretApplicateur"] == SIRET_A
    assert lu.noms[0].startswith(f"registre_{SIRET_ETA}_")
    with app.state.lecture.begin() as db:
        assert db.query(Traitement).one().id == lu.json[0]["idTraitement"]
