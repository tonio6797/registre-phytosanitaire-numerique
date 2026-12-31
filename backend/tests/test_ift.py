"""Moteur et bilan IFT (IFT-1 à IFT-6), fichiers de campagne (EXP-6, EXP-7)."""

import csv
import io
import json
import os
import urllib.parse
import urllib.request
from dataclasses import replace
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from pypdf import PdfReader
from sqlalchemy import delete, insert, update

from app.adapters.dgal import notice_2026_09 as notice
from app.adapters.ift import doses
from app.adapters.ift.cibles import CORRESPONDANCE
from app.db.models import DoseReference, Intervention, ParcelleCampagne, Produit, Traitement
from app.domain import campagne, ift
from app.domain.ift import Regle, Segment
from tests.faux_ministere import FIXTURES
from tests.registre import KOCIDE, NATIVO, SIRET_A, SPOTLIGHT, THIOVIT

d = Decimal
URL = "/api/ift"
POTTOK = KOCIDE | {"amm": "2180438", "nom": "POTTOK", "cible": None, "dose": "0,1", "unite": "L/ha"}


def lues(annee="2026"):
    return doses.analyser((FIXTURES / "ift" / f"doses_{annee}.csv").read_bytes(), annee)


REFERENCES = [SimpleNamespace(**x) for x in lues()]
CIBLES = {"51": "Excoriose", "64": "Une cible sans dose", "46": "Epamprage", None: None}


def appliquer(amm="2000018", cible="Excoriose", dose="12.5", unite="kg/ha", volume=None, part=100):
    return ift.Application(
        amm=amm,
        dose=None if dose is None else d(dose),
        unite=unite,
        volume=None if volume is None else d(volume),
        cible=cible,
        mode="Trt Part.Aer.",
        surface_traitee_m2=part * 100,
        surface_parcelle_m2=10_000,
    )


def contexte(amm="2000018", **valeurs):
    return ift.Contexte(references=[r for r in REFERENCES if r.amm == amm], **valeurs)


# --- Moteur

# ARCHITECTURE.md §7 : valeurs renvoyées par l'API du ministère, campagne 2026.
CAS = [
    ("2000018", "51", "6.25", "kg/ha", None, 100, "0.5", Regle.CIBLE),
    ("2000018", "51", "25", "kg/ha", None, 100, "2", Regle.CIBLE),
    ("2000018", "51", "5", "kg/hL", "200", 100, "0.8", Regle.CIBLE),
    ("2000018", "51", "1.25", "kg/hL", "2000", 100, "2", Regle.CIBLE),
    ("2000018", "51", "1.25", "kg/hL", None, 100, "1", Regle.SANS_BOUILLIE),
    ("2000018", "51", "6.25", "L/ha", None, 100, "1", Regle.UNITES),
    ("2000018", None, "6.25", "kg/ha", None, 40, "0.2", Regle.CULTURE),
    ("2000018", "64", "6.25", "kg/ha", None, 100, "0.5", Regle.CULTURE),
    ("2000018", None, None, None, None, 100, "1", Regle.SANS_DOSE),
    ("2000327", "46", "0.6", "L/ha", "200", 100, "1", Regle.CIBLE),
    ("9999999", None, "6.25", "kg/ha", None, 100, "1", Regle.SANS_REFERENCE),
]


@pytest.mark.parametrize(("amm", "cible", "dose", "unite", "volume", "part", "attendu", "r"), CAS)
def test_ift1_cas_de_reference(amm, cible, dose, unite, volume, part, attendu, r):
    calcul = ift.calculer(appliquer(amm, CIBLES[cible], dose, unite, volume, part), contexte(amm))
    assert (calcul.valeur, calcul.regle) == (d(attendu), r)


