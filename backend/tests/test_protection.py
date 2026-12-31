"""PRO-7 : délai de rentrée et ZNT, d'après E-Phy et l'arrêté du 4 mai 2017."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import update

from app.adapters.ephy import catalogue
from app.adapters.source import SourceInvalide
from app.db.models import ConditionEmploi, ImportLot, Produit, maintenant
from app.domain.protection import (
    delai_rentree,
    fin_de_delai,
    heures_a_garder,
    lire_heures,
    nettoyer_condition,
    vingt_metres_riverains,
)
from app.services import interventions, referentiels, taches
from tests.faux_ministere import archive_ephy
from tests.registre import KOCIDE, NATIVO, THIOVIT


@pytest.mark.parametrize(
    ("texte", "heures"),
    [
        ("48 heures.", 48),
        ("6 heures en plein champ, 8 heures en milieu fermé", 6),
        ("6 heures (non pertinent pour traitement de semences)", 6),
        ("6 heures en application de l'arrêté du 4 mai 2017.", 6),
        ("Non nécessaire.", 0),
        ("Selon le produit phytosanitaire associé, mais au moins 48 heures.", 48),
        ("Selon le produit phytosanitaire associé", 0),
        # À lire, pas à résumer.
        ("Attendre le séchage complet de la zone traitée.", None),
        ("6 jours", None),
        ("24 heures pour l'usage sur vigne.", None),
        ("6 heures pour tous les usages en plein champ à l'exception de la vigne", None),
        ("8 heures pour les applications en milieu fermé (non pertinent en plein champ)", None),
        ("Selon le produit associé, 24 à 48 heures", None),
        ("6 heures puis 12 heures", None),
        ("6 heures ou attendre le séchage complet de la zone traitée", None),
        ("48 heures, ou port de protections appropriées.", None),
        ("48 heures en cohérence avec l'arrêté du 4 mai 2017 pour les autres usages.", None),
        ("6 heures pour les usages en plein champ et 8 heures sous abri.", 6),
        ("48 heures (Non pertinent pour le traitement de semences)", 48),
    ],
)
def test_phrases_d_ephy(texte, heures):
    assert lire_heures(texte) == heures


def test_nettoyer():
    assert nettoyer_condition("Condition:  -  48\u00a0heures ") == "48 heures"
    assert nettoyer_condition("Condition: \u00ad- Non nécessaire.") == "Non nécessaire."


def test_regle_de_l_arrete():
    """Article 3 : 6 heures, 24 ou 48 selon les mentions, ou plus si l'autorisation le dit."""
    assert delai_rentree([], ["H410"]).heures == 6
    assert delai_rentree([], ["H319", "H410"]).heures == 24
    assert delai_rentree([], ["H319", "H361d"]).heures == 48
    assert delai_rentree(["48 heures"], []).heures == 48
    plus_court = delai_rentree(["24 heures"], ["H351"])
    assert plus_court.heures == 48
    assert "vérifiez l'étiquette" in plus_court.explication
    a_lire = delai_rentree(["6 jours"], ["H317"])
    assert (a_lire.heures, a_lire.texte) == (None, "6 jours")
    assert "au moins 48 heures pour H317" in a_lire.explication
    assert delai_rentree(["48 heures", "Selon l'usage"], []).heures is None


def test_changement_d_heure():
    paris = ZoneInfo("Europe/Paris")
    fin = fin_de_delai(datetime(2027, 3, 27, 20, 0, tzinfo=paris), 24)
    assert f"{fin:%d/%m %H:%M}" == "28/03 21:00"


def test_riverains():
    assert vingt_metres_riverains(["H360D"])
    assert not vingt_metres_riverains(["H410", "H361d"])


