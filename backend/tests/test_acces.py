"""ADM-1 : comptes, rôles, sessions."""

import json
import time
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app.config import lire_reglages
from app.db.models import SessionCompte, maintenant
from app.main import creer_app
from app.services import sauvegardes, tentatives
from tests.conftest import MOT_DE_PASSE, Navigateur, routes_api

PUBLIQUES = {
    ("GET", "/api/demarrage"),
    ("POST", "/api/initialisation"),
    ("POST", "/api/session"),
}
TOUS_ROLES = {
    ("GET", "/api/session"),
    ("DELETE", "/api/session"),
    ("PUT", "/api/session/mot-de-passe"),
    # Chacun le sien (ADM-10).
    ("PUT", "/api/session/nom"),
    ("GET", "/api/etablissements"),
    ("GET", "/api/parcelles"),
    ("GET", "/api/produits"),
    ("GET", "/api/produits/1"),
    # « Mes produits » : chaque compte n'atteint que sa propre liste (PRO-8).
    ("GET", "/api/produits/favoris"),
    ("GET", "/api/produits/utilises"),
    ("PUT", "/api/produits/1/favori"),
    ("DELETE", "/api/produits/1/favori"),
    ("GET", "/api/interventions"),
    ("GET", "/api/interventions/references"),
    # Où ne pas rentrer : utile à tous (ADM-11).
    ("GET", "/api/interventions/rentrees"),
    ("GET", "/api/interventions/reprises"),
    ("GET", "/api/interventions/numero"),
    ("GET", "/api/interventions/1"),
    # Le lecteur remet l'export à qui le demande (EXP-1).
    ("GET", "/api/exports"),
    ("GET", "/api/exports/registre.zip"),
    ("GET", "/api/campagnes"),
    ("GET", "/api/ift"),
    ("GET", "/api/ift/campagnes"),
    ("GET", "/api/ift/parcelles/1"),
    ("GET", "/api/ift/vendanges/1"),
    ("GET", "/api/ift/bilan.pdf"),
    ("GET", "/api/ift/bilan.csv"),
    ("GET", "/api/ift/enquete.json"),
}
SAISIE = {
    ("POST", "/api/interventions"),
    ("POST", "/api/interventions/verification"),
    ("PUT", "/api/interventions/1"),
    ("POST", "/api/interventions/1/annulation"),
    ("PUT", "/api/brouillons/1"),
    ("DELETE", "/api/brouillons/1"),
}


def test_toute_route_exige_une_session(app, anonyme):
    routes = set(routes_api(app))
    assert len(routes) > 10
    for methode, chemin in routes - PUBLIQUES:
        assert anonyme.demander(methode, chemin).status_code == 401, (methode, chemin)


@pytest.mark.parametrize("role", ["operateur", "lecteur"])
def test_routes_reservees_a_l_exploitant(app, connecte_comme, role):
    navigateur = connecte_comme(role)
    for methode, chemin in set(routes_api(app)) - PUBLIQUES - TOUS_ROLES - SAISIE:
        assert navigateur.demander(methode, chemin).status_code == 403, (methode, chemin)
    assert navigateur.get("/api/etablissements").status_code == 200


def test_l_operateur_saisit_le_lecteur_consulte(app, connecte_comme):
    operateur, lecteur = connecte_comme("operateur"), connecte_comme("lecteur")
    for methode, chemin in SAISIE:
        assert operateur.demander(methode, chemin).status_code != 403, (methode, chemin)
        assert lecteur.demander(methode, chemin).status_code == 403, (methode, chemin)


def test_initialisation_une_seule_fois(app, anonyme):
    corps = {"identifiant": "a1", "nom": "A", "mot_de_passe": MOT_DE_PASSE}
    assert anonyme.get("/api/demarrage").json() == {"a_initialiser": True, "delai_depasse": False}
    assert anonyme.post("/api/initialisation", corps).status_code == 201
    corps["identifiant"] = "a2"
    assert anonyme.post("/api/initialisation", corps).status_code == 409
    assert not anonyme.get("/api/demarrage").json()["a_initialiser"]


