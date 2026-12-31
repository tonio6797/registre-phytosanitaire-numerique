import dataclasses
import gzip

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.db.base import creer_moteur, migrer
from app.db.models import Base
from app.main import creer_app
from app.services import communes, etablissements, referentiels, sauvegardes


def test_migrations_egales_aux_modeles(app):
    with app.state.lecture.begin() as db:
        contexte = MigrationContext.configure(db.connection(), opts={"compare_type": True})
        assert compare_metadata(contexte, Base.metadata) == []


def test_mise_a_jour_garde_les_donnees(reglages):
    """ADM-3, ADM-6 : une base de la première version est sauvegardée puis complétée."""
    reglages.dossier_donnees.mkdir()
    moteur = creer_moteur(reglages.base)
    migrer(moteur, "0001")
    with moteur.execution_options(ecriture=True).begin() as connexion:
        connexion.execute(
            text(
                "INSERT INTO etablissement (siret, nom, type, actif, cree_le) VALUES "
                "('73282932000074', 'Domaine', 'exploitation', 1, '2026-12-24 10:00:00')"
            )
        )
    moteur.dispose()
    app = creer_app(reglages)
    with TestClient(app), app.state.lecture.begin() as db:
        etablissement = etablissements.lister(db)[0]
        assert (etablissement.nom, etablissement.adresse) == ("Domaine", None)
    assert [s.motif for s in sauvegardes.lister(reglages)] == ["avant-migration"]


def test_reglages_sqlite(app):
    with app.state.ecriture.begin() as db:
        assert db.scalar(text("PRAGMA foreign_keys")) == 1
        assert db.scalar(text("PRAGMA synchronous")) == 2
        assert db.scalar(text("PRAGMA journal_mode")) == "wal"


def test_communes_deja_chargees_restent_cherchables(reglages):
    """PAR-5 : la migration prépare la recherche, sans attendre la mise à jour mensuelle."""
    reglages.dossier_donnees.mkdir()
    moteur = creer_moteur(reglages.base)
    migrer(moteur, "0008")
    with moteur.execution_options(ecriture=True).begin() as connexion:
        connexion.execute(
            text(
                "INSERT INTO commune (insee, nom, codes_postaux, actuelle) VALUES "
                "('33394', 'St-Émilion', '33330', 1), ('21054', 'Beaune', '21200', 0)"
            )
        )
    moteur.dispose()
    app = creer_app(reglages)
    with TestClient(app), app.state.lecture.begin() as db:
        # Une liste déjà en place n'est pas remplacée par celle livrée.
        referentiels.installer_communes(app.state.ecriture)
        assert [c.insee for c in communes.chercher(db, "saint emi")] == ["33394"]
        assert communes.chercher(db, "beaune") == []
        assert communes.noms(db, ["21054"]) == {"21054": "Beaune"}


def test_int13_les_traitements_deja_enregistres_recoivent_un_numero(reglages):
    """INT-13 : par exploitation et par campagne, dans l'ordre d'enregistrement, annulés compris."""
    reglages.dossier_donnees.mkdir()
    moteur = creer_moteur(reglages.base)
    migrer(moteur, "0014")
    with moteur.execution_options(ecriture=True).begin() as connexion:
        for id, siret in ((1, "73282932000074"), (2, "44306184100047")):
            connexion.execute(
                text(
                    "INSERT INTO etablissement (id, siret, nom, type, actif, cree_le) VALUES "
                    f"({id}, '{siret}', 'Domaine', 'exploitation', 1, '2026-12-24 10:00:00')"
                )
            )
        connexion.execute(
            text("INSERT INTO fin_vendange VALUES (1, 2025, '2025-09-20')"),
        )
        for id, domaine, statut, jour, cree in (
            ("c", 1, "enregistre", "2026-05-01", "2026-12-27"),
            ("a", 1, "enregistre", "2026-06-01", "2026-12-25"),
            ("b", 1, "annule", "2026-04-01", "2026-12-26"),
            ("d", 2, "enregistre", "2026-04-01", "2026-12-28"),
            ("e", 1, "enregistre", "2025-09-20", "2026-12-29"),
            # Après la vendange notée, ou après le 31 octobre : campagne suivante.
            ("f", 1, "enregistre", "2025-09-21", "2026-12-30"),
            ("g", 2, "enregistre", "2025-10-31", "2026-12-30"),
            ("h", 2, "annule", "2025-11-01", "2026-12-31"),
        ):
            connexion.execute(
                text(
                    "INSERT INTO intervention (id, etablissement_id, statut, version, jour, "
                    "exploitation_siret, exploitation_nom, cree_le) VALUES "
                    f"('{id}', {domaine}, '{statut}', 1, '{jour}', '1', 'D', '{cree} 10:00:00')"
                )
            )
    moteur.dispose()
    app = creer_app(reglages)
    with TestClient(app):
        with app.state.lecture.begin() as db:
            lus = db.execute(
                text("SELECT id, campagne, numero FROM intervention ORDER BY id")
            ).all()
        assert [tuple(x) for x in lus] == [
            ("a", 2026, 1),
            ("b", 2026, 2),
            ("c", 2026, 3),
            ("d", 2026, 1),
            ("e", 2025, 1),
            ("f", 2026, 4),
            ("g", 2025, 1),
            ("h", 2026, 2),
        ]
        # Un numéro ne change plus, et un traitement annulé est toujours figé.
        for ordre in ("SET numero = 9 WHERE id = 'a'", "SET volume = '1' WHERE id = 'b'"):
            with pytest.raises(IntegrityError), app.state.ecriture.begin() as db:
                db.execute(text(f"UPDATE intervention {ordre}"))


def test_premier_demarrage_sans_reseau(reglages):
    """PAR-12 : la liste livrée est en place avant la première page."""
    absente = "http://127.0.0.1:1"
    app = creer_app(
        dataclasses.replace(
            reglages,
            planificateur_actif=True,
            adresse_ephy=absente,
            adresse_ift=absente,
            adresse_communes=absente,
        )
    )
    with TestClient(app), app.state.lecture.begin() as db:
        assert communes.noms(db, ["21054"]) == {"21054": "Beaune"}


def test_front_et_adresses_profondes(reglages, tmp_path):
    front = tmp_path / "dist"
    (front / "assets").mkdir(parents=True)
    (front / "index.html").write_text("<title>Registre</title>")
    (front / "assets" / "a.js").write_text("1")
    (front / "assets" / "a.js.gz").write_bytes(gzip.compress(b"1"))
    (front / "assets" / "c.js").write_text("2")
    (tmp_path / "secret").write_text("secret")
    app = creer_app(
        type(reglages)(
            dossier_donnees=reglages.dossier_donnees,
            dossier_front=front,
            planificateur_actif=False,
        )
    )
    with TestClient(app) as client:
        assert "Registre" in client.get("/etablissements/3").text
        assert "immutable" in client.get("/assets/a.js").headers["Cache-Control"]
        assert client.get("/assets/b.js").status_code == 404
        # Copie compressée : même contenu et même type, seulement si le navigateur la comprend.
        for accepte, codage in (("gzip, br", "gzip"), ("identity", None)):
            lu = client.get("/assets/a.js", headers={"Accept-Encoding": accepte})
            assert (lu.text, lu.headers.get("Content-Encoding")) == ("1", codage)
            assert lu.headers["Content-Type"].startswith("text/javascript")
            assert lu.headers["Vary"] == "Accept-Encoding"
        assert "Content-Encoding" not in client.get("/assets/c.js").headers
        assert "secret" not in client.get("/..%2Fsecret").text
        assert client.get("/api/rien").status_code == 404