@pytest.mark.skipif(
    not os.environ.get("REGISTRE_ESSAI_API_IFT"), reason="interroge l'API du ministère"
)
@pytest.mark.parametrize(("amm", "cible", "dose", "unite", "volume", "part", "attendu", "r"), CAS)
def test_ift1_api_du_ministere(amm, cible, dose, unite, volume, part, attendu, r):
    """Détecte un changement de règle. Aucune donnée d'un registre n'est envoyée."""
    codes = {nom: code for code, nom in doses.UNITES.items()}
    valeurs = {
        "campagneIdMetier": "2026",
        "cultureIdMetier": doses.VIGNE,
        "typeTraitementIdMetier": "T23",
        "numeroAmmIdMetier": amm,
        "cibleIdMetier": cible,
        "dose": dose,
        "uniteIdMetier": unite and codes[unite],
        "volumeDeBouillie": volume,
        "facteurDeCorrection": part,
    }
    requete = urllib.parse.urlencode({c: v for c, v in valeurs.items() if v is not None})
    adresse = "https://ecoagri.api.agriculture.gouv.fr/ift/v5/api/ift/traitement"
    with urllib.request.urlopen(f"{adresse}?{requete}", timeout=20) as reponse:
        assert json.load(reponse, parse_float=Decimal)["ift"] == d(attendu)


def test_ift1_unites_ephy():
    def valeur(dose, unite, reference, unite_reference, volume=None):
        r = SimpleNamespace(
            type_dose="TC",
            cible=None,
            dose=d(reference),
            unite=unite_reference,
            segment="autres",
            biocontrole=False,
        )
        a = appliquer(dose=dose, unite=unite, volume=volume)
        return ift.calculer(a, ift.Contexte(references=[r])).valeur

    assert valeur("250", "diffuseurs/ha", "500", "unité/ha") == d("0.5")
    assert valeur("500", "g/ha", "2", "kg/ha") == d("0.25")
    assert valeur("1", "mL/m²", "20", "L/ha") == d("0.5")
    assert valeur("0.75", "kg/ha", "0.075", "kg/hL", "200") == 5


def test_ift1_cible_de_nom_different():
    a = appliquer("2000327", "Désherbage", "0.25", "L/ha")
    c = contexte("2000327", cible_ift=CORRESPONDANCE["Désherbage"])
    calcul = ift.calculer(a, c)
    assert (calcul.valeur, calcul.regle) == (d("0.5"), Regle.CIBLE)
    assert ift.remarques(a, calcul, c) == [
        "Dose de référence pour « Adventices », nom IFT de « Désherbage »."
    ]


def test_ift1_plants_et_boutures():
    plants = SimpleNamespace(
        type_dose="TS",
        cible=None,
        dose=d("0.1"),
        unite="kg/hL",
        segment="semences",
        biocontrole=False,
    )
    a = replace(appliquer(dose="0.05", unite="kg/hL"), mode=ift.MODE_PLANTS)
    c = ift.Contexte(references=[plants])
    calcul = ift.calculer(a, c)
    assert (calcul.valeur, calcul.segment) == (d("0.5"), Segment.SEMENCES)
    # En pulvérisation, cette dose ne vaut pas.
    assert ift.calculer(replace(a, mode=None), c).regle == Regle.SANS_REFERENCE
    assert ift.calculer(a, ift.Contexte()).segment == Segment.SEMENCES


def test_ift1_produits_exclus():
    a = appliquer()
    for exclu in (
        ift.Contexte(type_produit="ADJUVANT"),
        ift.Contexte(type_produit="PPP", fonctions=("Répulsif",)),
        ift.Contexte(type_produit="PPP", fonctions=("Taupicide", "Rodenticide")),
    ):
        calcul = ift.calculer(a, exclu)
        assert (calcul.valeur, calcul.segment, calcul.regle) == (None, None, Regle.EXCLU)
        assert ift.operation(a, calcul) == "Hors IFT"
    # La dévitalisation compte en vigne, et un répulsif qui a une dose officielle aussi.
    devitalisation = ift.calculer(a, ift.Contexte(fonctions=("Dévitalisation",)))
    assert (devitalisation.valeur, devitalisation.segment) == (1, Segment.HERBICIDES)
    assert ift.calculer(a, contexte(fonctions=("Répulsif",))).valeur == 1


def test_ift3_segments():
    a = appliquer(amm="2180657", cible="Mildiou(s)")
    assert ift.calculer(a, contexte("2180657")).segment == Segment.FONGICIDES
    # Le biocontrôle prime sur la fonction.
    assert ift.calculer(appliquer(), contexte()).segment == Segment.BIOCONTROLE
    # Sans dose officielle : la cible, puis la fonction, puis « autres ».
    for c, attendu in (
        (ift.Contexte(segment_cible="insecticides", fonctions=("Fongicide",)), "insecticides"),
        (ift.Contexte(fonctions=("Acaricide",)), "insecticides"),
        (ift.Contexte(fonctions=("Subst. Croiss.",)), "autres"),
        (ift.Contexte(), "autres"),
    ):
        assert ift.calculer(a, c).segment == attendu


