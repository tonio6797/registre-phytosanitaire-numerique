"""ADM-2 : exploitations et prestataires."""

from uuid import uuid4

import pytest
from sqlalchemy import select

from app.db.models import Etablissement, Groupe, GroupeParcelle, ImportParcellaire, Parcelle
from tests.conftest import SIRET_A

URL = "/api/etablissements"


def corps(**valeurs):
    return {"siret": SIRET_A, "nom": "Domaine Test", "type": "exploitation"} | valeurs


def test_creer_puis_modifier(exploitant):
    cree = exploitant.post(URL, corps(siret="732 829 320 00074", pacage="067000001"))
    assert cree.status_code == 201
    assert cree.json()["siret"] == SIRET_A
    assert cree.json()["pacage"] == "067000001"
    modifie = exploitant.put(f"{URL}/{cree.json()['id']}", corps(nom="Autre", actif=False))
    assert modifie.json() | {"nom": "Autre", "actif": False, "pacage": None} == modifie.json()
    assert len(exploitant.get(URL).json()) == 1


def test_refus(exploitant):
    exploitant.post(URL, corps())
    assert exploitant.post(URL, corps()).status_code == 409
    for champ, valeur in {"siret": "123", "nom": " ", "type": "cave", "pacage": "12"}.items():
        reponse = exploitant.post(URL, corps(**{champ: valeur}))
        assert (reponse.status_code, reponse.json()["champ"]) == (422, champ)
    assert exploitant.put(f"{URL}/999", corps()).status_code == 404


COORDONNEES = {
    "forme_juridique": "EARL",
    "capital": "7 500 €",
    "adresse": "1 rue du Pressoir",
    "code_postal": "01000",
    "commune": "Bourg-en-Bresse",
    "siege": "2 place du Marché 67000 Strasbourg",
    "numero_tva": "FR44732829320",
    "code_naf": "01.21Y",
    "ville_rcs": "Bourg-en-Bresse",
    "telephone": "+33 3 88 00 00 00",
    "courriel": "contact@domaine.fr",
}


def test_coordonnees(exploitant):
    """ADM-6 : tout ce qui figurera en tête des rapports."""
    saisie = COORDONNEES | {"numero_tva": "fr 44 732 829 320", "code_naf": "0121y"}
    cree = exploitant.post(URL, corps(**saisie)).json()
    assert cree == cree | COORDONNEES | {"siren": "732829320"}
    vide = exploitant.put(f"{URL}/{cree['id']}", corps(adresse=" ")).json()
    assert [vide[champ] for champ in COORDONNEES] == [None] * len(COORDONNEES)


@pytest.mark.parametrize(
    ("champ", "valeur", "message"),
    [
        ("numero_tva", "FR44732829", "9 chiffres"),
        ("numero_tva", "FR39356000000", "ne correspond pas"),
        ("numero_tva", "FR45732829320", "clé"),
        ("code_postal", "6700", "Il en manque 1"),
        ("code_naf", "121Z", "01.21Y"),
        ("courriel", "contact@domaine", "incomplet"),
        ("telephone", "demander à Paul", "chiffres"),
        ("adresse", "x" * 201, "200"),
    ],
)
def test_coordonnees_refusees(exploitant, champ, valeur, message):
    reponse = exploitant.post(URL, corps(**{champ: valeur}))
    assert (reponse.status_code, reponse.json()["champ"]) == (422, champ)
    assert message in reponse.json()["message"]
    assert exploitant.get(URL).json() == []


def test_echec_annule_la_transaction(exploitant):
    cree = exploitant.post(URL, corps()).json()
    exploitant.post(URL, corps(siret="35600000000001", nom="Deux"))
    # Le nom change en mémoire avant le refus du SIRET : rien ne doit être écrit.
    exploitant.put(f"{URL}/{cree['id']}", corps(siret="35600000000001", nom="Perdu"))
    assert {e["nom"] for e in exploitant.get(URL).json()} == {"Domaine Test", "Deux"}


# --- Suppression