def test_initialisation_fermee_apres_le_delai(app, anonyme):
    app.state.fin_initialisation = time.monotonic() - 1
    corps = {"identifiant": "a1", "nom": "A", "mot_de_passe": MOT_DE_PASSE}
    assert anonyme.get("/api/demarrage").json()["delai_depasse"]
    reponse = anonyme.post("/api/initialisation", corps)
    assert reponse.status_code == 403
    assert "Redémarrez" in reponse.json()["message"]
    assert anonyme.get("/api/demarrage").json()["a_initialiser"]


def test_cookie_protege(exploitant):
    entete = exploitant.connecter("CLAIRE ").headers["set-cookie"]
    for attribut in ("HttpOnly", "Secure", "SameSite=lax"):
        assert attribut in entete


def test_cookie_suit_le_chiffrement(app, exploitant):
    # Réseau de la maison, sans HTTPS : la session doit tenir.
    local = Navigateur(app, "http://192.168.1.20:8765")
    assert "Secure" not in local.connecter("claire").headers["set-cookie"]
    assert local.get("/api/session").status_code == 200
    # Derrière un proxy HTTPS, sans rien régler.
    corps = {"identifiant": "claire", "mot_de_passe": MOT_DE_PASSE}
    entetes = {"Origin": "https://registre.exemple.fr"}
    assert "Secure" in local.post("/api/session", corps, headers=entetes).headers["set-cookie"]


def test_formulaire_etranger_refuse(exploitant, anonyme):
    # En HTTP, le navigateur n'envoie pas Sec-Fetch-Site : seul le JSON déclaré est lu.
    corps = json.dumps({"identifiant": "claire", "mot_de_passe": MOT_DE_PASSE})
    for entetes in ({"Content-Type": "text/plain"}, {}):
        reponse = anonyme.http.post("/api/session", content=corps, headers=entetes)
        assert reponse.status_code == 422, entetes


def test_csrf_et_origine(exploitant):
    corps = {"siret": "x", "nom": "x", "type": "x"}
    chemin = "/api/etablissements"
    assert exploitant.post(chemin, corps, headers={"X-CSRF-Token": "faux"}).status_code == 403
    etranger = {"Sec-Fetch-Site": "cross-site"}
    assert exploitant.post(chemin, corps, headers=etranger).status_code == 403
    assert exploitant.post(chemin, corps).status_code == 422


def test_message_identique_que_le_compte_existe_ou_non(exploitant, anonyme):
    connu = anonyme.connecter("claire", "mauvais mot de passe")
    inconnu = anonyme.connecter("personne", "mauvais mot de passe")
    assert (connu.status_code, connu.json()) == (inconnu.status_code, inconnu.json())


def test_limite_des_tentatives(app, exploitant, anonyme):
    heure = [0.0]
    app.state.tentatives = tentatives.LimiteTentatives(lambda: heure[0])
    for _ in range(tentatives.MAX_PAR_ADRESSE):
        assert anonyme.connecter("claire", "faux").status_code == 401
    assert anonyme.connecter("claire").status_code == 429
    heure[0] += tentatives.FENETRE + 1
    assert anonyme.connecter("claire").status_code == 201


def test_session_expiree(app, exploitant):
    with app.state.ecriture.begin() as db:
        db.query(SessionCompte).update({SessionCompte.expire_le: maintenant()})
    assert exploitant.get("/api/session").status_code == 401


def test_deconnexion(exploitant):
    cookie = dict(exploitant.http.cookies)
    assert exploitant.delete("/api/session").status_code == 204
    exploitant.http.cookies.update(cookie)
    assert exploitant.get("/api/session").status_code == 401