def test_ift4_operation():
    def texte(**valeurs):
        a = appliquer(**valeurs)
        c = contexte(a.amm)
        return ift.operation(a, ift.calculer(a, c))

    assert texte(dose="6.25", part=80) == "6,25 kg/ha ÷ 12,5 kg/ha × 80 % de la surface = 0,40"
    assert texte(dose="5", unite="kg/hL", volume="200") == (
        "5 kg/hL (soit 10 kg/ha) ÷ 12,5 kg/ha = 0,80"
    )
    assert texte(amm="2000327", cible="Epamprage", dose="0.6", unite="L/ha", volume="200") == (
        "0,6 L/ha ÷ 0,3 L/hL (soit 0,6 L/ha) = 1,00"
    )
    assert texte(amm="9999999") == "1 par convention"
    assert texte(amm="9999999", part=40) == "1 par convention × 40 % de la surface = 0,40"
    assert ift.ecrire_ift(d("0.004")) == "< 0,01"
    assert ift.ecrire_ift(d("0.005")) == "0,01"


def test_ift2_moyenne_ponderee():
    """Guide méthodologique IFT v3, tableaux 6 et 7. Son total de 4,5 additionne des arrondis."""
    h, a = Segment.HERBICIDES, Segment.AUTRES
    parcelles = [
        (70, {h: d("1.5"), a: d("3.8")}),
        (30, {h: d("1.3"), a: d("1.4")}),
        (75, {h: d("1.3"), a: d("3.2")}),
        (25, {h: d("1.4"), a: d("2.6")}),
    ]
    totaux = ift.ponderer(parcelles)
    assert [ift.arrondir(totaux[s], "0.1") for s in (h, a)] == [d("1.4"), d("3.1")]
    # Une parcelle non traitée compte dans la surface.
    assert ift.ponderer([(1, {h: d(2)}), (3, {})]) == {h: d("0.5")}
    assert ift.ponderer([]) == {}


def test_ift1_campagne_de_vendange_a_vendange():
    fins = {2026: date(2026, 9, 12)}
    assert campagne.campagne_de(date(2026, 9, 12), fins) == 2026
    assert campagne.campagne_de(date(2026, 9, 13), fins) == 2027
    # Sans date : 1er novembre.
    assert campagne.campagne_de(date(2027, 10, 31), fins) == 2027
    assert campagne.campagne_de(date(2027, 11, 1), fins) == 2028
    assert campagne.bornes(2027, fins) == (date(2026, 9, 13), date(2027, 10, 31))


def test_ift1_date_propre_a_une_parcelle():
    v = campagne.Vendanges({2026: date(2026, 9, 12)}, {7: {2026: date(2026, 11, 20)}})
    assert campagne.campagne_de(date(2026, 11, 20), v.pour(7)) == 2026
    assert campagne.campagne_de(date(2026, 11, 20), v.pour(8)) == 2027
    # Les autres années, la parcelle suit l'exploitation.
    assert campagne.bornes(2027, v.pour(7)) == (date(2026, 11, 21), date(2027, 10, 31))
    assert v.etendue(2026) == (date(2025, 11, 1), date(2026, 11, 20))
    assert v.etendue(2027) == (date(2026, 9, 13), date(2027, 10, 31))


# --- Bilan


@pytest.fixture
def doses_chargees(app):
    with app.state.ecriture.begin() as db:
        db.execute(insert(DoseReference), lues("2025") + lues("2026"))


@pytest.fixture
def bilan(registre, doses_chargees):
    def lire(annee=None):
        suite = f"&annee={annee}" if annee else ""
        r = registre.compte.get(f"{URL}?etablissement_id={registre.id}{suite}")
        assert r.status_code == 200, r.text
        return r.json()

    return lire


def surfaces(b):
    return {p["id"]: p["surface_m2"] for p in b["parcelles"]}