def test_fiche(registre):
    lire = lambda amm: registre.compte.get(f"/api/produits/{amm}").json()  # noqa: E731
    nativo = lire("2090063")
    assert (nativo["rentree"]["heures"], nativo["rentree"]["texte"]) == (48, "48 heures")
    assert {c["categorie"] for c in nativo["conditions"]} == {
        "Conditions d'emploi du matériel utilisé",
        "Environnement faune",
        "Environnement milieu",
        "Protection de l'opérateur",
        "Protection du travailleur",
    }
    assert any("Gants en nitrile" in c["texte"] for c in nativo["conditions"])
    kabuki = next(u for u in lire("2110101")["usages"] if u["cible"] == "Epamprage")
    znt = [kabuki[f"znt_{x}"] for x in ("aquatique", "arthropodes", "plantes")]
    assert znt == [20, None, 5]
    # Sans phrase dans E-Phy, la mention H319 suffit à fixer 24 heures.
    manica = lire("9300571")
    assert (manica["rentree"]["heures"], manica["rentree"]["texte"]) == (24, None)
    permis = lire("2140271")
    assert (permis["rentree"], permis["conditions"]) == (nativo["rentree"], nativo["conditions"])
    # Sans usage sur vigne, ses conditions ne sont pas chargées : ne rien affirmer.
    assert lire("8900156")["rentree"] is None


def test_pendant_la_saisie(registre):
    assert registre.verifier(THIOVIT)["rentree"] == (
        "Délai de rentrée : 6 heures (THIOVIT JET MICROBILLES)."
    )
    cuve = registre.verifier(THIOVIT, NATIVO, KOCIDE, heure_debut="08:00", heure_fin="10:30")
    assert cuve["rentree"] == (
        "Délai de rentrée : 48 heures (NATIVO). Pas de rentrée avant le 14/05/2027 à 10:30."
    )
    nuit = registre.verifier(THIOVIT, heure_debut="22:00", heure_fin="01:00")
    assert nuit["rentree"].endswith("avant le 13/05/2027 à 07:00.")
    purin = THIOVIT | {"amm": None, "nom": "Purin"}
    inconnu = registre.verifier(THIOVIT, purin, heure_debut="08:00", heure_fin="10:30")
    assert inconnu["rentree"] == (
        "Délai de rentrée : au moins 6 heures (THIOVIT JET MICROBILLES). "
        "L'heure de rentrée de la cuve n'est pas calculée. "
        "Purin : délai inconnu, lisez l'étiquette."
    )


def test_rentrees_en_cours(registre, monkeypatch):
    """ADM-11 : ce qui court encore, ou peut encore courir, faute d'heure ou de délai connu."""

    def a(jour, heure):
        quand = datetime(2027, 5, jour, heure, tzinfo=ZoneInfo("Europe/Paris"))
        monkeypatch.setattr(interventions, "a_present", lambda: quand)
        lues = registre.compte.get(
            f"/api/interventions/rentrees?etablissement_id={registre.id}"
        ).json()
        return {x["id"]: x["message"] for x in lues}

    purin = THIOVIT | {"amm": None, "nom": "Purin"}
    soufre = registre.creer(THIOVIT, heure_debut="08:00", heure_fin="10:30")["id"]
    nativo = registre.creer(NATIVO, heure_debut="08:00", heure_fin="10:30")["id"]
    sans_heure = registre.creer(THIOVIT)["id"]
    inconnu = registre.creer(purin)["id"]
    annule = registre.creer(NATIVO)
    assert registre.annuler(annule).status_code == 200

    midi = a(12, 12)
    assert set(midi) == {soufre, nativo, sans_heure, inconnu}
    assert midi[nativo].endswith("Pas de rentrée avant le 14/05/2027 à 10:30.")
    assert midi[sans_heure].endswith("comptez depuis la fin du traitement.")
    assert "délai inconnu" in midi[inconnu]
    # 6 heures : après 16 h 30, ou 6 heures après minuit si l'heure de fin manque.
    assert set(a(12, 17)) == {nativo, sans_heure, inconnu}
    assert set(a(13, 6)) == {nativo, inconnu}
    # 48 heures, comptées depuis minuit quand rien n'est connu.
    assert set(a(14, 11)) == {inconnu}
    assert a(15, 0) == {}