def test_desactiver_coupe_l_acces(exploitant, connecte_comme, anonyme):
    operateur = connecte_comme("operateur")
    compte = operateur.get("/api/session").json()["compte"]
    corps = {"nom": "Op", "role": "operateur", "actif": False}
    assert exploitant.put(f"/api/comptes/{compte['id']}", corps).status_code == 200
    assert operateur.get("/api/session").status_code == 401
    assert anonyme.connecter("operateur").status_code == 401


def test_dernier_exploitant_protege(exploitant):
    moi = exploitant.get("/api/session").json()["compte"]["id"]
    for role, actif in (("lecteur", True), ("exploitant", False)):
        corps = {"nom": "Claire", "role": role, "actif": actif}
        assert exploitant.put(f"/api/comptes/{moi}", corps).status_code == 409


def test_changer_son_mot_de_passe(app, exploitant):
    autre = Navigateur(app)
    autre.connecter("claire")
    chemin, nouveau = "/api/session/mot-de-passe", "un cep de riesling"
    faux = exploitant.put(chemin, {"ancien": "non", "nouveau": nouveau})
    assert faux.json()["champ"] == "ancien"
    assert exploitant.put(chemin, {"ancien": MOT_DE_PASSE, "nouveau": nouveau}).status_code == 204
    assert exploitant.get("/api/session").status_code == 200
    assert autre.get("/api/session").status_code == 401
    assert autre.connecter("claire", nouveau).status_code == 201


@pytest.mark.parametrize("role", ["exploitant", "operateur", "lecteur"])
def test_changer_son_nom(connecte_comme, exploitant, role):
    """ADM-10 : son nom seulement. Ni le rôle, ni l'identifiant, ni le compte d'un autre."""
    navigateur = exploitant if role == "exploitant" else connecte_comme(role)
    avant = navigateur.get("/api/session").json()["compte"]
    autres = [c for c in exploitant.get("/api/comptes").json() if c["id"] != avant["id"]]
    corps = {"nom": "  Jeanne   Muller ", "role": "exploitant", "identifiant": "autre", "id": 1}
    r = navigateur.put("/api/session/nom", corps)
    assert (r.status_code, r.json()) == (200, avant | {"nom": "Jeanne Muller"})
    assert navigateur.get("/api/session").json()["compte"] == r.json()
    apres = exploitant.get("/api/comptes").json()
    assert [c for c in apres if c["id"] != avant["id"]] == autres
    vide = navigateur.put("/api/session/nom", {"nom": " "})
    assert (vide.status_code, vide.json()["champ"]) == (422, "nom")


@pytest.fixture
def libre(reglages):
    with TestClient(creer_app(replace(reglages, sans_authentification=True))) as http:
        yield http


def test_sans_authentification(libre):
    """ADM-12 : ni compte à créer, ni connexion, quelle que soit l'adresse."""
    for hote in ("192.168.1.20:8765", "registre.exemple.fr"):
        r = libre.get("/api/session", headers={"Host": hote})
        assert (r.status_code, r.json()["libre"], "set-cookie" in r.headers) == (200, True, False)
        compte = r.json()["compte"]
        assert (compte["nom"], compte["role"]) == ("Exploitant", "exploitant")
    assert not libre.get("/api/demarrage").json()["a_initialiser"]
    assert libre.get("/api/etat").status_code == 200


def test_sans_authentification_garde_le_compte_existant(app, exploitant, reglages, tmp_path):
    """ADM-12 : sur un registre en service, on entre avec l'exploitant déjà créé."""
    exploitant.post("/api/sauvegardes")
    copie = replace(reglages, dossier_donnees=tmp_path / "copie", sans_authentification=True)
    sauvegardes.restaurer(copie, sauvegardes.lister(reglages)[0].chemin)
    with TestClient(creer_app(copie)) as http:
        assert http.get("/api/session").json()["compte"]["identifiant"] == "claire"
        assert len(http.get("/api/comptes").json()) == 1