def test_ift2_ift3_bilan_d_exploitation(registre, bilan):
    a, *_ = registre.parcelles
    registre.creer(THIOVIT, KOCIDE, date="2026-05-12", parcelles=[a])
    b = bilan()
    assert (b["annee"], b["annees"], b["campagne_doses"]) == (2026, [2026], 2026)
    assert (b["debut"], b["fin"]) == ("2025-11-01", "2026-10-31")
    # Un mélange de deux produits compte pour deux traitements.
    traitee = next(p for p in b["parcelles"] if p["id"] == a)
    assert traitee["ift"]["segments"] == {"biocontrole": "0.8000", "fongicides": "0.8333"}
    assert traitee["ift"]["total"] == "1.6333"
    assert len(b["parcelles"]) == len(registre.parcelles)
    part = d(surfaces(b)[a]) / b["surface_m2"]
    assert d(b["ift"]["total"]) == ift.arrondir((d("0.8") + d("2.5") / 3) * part, "0.0001")
    assert b["traitements"] == 2


def test_ift2_surface_partielle(registre, bilan):
    a = registre.parcelles[0]
    registre.creer(THIOVIT, date="2026-05-12", parcelles=[{"id": a, "surface": "50", "unite": "%"}])
    assert next(p for p in bilan()["parcelles"] if p["id"] == a)["ift"]["total"] == "0.4000"


def test_ift2_annulation_et_correction(registre, bilan):
    fiche = registre.creer(THIOVIT, date="2026-05-12")
    corrigee = THIOVIT | {"dose": "12,5"}
    assert registre.corriger(fiche, registre.saisie(corrigee, date="2026-05-12")).status_code == 200
    p = registre.parcelles[0]
    assert next(x for x in bilan()["parcelles"] if x["id"] == p)["ift"]["total"] == "1.0000"
    assert registre.annuler(registre.lire(fiche["id"])).status_code == 200
    b = bilan(2026)
    assert (b["ift"], b["traitements"]) == ({"total": "0.0000", "segments": {}}, 0)


def test_ift5_doses_d_une_autre_campagne(registre, bilan):
    registre.creer(THIOVIT, date="2027-05-12")
    b = bilan()
    assert (b["annee"], b["campagne_doses"]) == (2027, 2026)
    assert b["reserves"][0].startswith("Provisoire : les doses de la campagne 2027")
    # Avant les plus anciennes doses connues : les premières connues, et c'est dit aussi.
    assert bilan(2022)["campagne_doses"] == 2025


def test_ift5_sans_dose_telechargee(registre):
    r = registre.compte.get(f"{URL}?etablissement_id={registre.id}")
    assert r.status_code == 409
    assert "pas encore téléchargées" in r.json()["message"]


def test_ift1_fin_de_vendange(registre, bilan, connecte_comme):
    registre.creer(KOCIDE, date="2026-09-20")
    assert (bilan()["annee"], bilan()["fin_supposee"]) == (2026, True)

    def noter(jour, annee=2026, compte=registre.compte):
        corps = {"etablissement_id": registre.id, "jour": jour}
        return compte.put(f"{URL}/vendanges/{annee}", corps)

    assert noter("2026-09-12").status_code == 204
    # Le cuivre passé après la vendange compte pour l'année suivante.
    b = bilan()
    assert (b["annee"], b["debut"], b["debut_suppose"]) == (2027, "2026-09-13", False)
    assert b["vendanges"] == [
        {"annee": 2026, "jour": "2026-09-12", "propres": []},
        {"annee": 2027, "jour": None, "propres": []},
    ]
    assert not any("2026" in r for r in b["reserves"] if "vendange" in r)
    assert noter("2026-09-20").status_code == 204
    assert bilan()["annee"] == 2026
    assert noter(None).status_code == 204
    assert bilan()["fin_supposee"]
    for jour, annee in (("2025-09-12", 2026), ("2026-05-12", 2026), ("2027-09-12", 2027)):
        assert noter(jour, annee).json()["champ"] == "jour"
    assert noter("2028-09-12", 2028).status_code == 422
    assert noter("2026-09-12", compte=connecte_comme("operateur")).status_code == 403


