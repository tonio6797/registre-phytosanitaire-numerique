"""PRO-1, PRO-5, IFT-1, PAR-12, ADM-4 : chargement des référentiels officiels."""

import threading
import zipfile
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.adapters import dgal_references
from app.adapters.communes import livrees
from app.adapters.ephy import catalogue
from app.adapters.ift import doses
from app.adapters.source import SourceInvalide
from app.config import Reglages, lire_reglages
from app.db.models import DoseReference, ImportLot, Produit, Usage, maintenant
from app.services import communes, referentiels
from tests.faux_ministere import FIXTURES, archive_ephy, creer_serveur, liste_communes, reponses

SYNCHRONISATION = "/api/referentiels/synchronisation"


@pytest.fixture
def officiel():
    """Contenus servis, modifiables pendant le test."""
    contenus = reponses()
    serveur = creer_serveur(contenus)
    threading.Thread(target=serveur.serve_forever, args=(0.01,), daemon=True).start()
    contenus["adresse"] = f"http://127.0.0.1:{serveur.server_port}"
    yield contenus
    serveur.shutdown()
    serveur.server_close()


@pytest.fixture
def reglages(tmp_path, officiel):
    adresse = officiel["adresse"]
    return Reglages(
        dossier_donnees=tmp_path / "data",
        planificateur_actif=False,
        adresse_ephy=f"{adresse}/ephy",
        adresse_ift=f"{adresse}/ift",
        adresse_communes=f"{adresse}/communes",
    )


def synchroniser(app):
    app.state.synchroniseur.lancer()
    app.state.synchroniseur.attendre(20)


def compter(app, modele):
    with app.state.lecture.begin() as db:
        return db.scalar(select(func.count()).select_from(modele))


def etat(exploitant):
    lu = exploitant.get("/api/etat").json()
    return {r["source"]: r for r in lu["referentiels"]}


def test_premiere_synchronisation(app, exploitant):
    assert [r["lignes"] for r in etat(exploitant).values()] == [0, 0, 0]
    assert exploitant.post(SYNCHRONISATION).status_code == 202
    app.state.synchroniseur.attendre(20)
    lus = etat(exploitant)
    assert lus["ephy"]["publie_le"] == "2026-12-23"
    assert (lus["ephy"]["lignes"], lus["ephy"]["ignorees"]) == (13, 1)
    assert lus["ift"]["campagnes"] == ["2026", "2025"]
    assert lus["communes"]["lignes"] == 34_969
    assert all(r["erreur"] is None and r["verifie_le"] for r in lus.values())


def test_fichier_inchange_non_recharge(app):
    synchroniser(app)
    synchroniser(app)
    assert compter(app, ImportLot) == 4
    with app.state.lecture.begin() as db:
        lot = referentiels.dernier_lot(db, "ephy")
        assert lot.verifie_le > lot.importe_le


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (None, "téléchargement a échoué"),
        (b"<html>Maintenance</html>", "pas l'archive"),
        (archive_ephy()[:3000], "pas l'archive"),
        (archive_ephy({"numero AMM": "amm"}), "Colonnes absentes du fichier : numero AMM"),
        (archive_ephy({"Vigne*": "Pommier*", "Adjuvants*": "Pommier*"}), "aucun produit"),
        (archive_ephy({"AUTORISE": "SUSPENDU"}), "inconnu : « SUSPENDU »"),
        (archive_ephy({"15/01/2027": "2027-01-15"}), "le format a changé"),
        (archive_ephy({"Vigne*Trt Part.Aer.*Mildiou": "Pommier*x*y"}), "semble incomplet"),
    ],
)
def test_echec_garde_les_anciennes_donnees(app, exploitant, officiel, contenu, message):
    synchroniser(app)
    avant = compter(app, Produit), compter(app, Usage), etat(exploitant)["ephy"]["verifie_le"]
    officiel["/ephy"] = contenu
    synchroniser(app)
    ephy = etat(exploitant)["ephy"]
    assert message in ephy["erreur"]
    assert (compter(app, Produit), compter(app, Usage), ephy["verifie_le"]) == avant
    assert exploitant.get("/api/produits/9700401").status_code == 200
    # Le retour du bon fichier efface l'erreur.
    officiel["/ephy"] = archive_ephy()
    synchroniser(app)
    assert etat(exploitant)["ephy"]["erreur"] is None


