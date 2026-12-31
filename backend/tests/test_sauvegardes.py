"""ADM-3 et ADM-4 : sauvegarde, rotation, restauration, état."""

import shutil
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import cli
from app.domain.rotation import a_conserver
from app.jobs import planificateur
from app.main import creer_app
from app.services import sauvegardes
from tests.conftest import SIRET_A, Navigateur

URL = "/api/etablissements"


def ajouter(navigateur, siret=SIRET_A, nom="Avant"):
    corps = {"siret": siret, "nom": nom, "type": "exploitation"}
    assert navigateur.post(URL, corps).status_code == 201


def test_restauration_complete(reglages, monkeypatch, capsys):
    """Critère de fin de M0 : tout retrouver sur une machine neuve."""
    app = creer_app(reglages)
    with TestClient(app):
        n = Navigateur(app)
        corps = {"identifiant": "claire", "nom": "Claire"}
        corps["mot_de_passe"] = "vendange tardive 2027"
        n.csrf = n.post("/api/initialisation", corps).json()["csrf"]
        ajouter(n)
        nom = n.post("/api/sauvegardes").json()["nom"]
        copie = reglages.dossier_donnees.parent / "cle-usb.db"
        copie.write_bytes(n.get(f"/api/sauvegardes/{nom}").content)
        cookies = dict(n.http.cookies)
        monkeypatch.setenv("REGISTRE_DONNEES", str(reglages.dossier_donnees))
        assert cli.principal(["restaurer", str(copie)]) == 1
        assert "Arrêtez-la" in capsys.readouterr().err

    shutil.rmtree(reglages.dossier_donnees)
    assert cli.principal(["restaurer", str(copie)]) == 0

    app = creer_app(reglages)
    with TestClient(app):
        n = Navigateur(app)
        n.http.cookies.update(cookies)
        assert n.get("/api/session").status_code == 401, "les anciennes sessions sont fermées"
        n.http.cookies.clear()
        assert n.connecter("claire").status_code == 201
        assert [e["siret"] for e in n.get(URL).json()] == [SIRET_A]


def test_restaurer_garde_la_base_remplacee(app, exploitant, reglages, tmp_path):
    ajouter(exploitant)
    source = tmp_path / "ancienne.db"
    shutil.copy(sauvegardes.sauvegarder(reglages, "manuelle").chemin, source)
    ajouter(exploitant, "35600000000001", "Après")
    donnees = tmp_path / "copie"
    # Copie à chaud, journal compris : c'est l'état laissé par un arrêt brutal.
    shutil.copytree(reglages.dossier_donnees, donnees)
    ailleurs = type(reglages)(dossier_donnees=donnees)
    ancienne = sauvegardes.restaurer(ailleurs, source)

    def noms(fichier):
        with sqlite3.connect(fichier) as base:
            return {n for (n,) in base.execute("SELECT nom FROM etablissement")}

    assert noms(ailleurs.base) == {"Avant"}
    assert noms(ancienne.chemin) == {"Avant", "Après"}


def test_restaurer_malgre_une_base_abimee(app, exploitant, reglages, tmp_path):
    bonne = sauvegardes.sauvegarder(reglages, "manuelle").chemin
    ailleurs = type(reglages)(dossier_donnees=tmp_path / "abimee")
    ailleurs.dossier_donnees.mkdir()
    ailleurs.base.write_bytes(b"illisible" * 1000)
    assert sauvegardes.restaurer(ailleurs, bonne) is None
    sauvegardes.verifier(ailleurs.base)
    assert [f.read_bytes()[:9] for f in ailleurs.sauvegardes.glob("abimee_*")] == [b"illisible"]