def test_ift1_vendange_tardive(registre, bilan, connecte_comme):
    """Le même cuivre d'octobre compte pour 2026 sur la parcelle pas encore vendangée."""
    a, b = registre.parcelles[:2]
    registre.creer(KOCIDE, date="2026-10-05", parcelles=[a, b])
    commun = {"etablissement_id": registre.id}
    registre.compte.put(f"{URL}/vendanges/2026", commun | {"jour": "2026-09-12"})
    assert bilan()["annees"] == [2027]

    def noter(jour, parcelles=(), compte=registre.compte, **suite):
        corps = commun | {"jour": jour, "parcelles": list(parcelles)} | suite
        return compte.put(f"{URL}/vendanges/2026/parcelles", corps)

    def propres():
        r = registre.compte.get(f"{URL}/vendanges/2026?etablissement_id={registre.id}")
        return {x["jour"]: [p["id"] for p in x["parcelles"]] for x in r.json()["propres"]}

    def traitees(annee):
        return [p["id"] for p in bilan(annee)["parcelles"] if p["traitements"]]

    assert noter("2026-11-20", [b]).status_code == 204
    assert propres() == {"2026-11-20": [b]}
    assert bilan()["annees"] == [2027, 2026]
    assert (traitees(2026), traitees(2027)) == ([b], [a])
    # La comparaison et les fichiers suivent la même règle.
    r = registre.compte.get(f"{URL}/campagnes?etablissement_id={registre.id}").json()
    assert all(float(c["ift"]["total"]) > 0 for c in r)
    assert [len(enquete(registre, n)) for n in (2026, 2027)] == [1, 1]
    lu = bilan(2026)
    assert (lu["debut"], lu["fin"]) == ("2025-11-01", "2026-09-12")
    assert "Fin de vendange 2026 le 20/11/2026 pour 1 parcelle." in lu["reserves"]
    detail = registre.compte.get(
        f"{URL}/parcelles/{b}?etablissement_id={registre.id}&annee=2026"
    ).json()
    assert (detail["debut"], detail["fin"]) == ("2025-11-01", "2026-11-20")
    pdf = PdfReader(io.BytesIO(telecharger(registre, "bilan.pdf").content))
    texte = " ".join(p.extract_text() for p in pdf.pages)
    assert "Campagne de cette parcelle : du 01/11/2025 au 20/11/2026." in texte

    # Modifier : la parcelle décochée reprend la date de l'exploitation.
    assert noter("2026-11-25", [a], remplace="2026-11-20").status_code == 204
    assert propres() == {"2026-11-25": [a]}
    assert (traitees(2026), traitees(2027)) == ([a], [b])
    # Une date vidée par mégarde n'efface rien.
    assert noter(None, [a], remplace="2026-11-25").json()["champ"] == "jour"
    assert noter(None, remplace="2026-11-25").status_code == 204
    assert (propres(), bilan()["annees"]) == ({}, [2027])

    assert noter("2026-11-20").json()["message"] == "Choisissez au moins une parcelle."
    assert noter(None, [a]).json()["champ"] == "jour"
    assert noter("2025-11-20", [a]).json()["champ"] == "jour"
    assert noter("2026-11-20", [999]).status_code == 422
    assert noter("2026-11-20", [a], compte=connecte_comme("operateur")).status_code == 403


def test_ift1_dates_propres_partout(registre, bilan):
    """Si chaque parcelle a sa date, l'hypothèse du 1er novembre ne sert plus."""
    registre.creer(KOCIDE, date="2026-05-12")
    corps = {"etablissement_id": registre.id, "jour": "2026-09-12"}
    corps["parcelles"] = registre.parcelles
    assert registre.compte.put(f"{URL}/vendanges/2026/parcelles", corps).status_code == 204
    b = bilan()
    assert (b["debut_suppose"], b["fin_supposee"]) == (True, False)


def test_ift4_detail_d_une_parcelle(registre, bilan):
    a = registre.parcelles[0]
    registre.creer(SPOTLIGHT, POTTOK, date="2026-05-12", volume="150", parcelles=[a])
    r = registre.compte.get(f"{URL}/parcelles/{a}?etablissement_id={registre.id}&annee=2026")
    spotlight, pottok = r.json()["calculs"]
    assert spotlight["ift"] == "1.0000"
    assert spotlight["operation"] == "0,3 L/hL ÷ 0,3 L/hL = 1,00"
    assert spotlight["remarques"] == ["Dose de référence pour « Epamprage »."]
    assert (pottok["ift"], pottok["segment"], pottok["operation"]) == (None, None, "Hors IFT")
    b = bilan()
    assert (b["hors_ift"], b["par_convention"]) == (["POTTOK"], 0)
    inconnue = f"{URL}/parcelles/999?etablissement_id={registre.id}&annee=2026"
    assert registre.compte.get(inconnue).status_code == 404