def test_une_source_en_panne_n_arrete_pas_l_autre(app, exploitant, officiel):
    officiel["/ephy"] = None
    synchroniser(app)
    lus = etat(exploitant)
    assert lus["ephy"]["erreur"] and lus["ephy"]["lignes"] == 0
    assert lus["ift"]["erreur"] is None and lus["ift"]["lignes"] > 0


def test_campagne_retiree_de_la_source_conservee(app, officiel):
    synchroniser(app)
    officiel["/ift/campagnes"] = b'[{"idMetier": "2026"}]'
    synchroniser(app)
    with app.state.lecture.begin() as db:
        campagnes = set(db.scalars(select(DoseReference.campagne)))
    assert campagnes == {"2025", "2026"}


def test_echeances(app):
    synchroniser(app)
    with app.state.lecture.begin() as db:
        assert referentiels.sources_dues(db, maintenant()) == []
        assert referentiels.sources_dues(db, maintenant() + timedelta(days=8)) == ["ephy", "ift"]
        # PAR-12 : les communes, une fois par mois.
        dues = referentiels.sources_dues(db, maintenant() + timedelta(days=31))
        assert dues == ["ephy", "ift", "communes"]


def test_reprise_une_heure_apres_un_echec(app, officiel):
    officiel["/ephy"] = None
    synchroniser(app)
    with app.state.lecture.begin() as db:
        assert referentiels.sources_dues(db, maintenant()) == []
        assert referentiels.sources_dues(db, maintenant() + timedelta(hours=2)) == ["ephy"]


def nom_propose(exploitant, texte):
    return [(c["insee"], c["nom"]) for c in exploitant.get(f"/api/communes?q={texte}").json()]


def test_liste_livree_avant_la_premiere_mise_a_jour(app, exploitant, liste_livree, officiel):
    """PAR-12 : sans réseau, la liste livrée avec l'application sert toujours."""
    officiel["/communes"] = None
    synchroniser(app)
    assert "téléchargement a échoué" in etat(exploitant)["communes"]["erreur"]
    assert nom_propose(exploitant, "21054") == [("21054", "Beaune")]


def test_communes_mises_a_jour(app, exploitant, liste_livree, officiel):
    """PAR-12 : noms et codes nouveaux proposés ; une commune disparue garde son nom, sans plus."""
    assert nom_propose(exploitant, "21054") == [("21054", "Beaune")]
    nouvelle = {"nom": "Beaune-la-Neuve", "code": "21999", "codesPostaux": ["21999"]}
    officiel["/communes"] = liste_communes({"21054": None, "21999": nouvelle})
    synchroniser(app)
    assert nom_propose(exploitant, "21054") == []
    assert nom_propose(exploitant, "beaune la neuve") == [("21999", "Beaune-la-Neuve")]
    assert nom_affiche(app, "21054") == "Beaune"
    # Le nom reste après une autre mise à jour, et la commune peut revenir.
    officiel["/communes"] = liste_communes({"21054": None})
    synchroniser(app)
    assert (nom_affiche(app, "21054"), nom_affiche(app, "21999")) == ("Beaune", "Beaune-la-Neuve")
    officiel["/communes"] = liste_communes()
    synchroniser(app)
    assert nom_propose(exploitant, "21054") == [("21054", "Beaune")]


def nom_affiche(app, insee):
    with app.state.lecture.begin() as db:
        return communes.noms(db, [insee, None]).get(insee)


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (b"<html>Maintenance</html>", "illisible"),
        (liste_communes()[:5000], "illisible"),
        (b"{}", "aucune commune"),
        (b"[]", "aucune commune"),
        (b"[1]", "le format a chang"),
        (liste_communes({"21054": {"nom": "Beaune", "code": 21054, "codesPostaux": []}}), "21054"),
        (liste_communes({"21054": {"nom": "Beaune", "code": "21054"}}), "21054"),
        (liste_communes({"x": {"nom": "B", "code": "21054", "codesPostaux": []}}), "deux fois"),
        (liste_communes({c.insee: None for c in livrees()[:10_000]}), "semble incomplet"),
    ],
)
def test_communes_refusees(app, exploitant, liste_livree, officiel, contenu, message):
    """PAR-12 : une liste douteuse est refusée, et la précédente reste."""
    officiel["/communes"] = contenu
    synchroniser(app)
    lu = etat(exploitant)["communes"]
    assert message in lu["erreur"] and lu["lignes"] == 0
    assert nom_propose(exploitant, "21054") == [("21054", "Beaune")]


