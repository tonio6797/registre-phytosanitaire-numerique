"""PRO-2, PRO-3, PRO-5 : recherche dans le catalogue local."""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import delete, insert

from app.adapters.ephy import catalogue
from app.adapters.ift import doses
from app.api import produits as api
from app.db.models import ConditionEmploi, DoseReference, Produit, Usage
from app.domain.produits import Situation, decouper_usage, encore_utilisable, situation
from app.domain.texte import normaliser
from app.services import produits as service
from tests.faux_ministere import FIXTURES, archive_ephy

URL = "/api/produits"
JOUR = date(2026, 12, 24)


@pytest.fixture
def charge(app, monkeypatch):
    monkeypatch.setattr(api, "_aujourd_hui", lambda: JOUR)
    lu = catalogue.analyser(archive_ephy())
    with app.state.ecriture.begin() as db:
        db.execute(insert(Produit), lu.produits)
        db.execute(insert(Usage), lu.usages)
        db.execute(insert(ConditionEmploi), lu.conditions)
        for campagne in ("2025", "2026"):
            contenu = (FIXTURES / "ift" / f"doses_{campagne}.csv").read_bytes()
            db.execute(insert(DoseReference), doses.analyser(contenu, campagne))
    return app


@pytest.fixture
def chercher(charge):
    def _chercher(texte):
        with charge.state.lecture.begin() as db:
            trouves = service.rechercher(db, texte, JOUR)
        return [p.nom for p in trouves.produits], trouves.approches

    return _chercher


@pytest.mark.parametrize(
    ("saisie", "nom"),
    [
        ("kocide", "KOCIDE 2000"),
        ("bordelaise bouillie", "BOUILLIE BORDELAISE MANICA"),
        ("Bouillïe  Bordelaïse", "BOUILLIE BORDELAISE MANICA"),
        ("okubi", "MILDICUT"),
        ("oidiase 80", "THIOVIT JET MICROBILLES"),
        ("9700401", "KOCIDE 2000"),
        ("97 00 401", "KOCIDE 2000"),
        ("97004", "KOCIDE 2000"),
        ("pottok", "POTTOK"),
        ("cazoflinma", "CAZOFLINMA"),
    ],
)
def test_recherche_exacte(chercher, saisie, nom):
    noms, approches = chercher(saisie)
    # Le même nom en gamme jardin suit, sans prendre la première place.
    assert (noms[0], approches) == (nom, False)
    assert all("JARDIN" in autre for autre in noms[1:])


@pytest.mark.parametrize(
    ("saisie", "nom"),
    [
        ("koside", "KOCIDE 2000"),
        ("bouilie bordelaise", "BOUILLIE BORDELAISE MANICA"),
        ("tiovit", "THIOVIT JET MICROBILLES"),
    ],
)
def test_faute_legere_signalee(chercher, saisie, nom):
    noms, approches = chercher(saisie)
    assert noms[0] == nom
    assert approches


@pytest.mark.parametrize("saisie", ["", "k", "xyzzy", "9700402", "%", "__"])
def test_rien_a_proposer(chercher, saisie):
    """Un AMM faux n'est jamais rapproché d'un autre."""
    assert chercher(saisie) == ([], False)


def test_tout_le_catalogue_vigne_d_abord(chercher):
    """PRO-3 : jardin et produits sans usage vigne se trouvent, après les autres."""
    assert chercher("nemasol") == (["NEMASOL 510"], False)
    noms, _ = chercher("bouillie")
    jardin = noms.index("BOUILLIE BORDELAISE 20 MICRO JARDIN")
    assert noms.index("BOUILLIE BORDELAISE MANICA") < jardin


def test_utilisables_d_abord(chercher):
    noms, _ = chercher("20")
    assert noms.index("NATIVO") < noms.index("MILDICUT")


def test_fiche(charge, connecte_comme):
    lecteur = connecte_comme("lecteur")
    fiche = lecteur.get(f"{URL}/9700401").json()
    assert (fiche["situation"], fiche["utilisable"]) == ("usage_retire", True)
    assert fiche["fin_utilisation"] == "2027-01-15"
    assert fiche["autres_noms"] == ["KOCIDE 35 DF"]
    mildiou = next(u for u in fiche["usages"] if u["cible"] == "Mildiou(s)")
    assert (mildiou["dose"], mildiou["unite"]) == ("3", "kg/ha")
    assert lecteur.get(f"{URL}/0000000").status_code == 404