def test_ift1_permis_de_commerce_parallele(app, registre, bilan):
    """L'API officielle cherche le numéro du permis, pas celui du produit français."""
    permis = NATIVO | {"amm": "2140271", "nom": "CAZOFLINMA"}
    registre.creer(permis, date="2026-05-12")
    assert bilan()["par_convention"] == 1
    with app.state.ecriture.begin() as db:
        propres = [x | {"amm": "2140271"} for x in lues() if x["amm"] == "2090063"]
        db.execute(insert(DoseReference), propres)
    assert bilan()["par_convention"] == 0


def test_ift2_parcelle_sans_surface(app, registre, bilan):
    a = registre.parcelles[0]
    registre.creer(THIOVIT, date="2026-05-12", parcelles=[a])
    with app.state.ecriture.begin() as db:
        db.execute(update(Traitement).values(surface_parcelle_m2=None))
    detail = registre.compte.get(
        f"{URL}/parcelles/{a}?etablissement_id={registre.id}&annee=2026"
    ).json()["calculs"][0]
    assert detail["ift"] == "0.8000"
    assert "Surface de la parcelle inconnue" in detail["remarques"][-1]


def test_ift2_sans_aucune_surface(app, registre, bilan):
    """Une moyenne impossible n'est pas un IFT nul."""
    a = registre.parcelles[0]
    registre.creer(THIOVIT, date="2026-05-12", parcelles=[a])
    sans = dict.fromkeys(("surface_contour_m2", "surface_saisie_m2", "surface_admissible_ares"))
    with app.state.ecriture.begin() as db:
        db.execute(update(ParcelleCampagne).values(sans))
    b = bilan()
    assert (b["ift"], b["traitements"]) == (None, 1)
    assert next(p for p in b["parcelles"] if p["id"] == a)["ift"]["total"] == "0.8000"
    assert any("sans surface" in r for r in b["reserves"])
    r = registre.compte.get(f"{URL}/campagnes?etablissement_id={registre.id}").json()
    assert [c["ift"] for c in r] == [None]
    pdf = PdfReader(io.BytesIO(telecharger(registre, "bilan.pdf").content))
    assert "IFT de l'exploitation : non calculable" in pdf.pages[0].extract_text()


def test_ift2_campagne_anterieure_au_parcellaire(registre, bilan):
    registre.creer(THIOVIT, date="2025-05-12")
    b = bilan()
    assert (b["annee"], b["parcellaire_de"]) == (2025, 2026)
    assert len(b["parcelles"]) == len(registre.parcelles)
    assert any("parcellaire 2026" in r for r in b["reserves"])


def test_ift6_campagnes(registre, bilan):
    for jour in ("2025-05-12", "2026-05-12", "2026-11-12"):
        registre.creer(THIOVIT, date=jour, parcelles=registre.parcelles)
    r = registre.compte.get(f"{URL}/campagnes?etablissement_id={registre.id}").json()
    assert [(c["annee"], c["campagne_doses"], c["ift"]["total"]) for c in r] == [
        (2027, 2026, "0.8000"),
        (2026, 2026, "0.8000"),
        (2025, 2025, "0.8000"),
    ]


# --- Fichiers


def telecharger(registre, nom, annee=2026):
    r = registre.compte.get(f"{URL}/{nom}?etablissement_id={registre.id}&annee={annee}")
    assert r.status_code == 200, r.text
    return r


