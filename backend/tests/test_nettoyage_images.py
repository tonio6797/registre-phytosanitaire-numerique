"""Nettoyage de ghcr.io : ne jamais casser une image encore installée."""

import importlib.util
from datetime import UTC, datetime
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / ".github" / "scripts" / "nettoyer_images.py"
MAINTENANT = datetime(2026, 12, 28, 12, tzinfo=UTC)


@pytest.fixture(scope="module")
def nettoyage():
    spec = importlib.util.spec_from_file_location("nettoyer_images", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def image(nom, *etiquettes, creee="2026-12-01T00:00:00Z"):
    return {
        "id": nom,
        "name": nom,
        "created_at": creee,
        "metadata": {"container": {"tags": list(etiquettes)}},
    }


INDEX = {
    "latest": ["amd", "arm", "preuve"],
    "v1": ["amd-v1"],
    "v1.2": [],
    "rc": ["amd-rc"],
    "branche": ["amd", "arm-branche"],
}


def manifeste(empreinte):
    return {"manifests": [{"digest": d} for d in INDEX[empreinte]]}


VERSIONS = [
    image("latest", "latest"),
    *(image(n) for n in ("amd", "arm", "preuve", "amd-v1", "amd-rc", "arm-branche", "vieille")),
    image("v1", "1.2.3"),
    image("v1.2", "1.2"),
    image("rc", "2.0.0-rc.1"),
    image("branche", "claude-essai-1.2.3"),
    image("en-cours", creee="2026-12-28T11:30:00Z"),
]


def test_garde_latest_les_versions_et_leurs_morceaux(nettoyage):
    inutiles = nettoyage.a_supprimer(VERSIONS, manifeste, MAINTENANT)
    assert [v["id"] for v in inutiles] == ["arm-branche", "vieille", "branche"]


def test_dans_le_doute_ne_supprime_rien(nettoyage):
    with pytest.raises(RuntimeError, match="latest"):
        nettoyage.a_supprimer(VERSIONS[1:], manifeste, MAINTENANT)
    sans_arm = [v for v in VERSIONS if v["id"] != "arm"]
    with pytest.raises(RuntimeError, match="incomplète"):
        nettoyage.a_supprimer(sans_arm, manifeste, MAINTENANT)

    def panne(_):
        raise OSError("registre injoignable")

    with pytest.raises(OSError):
        nettoyage.a_supprimer(VERSIONS, panne, MAINTENANT)


def test_s_arrete_pendant_une_publication(nettoyage):
    fini = {"status": "completed"}
    nettoyage.refuser_si_publication([fini, fini])
    for etat in ("queued", "in_progress", "waiting", "pending"):
        with pytest.raises(RuntimeError, match="en cours"):
            nettoyage.refuser_si_publication([fini, {"status": etat}])