def test_supprimer(exploitant, connecte_comme):
    """ADM-8 : il disparaît, son SIRET redevient libre et son numéro ne resert pas."""
    id = exploitant.post(URL, corps(**COORDONNEES)).json()["id"]
    assert connecte_comme("operateur").delete(f"{URL}/{id}").status_code == 403
    assert exploitant.delete(f"{URL}/{id}").status_code == 204
    assert exploitant.get(URL).json() == []
    assert exploitant.delete(f"{URL}/{id}").status_code == 404
    assert exploitant.put(f"{URL}/{id}", corps()).status_code == 404
    assert exploitant.post(URL, corps()).json()["id"] > id


def test_supprimer_ne_laisse_rien(app, exploitant):
    """ADM-8 : la ligne gardée ne contient plus aucune donnée de l'entreprise."""
    id = exploitant.post(URL, corps(pacage="067000001", **COORDONNEES)).json()["id"]
    exploitant.delete(f"{URL}/{id}")
    with app.state.lecture() as db:
        ligne = db.get(Etablissement, id)
        assert (ligne.siret, ligne.nom) == (f"supprime{id:06d}", "Établissement supprimé")
        assert [getattr(ligne, champ) for champ in ("pacage", *COORDONNEES)] == [None] * 12


def test_supprimer_une_exploitation_et_ses_parcelles(app, registre):
    """ADM-8 : jamais traitées, les parcelles partent avec elle."""
    api, id = registre.compte, registre.id
    groupe = {"etablissement_id": id, "nom": "Riesling", "parcelles": registre.parcelles[:2]}
    assert api.post("/api/groupes", groupe).status_code == 201
    assert api.delete(f"{URL}/{id}").status_code == 204
    assert api.get(f"/api/parcelles?etablissement_id={id}").json()["parcelles"] == []
    with app.state.lecture() as db:
        assert db.scalars(select(Parcelle).where(Parcelle.supprimee_le.is_(None))).all() == []
        for modele in (Groupe, GroupeParcelle, ImportParcellaire):
            assert db.scalars(select(modele)).all() == []


@pytest.fixture
def prestataire(registre):
    saisie = corps(siret="44306184100047", nom="ETA", type="prestataire")
    return registre.compte.post(URL, saisie).json()["id"]


def test_cite_par_le_registre(registre, prestataire):
    """ADM-8 : un traitement annulé ou une version corrigée suffit à l'interdire."""
    api = registre.compte
    fiche = registre.creer(prestataire_id=prestataire)
    refus = api.delete(f"{URL}/{prestataire}")
    assert (refus.status_code, "registre des traitements" in refus.json()["message"]) == (409, True)
    assert registre.corriger(fiche, registre.saisie()).status_code == 200
    assert registre.lire(fiche["id"])["etat"]["prestataire_id"] is None
    assert api.delete(f"{URL}/{prestataire}").status_code == 409
    assert api.delete(f"{URL}/{registre.id}").status_code == 409
    assert len(api.get(URL).json()) == 2


def test_cite_par_un_brouillon(registre, prestataire):
    """ADM-8 : un brouillon est peut-être un traitement réel."""
    api, adresse = registre.compte, f"/api/brouillons/{uuid4()}"
    saisie = registre.saisie(prestataire_id=prestataire)
    assert api.put(adresse, {"etablissement_id": registre.id, "saisie": saisie}).status_code == 200
    for id in (prestataire, registre.id):
        refus = api.delete(f"{URL}/{id}")
        assert (refus.status_code, "brouillon" in refus.json()["message"]) == (409, True)
    api.delete(adresse)
    assert api.delete(f"{URL}/{prestataire}").status_code == 204
    # Une saisie restée dans un navigateur le cite encore : la réponse désigne le champ.
    assert registre.refus(prestataire_id=prestataire) == "prestataire_id"


def test_une_exploitation_avec_un_registre_le_reste(registre):
    """ADM-8 : en prestataire, son registre ne pourrait plus être exporté."""
    adresse = f"/api/etablissements/{registre.id}"
    refus = registre.compte.put(adresse, corps(type="prestataire"))
    assert (refus.status_code, refus.json()["champ"]) == (409, "type")
    assert registre.compte.put(adresse, corps(nom="Autre nom")).status_code == 200


def test_type_corrigeable_sans_donnees(exploitant):
    cree = exploitant.post("/api/etablissements", corps()).json()["id"]
    change = exploitant.put(f"/api/etablissements/{cree}", corps(type="prestataire"))
    assert change.status_code == 200
    assert change.json()["type"] == "prestataire"