def test_lecture_ephy():
    lu = catalogue.analyser(archive_ephy())
    produits = {p["amm"]: p for p in lu.produits}
    assert lu.ignores == 1, "le mélange 2190686/2161101"
    assert "2090141" in produits, "AMM précédé d'une espace dans la source"
    kocide = produits["9700401"]
    assert (kocide["autorise"], kocide["usage_vigne"]) == (True, "retire")
    assert kocide["fin_utilisation"] == date(2027, 1, 15)
    assert produits["8900156"]["usage_vigne"] is None
    permis = produits["2140271"]
    assert (permis["type"], permis["amm_reference"]) == ("PCP", "2090063")
    assert permis["usage_vigne"] == produits["2090063"]["usage_vigne"] == "autorise"
    usages = {(u["amm"], u["cible"]): u for u in lu.usages}
    assert usages["9700401", "Mildiou(s)"]["dose"] == Decimal("3.0")
    assert usages["9700401", "Mildiou(s)"]["mode"] == "Trt Part.Aer."
    assert not any(amm == "8900156" for amm, _ in usages), "usage hors vigne écarté"


def test_archive_sans_un_fichier(tmp_path):
    chemin = tmp_path / "a.zip"
    with zipfile.ZipFile(chemin, "w") as archive:
        archive.writestr(catalogue.PRODUITS, "x")
    with pytest.raises(SourceInvalide, match="produits_usages_utf8.csv manque"):
        catalogue.analyser(chemin.read_bytes())


def test_lecture_ift():
    contenu = (FIXTURES / "ift" / "doses_2026.csv").read_bytes()
    lues = {(d["amm"], d["cible_id"]): d for d in doses.analyser(contenu, "2026")}
    excoriose = lues["2000018", "51"]
    assert (excoriose["dose"], excoriose["unite"]) == (Decimal("12.5"), "kg/ha")
    assert (excoriose["segment"], excoriose["biocontrole"]) == ("fongicides", True)
    assert lues["2000018", None]["cible"] is None, "dose à la culture"
    for avant, apres, message in (
        ("\t1194\t", "\t1195\t", "ne porte pas sur la vigne"),
        ("\tU1\t", "\tU99\t", "Unité inconnu"),
        ("\tS5\t", "\tS9\t", "Segment inconnu"),
        ("Dose_ref", "Dose", "Colonnes absentes"),
    ):
        with pytest.raises(SourceInvalide, match=message):
            doses.analyser(contenu.decode().replace(avant, apres).encode(), "2026")
    with pytest.raises(SourceInvalide):
        doses.analyser(contenu, "2025")


@pytest.mark.parametrize("contenu", [b"<html>", b"{}", b"[]", b'[{"idMetier": "x"}]', b"[1]"])
def test_campagnes_illisibles(contenu):
    with pytest.raises(SourceInvalide):
        doses.lire_campagnes(contenu)


def test_references_dgal():
    """INT-3 : 43 stades et 7 stades principaux pour la vigne."""
    codes = [s.code for s in dgal_references.stades_vigne()]
    assert sum(c.isdecimal() and len(c) == 2 for c in codes) == 43
    assert sum(c.startswith("Stade ") for c in codes) == 7
    assert len(codes) == len(set(codes)) == 50
    assert codes[1] == "00", "le zéro de tête est gardé"
    [vigne] = [c for c in dgal_references.cultures() if c.code_oepp == "VITVI"]
    assert (vigne.code_dgal, vigne.nom) == ("27001", "Vigne")


def test_adresses_reglables(monkeypatch):
    monkeypatch.setenv("REGISTRE_ADRESSE_IFT", "https://ift.test/v6/")
    assert lire_reglages().adresse_ift == "https://ift.test/v6"
    assert "data.gouv.fr" in lire_reglages().adresse_ephy
    monkeypatch.setenv("REGISTRE_ADRESSE_EPHY", "file:///etc/passwd")
    with pytest.raises(ValueError):
        lire_reglages()