@pytest.mark.parametrize(
    ("texte", "heures"),
    [
        ("Attendre le séchage complet de la zone traitée.", 48),
        ("6 heures ou attendre le séchage complet", 48),
        ("6 jours", 144),
        ("72 heures, 7 jours pour la vigne", 168),
    ],
)
def test_duree_prudente(texte, heures):
    """ADM-11 : une phrase qui ne se résume pas compte pour la plus longue durée citée."""
    assert heures_a_garder(texte) == heures


def test_rentree_longue_et_cuve_incertaine(app, registre, monkeypatch):
    """ADM-11 : un délai connu de plus de 48 heures n'est pas raccourci par un produit inconnu."""

    def phrase(texte):
        with app.state.ecriture.begin() as db:
            db.execute(
                update(ConditionEmploi)
                .where(ConditionEmploi.amm == NATIVO["amm"], ConditionEmploi.texte == "48 heures")
                .values(texte=texte)
            )

    def en_cours(jour, heure):
        quand = datetime(2027, 5, jour, heure, tzinfo=ZoneInfo("Europe/Paris"))
        monkeypatch.setattr(interventions, "a_present", lambda: quand)
        url = f"/api/interventions/rentrees?etablissement_id={registre.id}"
        return [x["message"] for x in registre.compte.get(url).json()]

    purin = THIOVIT | {"amm": None, "nom": "Purin"}
    # De 22 h à 1 h : le délai court depuis le 13 mai à 1 h.
    registre.creer(NATIVO, purin, heure_debut="22:00", heure_fin="01:00")
    assert en_cours(15, 0)
    assert en_cours(15, 1) == []
    phrase("72 heures")
    (message,) = en_cours(16, 0)
    assert "au moins 72 heures" in message
    assert en_cours(16, 1) == []


def test_rentree_au_passage_a_l_heure_d_hiver(registre, monkeypatch):
    """ADM-11 : la nuit où 2 h revient deux fois, on compare des instants, pas des horloges."""
    monkeypatch.setattr(interventions, "aujourd_hui", lambda: date(2027, 11, 1))
    # Fini à 21 h 30, 19 h 30 UTC : le délai de 6 heures s'arrête à 1 h 30 UTC.
    registre.creer(THIOVIT, date="2027-10-30", heure_debut="20:00", heure_fin="21:30")

    def en_cours(heure, minute):
        quand = datetime(2027, 10, 31, heure, minute, tzinfo=UTC)
        monkeypatch.setattr(
            interventions, "a_present", lambda: quand.astimezone(ZoneInfo("Europe/Paris"))
        )
        url = f"/api/interventions/rentrees?etablissement_id={registre.id}"
        return len(registre.compte.get(url).json())

    # 0 h 45 UTC : 2 h 45, encore à l'heure d'été.
    assert en_cours(0, 45) == 1
    assert en_cours(1, 29) == 1
    assert en_cours(1, 30) == 0


def test_catalogue_pas_encore_relu(app, registre):
    """Après une mise à jour, mieux vaut « inconnu » que 6 heures pour un produit à 48."""
    with app.state.ecriture.begin() as db:
        db.execute(update(Produit).values(mentions=None))
    assert "délai inconnu" in registre.verifier(NATIVO)["rentree"]
    assert registre.compte.get("/api/produits/2090063").json()["rentree"] is None


def test_catalogue_relu_sans_attendre_une_semaine(app):
    taches.noter(app.state.ecriture, taches.EPHY, True, "")
    for analyse, due in ((catalogue.ANALYSE, False), (catalogue.ANALYSE - 1, True)):
        with app.state.ecriture.begin() as db:
            lot = ImportLot(
                source="ephy", empreinte="0" * 64, analyse=analyse, lignes=1, ignorees=0
            )
            db.add(lot)
            db.flush()
            assert ("ephy" in referentiels.sources_dues(db, maintenant())) is due


@pytest.mark.parametrize("avant", ["Délai de rentrée", "Libellé court phrase de risque ", ";H"])
def test_format_change(avant):
    with pytest.raises(SourceInvalide):
        catalogue.analyser(archive_ephy({avant: ";X"}))