def test_sans_authentification_ecrire(libre):
    """ADM-12 : on écrit sans cookie, mais un autre site ne le peut pas."""
    chemin, corps = "/api/session/nom", {"nom": "Claire Muller"}
    jeton = {"X-CSRF-Token": libre.get("/api/session").json()["csrf"]}
    assert libre.put(chemin, json=corps).status_code == 403
    etranger = jeton | {"Sec-Fetch-Site": "cross-site"}
    assert libre.put(chemin, json=corps, headers=etranger).status_code == 403
    assert libre.put(chemin, json=corps, headers=jeton).status_code == 200
    assert libre.get("/api/session").json()["compte"]["nom"] == "Claire Muller"
    assert libre.delete("/api/session", headers=jeton).status_code == 204


def test_remettre_l_authentification(reglages):
    """ADM-12 : on choisit d'abord un mot de passe ; ensuite, rien ne reste ouvert."""
    with TestClient(creer_app(replace(reglages, sans_authentification=True))) as http:
        lue = http.get("/api/session").json()
        jeton = {"X-CSRF-Token": lue["csrf"]}
        chemin = f"/api/comptes/{lue['compte']['id']}/mot-de-passe"
        corps = {"mot_de_passe": MOT_DE_PASSE}
        assert http.put(chemin, json=corps, headers=jeton).status_code == 204
    application = creer_app(reglages)
    with TestClient(application) as http:
        assert http.get("/api/session").status_code == 401
        assert http.get("/api/comptes", headers=jeton).status_code == 401
        assert Navigateur(application).connecter("exploitant").status_code == 201


def test_authentification_remise(exploitant, anonyme):
    """ADM-12 : par défaut, le jeton de l'accès libre n'ouvre rien."""
    assert not exploitant.get("/api/session").json()["libre"]
    anonyme.csrf = "sans-authentification"
    assert anonyme.get("/api/session").status_code == 401
    assert anonyme.put("/api/session/nom", {"nom": "X"}).status_code == 401


def test_variable_sans_authentification(monkeypatch):
    assert not lire_reglages().sans_authentification
    monkeypatch.setenv("REGISTRE_SANS_AUTHENTIFICATION", "Oui")
    assert lire_reglages().sans_authentification
    # Une faute de frappe ne doit pas passer pour un choix.
    monkeypatch.setenv("REGISTRE_SANS_AUTHENTIFICATION", "true")
    with pytest.raises(ValueError, match="oui ou non"):
        lire_reglages()


def test_reinitialiser_ferme_les_sessions(exploitant, connecte_comme):
    operateur = connecte_comme("operateur")
    compte = operateur.get("/api/session").json()["compte"]["id"]
    corps = {"mot_de_passe": "nouvelle phrase longue"}
    assert exploitant.put(f"/api/comptes/{compte}/mot-de-passe", corps).status_code == 204
    assert operateur.get("/api/session").status_code == 401


def test_regles_de_creation(exploitant):
    corps = {"identifiant": "paul", "nom": "Paul", "role": "lecteur", "mot_de_passe": "court"}
    assert exploitant.post("/api/comptes", corps).json()["champ"] == "mot_de_passe"
    corps |= {"mot_de_passe": MOT_DE_PASSE, "identifiant": "Claire"}
    assert exploitant.post("/api/comptes", corps).status_code == 409
    corps |= {"identifiant": "paul", "role": "chef"}
    assert exploitant.post("/api/comptes", corps).json()["champ"] == "role"


def test_erreur_de_saisie_ne_renvoie_pas_le_mot_de_passe(anonyme):
    reponse = anonyme.post("/api/session", {"mot_de_passe": "tres secret"})
    assert reponse.status_code == 422
    assert "secret" not in reponse.text


def test_adresse_inconnue_et_entetes(anonyme):
    reponse = anonyme.get("/api/rien")
    assert reponse.status_code == 404
    assert reponse.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in reponse.headers["Content-Security-Policy"]
    assert anonyme.get("/healthz").json() == {"etat": "ok"}