@pytest.mark.parametrize("cas", ["texte", "autre base", "tronquée", "plus récente", "absente"])
def test_fichiers_refuses(app, reglages, tmp_path, cas):
    fichier = tmp_path / "suspect.db"
    if cas == "texte":
        fichier.write_text("bonjour")
    elif cas == "autre base":
        with sqlite3.connect(fichier) as base:
            base.execute("CREATE TABLE t (x)")
    elif cas != "absente":
        shutil.copy(sauvegardes.sauvegarder(reglages, "manuelle").chemin, fichier)
        if cas == "tronquée":
            fichier.write_bytes(fichier.read_bytes()[:20000])
        else:
            with sqlite3.connect(fichier) as base:
                base.execute("UPDATE alembic_version SET version_num = '9999'")
    ailleurs = type(reglages)(dossier_donnees=tmp_path / "ailleurs")
    with pytest.raises(sauvegardes.SauvegardeInvalide):
        sauvegardes.restaurer(ailleurs, fichier)
    assert not ailleurs.base.exists()


def test_une_seule_instance(app, reglages):
    with pytest.raises(sauvegardes.InstanceActive), TestClient(creer_app(reglages)):
        pass


def test_base_plus_recente_refusee(reglages):
    with TestClient(creer_app(reglages)):
        pass
    with sqlite3.connect(reglages.base) as base:
        base.execute("UPDATE alembic_version SET version_num = '9999'")
    with pytest.raises(RuntimeError, match="plus récente"), TestClient(creer_app(reglages)):
        pass


def test_sauvegarde_avant_migration(reglages, monkeypatch):
    with TestClient(creer_app(reglages)):
        pass
    monkeypatch.setattr("app.main.revision_attendue", lambda: "future")
    with TestClient(creer_app(reglages)):
        pass
    assert [s.motif for s in sauvegardes.lister(reglages)] == ["avant-migration"]


def test_telechargement_limite_au_dossier(exploitant):
    for nom in ("..%2Fregistre.db", "registre.db", "%2Fetc%2Fpasswd"):
        assert exploitant.get(f"/api/sauvegardes/{nom}").status_code == 404


def test_rotation():
    debut = datetime(2027, 1, 1, 3, tzinfo=UTC)
    dates = [debut + timedelta(days=j) for j in range(365 * 8)]
    gardees = a_conserver(dates)
    assert set(dates[-14:]) <= gardees
    assert len({d.strftime("%Y-%m") for d in gardees}) == 12 + 5
    assert {d.year for d in gardees} == set(range(2029, 2035))
    assert a_conserver(dates[:3]) == set(dates[:3])


def test_rotation_epargne_les_sauvegardes_manuelles(app, reglages):
    debut = datetime(2027, 1, 1, 3, tzinfo=UTC)
    sauvegardes.sauvegarder(reglages, "manuelle", debut)
    for jour in range(20):
        sauvegardes.sauvegarder(reglages, "quotidienne", debut + timedelta(days=jour))
    motifs = [s.motif for s in sauvegardes.lister(reglages)]
    assert (motifs.count("quotidienne"), motifs.count("manuelle")) == (14, 1)
    assert {f.stat().st_mode & 0o777 for f in reglages.sauvegardes.iterdir()} == {0o600}


def test_sauvegarde_due():
    def paris(jour, heure):
        return datetime(2027, 7, jour, heure, tzinfo=planificateur.PARIS)

    due = planificateur.sauvegarde_due
    assert due(None, paris(1, 0), 2)
    assert not due(paris(1, 2), paris(1, 23), 2)
    assert not due(paris(1, 2), paris(2, 1), 2)
    assert due(paris(1, 2), paris(2, 9), 2)


def test_etat_signale_un_echec(app, exploitant, reglages, monkeypatch):
    etat = exploitant.get("/api/etat").json()
    assert etat["sauvegarde_ancienne"] and etat["derniere_sauvegarde"] is None

    def disque_plein(*_):
        raise OSError("Disque plein")

    with monkeypatch.context() as m:
        m.setattr(sauvegardes, "_copier", disque_plein)
        assert not planificateur.executer(reglages, app.state.ecriture, datetime.now(UTC))
    assert exploitant.get("/api/etat").json()["erreur_sauvegarde"] == "Disque plein"

    assert planificateur.executer(reglages, app.state.ecriture, datetime.now(UTC))
    etat = exploitant.get("/api/etat").json()
    assert etat["erreur_sauvegarde"] is None and not etat["sauvegarde_ancienne"]
    assert etat["derniere_sauvegarde"]["motif"] == "quotidienne"