def test_exp7_bilan_pdf(registre, bilan):
    produit = THIOVIT | {"amm": None, "nom": "Purin <b>d'ortie"}
    registre.creer(THIOVIT, produit, POTTOK, date="2026-05-12")
    r = telecharger(registre, "bilan.pdf")
    assert f"ift_{SIRET_A}_2026.pdf" in r.headers["content-disposition"]
    texte = " ".join(
        " ".join(p.extract_text() for p in PdfReader(io.BytesIO(r.content)).pages).split()
    )
    for attendu in (
        "Bilan IFT de la campagne 2026",
        "10 kg/ha ÷ 12,5 kg/ha = 0,80",
        "Purin <b>d'ortie",
        "1 par convention",
        "Produits qui n'entrent pas dans l'IFT : POTTOK.",
        "la campagne change au 1er novembre, par hypothèse",
        "pas l'IFT signé par le ministère",
    ):
        assert attendu in texte, attendu


def test_exp7_bilan_csv(registre, bilan):
    a = registre.parcelles[0]
    registre.creer(THIOVIT, date="2026-05-12", parcelles=[a])
    texte = telecharger(registre, "bilan.csv").content.decode("utf-8-sig")
    lignes = list(csv.DictReader(io.StringIO(texte), delimiter=";"))
    # Une parcelle non traitée a sa ligne : elle compte dans la moyenne.
    assert len(lignes) == len(registre.parcelles)
    traitee = next(x for x in lignes if x["date"])
    assert (traitee["ift"], traitee["segment"]) == ("0,8000", "Biocontrôle")
    assert traitee["numeroAMM"] == "2000018"
    somme = sum(
        d(x["ift"].replace(",", ".")) * d(x["surfaceParcelleAres"].replace(",", "."))
        for x in lignes
    )
    surface = d(bilan()["surface_m2"]) / 100
    assert abs(somme / surface - d(bilan()["ift"]["total"])) < d("0.0001")


def enquete(registre, annee=2026):
    return json.loads(telecharger(registre, "enquete.json", annee).content, parse_float=Decimal)


def test_exp6_enquete(app, registre, bilan):
    a = registre.parcelles[0]
    registre.creer(THIOVIT, date="2026-05-12", parcelles=[{"id": a, "surface": "50", "unite": "%"}])
    assert bilan()["manques_enquete"] == ["1 traitement sans numéro PACAGE"]
    with app.state.ecriture.begin() as db:
        db.execute(update(Intervention).values(pacage="012345678"))
        db.execute(update(Traitement).values(surface_parcelle_m2=15_000, surface_traitee_m2=7_500))
    assert bilan()["manques_enquete"] == []
    (lu,) = enquete(registre)
    assert lu["campagne"] == 2026
    assert lu["pacage"] == "012345678"
    assert (lu["surface"], lu["surfaceTraitee"], lu["surfaceUnite"]) == (d("1.5"), d("0.75"), "ha")
    assert lu["partSurfaceTraitee"] == 50
    assert lu["usageCible"] == "Oïdium(s)"
    assert lu["destinationCulture"] == "raisin de cuve"
    assert lu["siretBeneficiaire"] == SIRET_A
    assert "modeDeCulture" not in lu
    assert list(lu) == [c for c in notice.CHAMPS_ENQUETE if c in lu]


def test_exp6_petites_surfaces(app, registre, bilan):
    registre.creer(THIOVIT, date="2026-05-12")
    for totale, traitee, attendu in (
        (4_000, 40, (4_000, 40, "m2", 1)),
        (15_000, 40, (15_000, 40, "m2", 0)),
        (None, 40, (None, 40, "m2", None)),
    ):
        with app.state.ecriture.begin() as db:
            db.execute(
                update(Traitement).values(surface_parcelle_m2=totale, surface_traitee_m2=traitee)
            )
        (lu,) = enquete(registre)
        champs = ("surface", "surfaceTraitee", "surfaceUnite", "partSurfaceTraitee")
        assert tuple(lu.get(c) for c in champs) == attendu


def test_exp6_suit_la_campagne(registre, bilan):
    registre.creer(THIOVIT, date="2026-11-12")
    assert enquete(registre, 2026) == []
    assert len(enquete(registre, 2027)) == 1


def test_ift3_produit_sorti_du_catalogue(app, registre, bilan):
    """Le registre survit au catalogue : la cible donne encore le segment."""
    registre.creer(KOCIDE, date="2026-05-12")
    with app.state.ecriture.begin() as db:
        db.execute(update(Produit).values(fonctions=None))
        db.execute(delete(DoseReference).where(DoseReference.amm == KOCIDE["amm"]))
    assert list(bilan()["ift"]["segments"]) == ["fongicides"]