def test_fiche_doses_de_la_derniere_campagne(charge, exploitant):
    lues = exploitant.get(f"{URL}/2000018").json()["doses_reference"]
    assert {d["campagne"] for d in lues} == {"2026"}
    assert lues[0]["cible"] is None
    assert ("Excoriose", "12.5") in {(d["cible"], d["dose"]) for d in lues}


def test_commerce_parallele_reprend_les_usages_de_reference(charge, exploitant):
    permis = exploitant.get(f"{URL}/2140271").json()
    reference = exploitant.get(f"{URL}/2090063").json()
    assert permis["amm_reference"] == "2090063"
    assert permis["usages"] == reference["usages"] != []


def test_sans_catalogue(exploitant):
    vide = {"catalogue_du": None, "autorises": 0, "total": 0, "approches": False, "produits": []}
    assert exploitant.http.get(URL, params={"q": "kocide"}).json() == vide


def test_doses_exactes(charge):
    """Pas de flottant : l'écriture décimale survit à la base."""
    with charge.state.ecriture.begin() as db:
        db.add(Usage(amm="9700401", libelle="x", etat="x", dose=Decimal("0.10")))
        db.flush()
        db.expire_all()
        assert db.query(Usage).filter_by(libelle="x").one().dose == Decimal("0.1")
        with pytest.raises(Exception, match="décimal"):
            db.add(Usage(amm="9700401", libelle="y", etat="y", dose=0.1))
            db.flush()
        db.rollback()


def test_decouper_usage():
    assert decouper_usage("Vigne*Trt Part.Aer.*Mildiou(s)") == (
        "Vigne",
        "Trt Part.Aer.",
        "Mildiou(s)",
    )
    desherbage = ("Vigne", "Désherbage", "Désherbage")
    assert decouper_usage("Vigne*Désherbage*Cult. Installées") == desherbage
    rejets = "Inhib. suppr. rejets"
    assert decouper_usage(f"Vigne*{rejets}") == ("Vigne", None, rejets)
    assert decouper_usage("Inconnu") == ("Inconnu", None, None)


def test_situation():
    assert situation(True, "autorise") is Situation.AUTORISE
    assert situation(True, "retire") is Situation.USAGE_RETIRE
    assert situation(True, None) is Situation.SANS_USAGE_VIGNE
    assert situation(False, "autorise") is Situation.RETIRE
    assert encore_utilisable(Situation.RETIRE, JOUR, JOUR), "dernier jour compris"
    assert not encore_utilisable(Situation.RETIRE, date(2026, 12, 23), JOUR)
    assert not encore_utilisable(Situation.RETIRE, None, JOUR)


def test_normaliser():
    assert normaliser("  Œïdium-STOP (S) 80 ") == "oeidium stop s 80"


def test_mes_produits(charge, exploitant, connecte_comme):
    """PRO-8 : chacun sa liste, triée par nom, qui survit au remplacement du catalogue."""

    def liste(navigateur=exploitant):
        return [(f["amm"], f["nom"]) for f in navigateur.get(f"{URL}/favoris").json()]

    assert liste() == []
    kocide, nativo = ("9700401", "KOCIDE 2000"), ("2090063", "NATIVO")
    for amm, _ in (nativo, kocide, kocide):
        assert exploitant.put(f"{URL}/{amm}/favori").status_code == 204
    assert liste() == [kocide, nativo]
    assert exploitant.get(f"{URL}/favoris").json()[0]["produit"]["situation"] == "usage_retire"
    lecteur = connecte_comme("lecteur")
    assert liste(lecteur) == []
    assert lecteur.delete(f"{URL}/{nativo[0]}/favori").status_code == 204
    assert liste() == [kocide, nativo], "la liste d'un autre compte ne bouge pas"
    assert exploitant.put(f"{URL}/0000000/favori").status_code == 404

    with charge.state.ecriture.begin() as db:
        db.execute(delete(ConditionEmploi))
        db.execute(delete(Usage).where(Usage.amm == kocide[0]))
        db.execute(delete(Produit).where(Produit.amm == kocide[0]))
    assert liste() == [kocide, nativo]
    assert exploitant.get(f"{URL}/favoris").json()[0]["produit"] is None

    for _ in range(2):
        assert exploitant.delete(f"{URL}/{kocide[0]}/favori").status_code == 204
    assert liste() == [nativo]
