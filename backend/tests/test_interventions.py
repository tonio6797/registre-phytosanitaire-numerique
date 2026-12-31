"""INT-1 à INT-10, PRO-4, PRO-6 et PRO-8 : interventions, corrections et brouillons."""

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    ConditionEmploi,
    Etablissement,
    Intervention,
    Parcelle,
    Produit,
    Traitement,
    Usage,
)
from app.domain.controles import manques, retrait_depasse
from app.domain.doses import QuantiteInvalide, depasse, ecrire, lire_quantite, par_volume
from tests.registre import (
    KOCIDE,
    NATIVO,
    SIRET_A,
    SIRET_ETA,
    SPOTLIGHT,
    THIOVIT,
    URL,
)

# --- Domaine


def test_quantites_exactes():
    assert lire_quantite("0,125", 4, "1") == Decimal("0.125")
    assert lire_quantite(" 12.50 ", 4, "1") == Decimal("12.50")
    assert lire_quantite("9999.9999", 4, "1") == Decimal("9999.9999")
    assert ecrire(Decimal("12.50")) == "12,5"
    assert ecrire(Decimal("1E+2")) == "100"
    for faux in ("", "abc", "-1", "1e3", "10000", "0", "0,0", "0,12345", "1,2,3"):
        with pytest.raises(QuantiteInvalide):
            lire_quantite(faux, 4, "1")


def test_comparaison_des_doses():
    """PRO-6 : seules des conversions certaines, sinon on le dit."""
    d = Decimal
    assert depasse(d("3"), "kg/ha", d("2.5"), "kg/ha", None) is True
    assert depasse(d("2500"), "g/ha", d("2.5"), "kg/ha", None) is False
    assert depasse(d("2501"), "g/ha", d("2.5"), "kg/ha", None) is True
    assert depasse(d("50"), "kg/ha", d("5"), "g/10 m²", None) is True
    # 0,3 L/hL à 150 L/ha font 0,45 L/ha.
    assert depasse(d("0.3"), "L/hL", d("0.45"), "L/ha", d("150")) is False
    assert depasse(d("0.3"), "L/hL", d("0.45"), "L/ha", d("151")) is True
    assert depasse(d("0.46"), "L/ha", d("0.3"), "L/hL", d("150")) is True
    assert depasse(d("0.3"), "L/hL", d("0.45"), "L/ha", None) is None
    assert depasse(d("1"), "L/ha", d("1"), "kg/ha", None) is None
    assert depasse(d("1"), "pièges/ha", d("1"), "kg/ha", None) is None


def test_doses_rapportees_a_la_bouillie():
    for unite in ("L/hL", "kg/hL", "g/L", "kg/10 L", "%", "tablettes/L"):
        assert par_volume(unite), unite
    for unite in ("L/ha", "kg/ha", "g/m²", "mL/10 m²", "pièges/ha"):
        assert not par_volume(unite), unite


def test_retrait():
    jour = date(2027, 1, 15)
    assert retrait_depasse("X", True, None, None, jour) is None
    assert retrait_depasse("X", False, date(2026, 1, 1), jour, jour) is None
    assert "15/01/2027" in retrait_depasse("X", False, None, jour, date(2027, 1, 16))
    assert retrait_depasse("X", False, date(2027, 2, 1), None, jour) is None
    assert "depuis le" in retrait_depasse("X", False, jour, None, jour)


def test_manques_localisation():
    """Îlot, parcelle et commune, ou coordonnées GPS."""
    plein = dict(amm="1", cible="x", ilot="1", numero="2", insee="2A004")
    assert manques(**plein, longitude=None, latitude=None) == []
    assert manques(**plein | {"insee": None}, longitude=4.8, latitude=47.0) == []
    assert manques(**plein | {"insee": None}, longitude=None, latitude=None) == [
        "localisation de la parcelle"
    ]


# --- Enregistrement


def test_un_traitement_par_produit_et_parcelle(registre):
    """INT-2 : 3 produits sur 4 parcelles font 1 intervention et 12 traitements."""
    fiche = registre.creer(
        KOCIDE, THIOVIT, NATIVO, parcelles=registre.parcelles, stade="65", volume="150"
    )
    traitements = fiche["etat"]["traitements"]
    assert len(registre.parcelles) == 4
    assert len(traitements) == len({t["id"] for t in traitements}) == 12
    assert len({(t["ligne"], t["parcelle_id"]) for t in traitements}) == 12
    [resume] = registre.liste()["interventions"]
    assert (resume["id"], len(resume["produits"]), len(resume["parcelles"])) == (fiche["id"], 3, 4)
    # La surface compte chaque parcelle une fois, pas une fois par produit.
    assert resume["surface_m2"] == sum(t["surface_traitee_m2"] for t in traitements[:4])


def test_tout_est_copie(app, registre):
    """Règle 3 : ni le catalogue, ni la fiche, ni le parcellaire ne changent le passé."""
    fiche = registre.creer(KOCIDE)
    with app.state.ecriture.begin() as db:
        for table in (ConditionEmploi, Usage, Produit):
            db.query(table).delete()
        db.query(Etablissement).update({Etablissement.nom: "Autre", Etablissement.siret: SIRET_ETA})
        db.query(Parcelle).update({Parcelle.nom: "Renommée"})
    assert registre.lire(fiche["id"])["etat"] == fiche["etat"]
    [t] = fiche["etat"]["traitements"]
    assert (t["produit"], t["amm"], t["ilot"], t["numero"]) == ("KOCIDE 2000", "9700401", "12", "1")
    assert (t["dose"], t["unite"], t["cible"]) == ("2.5", "kg/ha", "Mildiou(s)")
    assert fiche["etat"]["exploitation_siret"] == SIRET_A
    # Corriger la dose ne remet pas à jour ce qui était copié.
    saisie = fiche["saisie"]
    saisie["produits"][0]["dose"] = "2"
    r = registre.corriger(fiche, saisie)
    assert r.status_code == 200, r.text
    corrigee = registre.lire(fiche["id"])["etat"]
    [t2] = corrigee["traitements"]
    assert t2 == t | {"dose": "2"}
    assert corrigee["exploitation_nom"] == "Domaine d'essai"


def test_surfaces(registre):
    """INT-4 : ares ou pourcentage, exacts au mètre carré. Un ancien brouillon est en hectares."""
    a, b, c = registre.parcelles[:3]
    fiche = registre.creer(
        parcelles=[
            {"id": a, "surface": "50", "unite": "%"},
            {"id": b, "surface": "12,34", "unite": "a"},
            c,
        ]
    )
    x, y, z = fiche["etat"]["traitements"]
    assert x["surface_traitee_m2"] * 2 == x["surface_parcelle_m2"]
    assert y["surface_traitee_m2"] == 1234
    assert z["surface_traitee_m2"] == z["surface_parcelle_m2"]
    assert [p["surface"] for p in fiche["saisie"]["parcelles"]] == ["40,00", "12,34", ""]
    ancien = registre.creer(parcelles=[{"id": b, "surface": "0,1234", "unite": "ha"}])
    assert ancien["etat"]["traitements"][0]["surface_traitee_m2"] == 1234
    champ = f"surface.{a}"
    assert registre.refus(parcelles=[{"id": a, "surface": "101", "unite": "%"}]) == champ
    assert registre.refus(parcelles=[{"id": a, "surface": "x", "unite": "a"}]) == champ
    # Au-delà de la parcelle : signalé, pas refusé.
    vu = registre.verifier(parcelles=[{"id": a, "surface": "900", "unite": "a"}], date="2027-06-01")
    assert "dépasse celle de la parcelle" in vu["avertissements"][0]


def test_dose_par_hectolitre(registre):
    """INT-5 : le volume de bouillie devient obligatoire."""
    assert registre.refus(SPOTLIGHT) == "volume"
    assert registre.refus(SPOTLIGHT, volume="150,123") == "volume"
    assert registre.creer(SPOTLIGHT, volume="150,5")["etat"]["volume"] == "150.5"


def test_refus_pres_du_champ(registre):
    refus = registre.refus
    assert refus(date="2027-09-02") == "date"
    assert refus(date="hier") == "date"
    assert refus(parcelles=[]) == "parcelles"
    assert refus(parcelles=[999]) == "parcelles"
    assert refus(produits=[]) == "produits"
    assert refus(THIOVIT | {"dose": ""}) == "produit.0.dose"
    assert refus(THIOVIT, THIOVIT | {"unite": ""}) == "produit.1.unite"
    assert refus(THIOVIT | {"unite": "louche/ha"}) == "produit.0.unite"
    assert refus(THIOVIT | {"amm": "123"}) == "produit.0.amm"
    assert refus({"nom": " ", "dose": "1", "unite": "L/ha"}) == "produit.0.nom"
    assert refus(stade="64bis") == "stade"
    assert refus(heure_debut="25:00") == "heure_debut"
    assert registre.liste()["interventions"] == []


def test_stade_principal(registre):
    """INT-3 : « Je connais seulement l'étape »."""
    assert registre.creer(stade="Stade 6")["etat"]["stade"] == "Stade 6"
    lus = registre.compte.get(f"{URL}/references").json()["stades"]
    assert len(lus) == 43 + 7
    assert lus[0]["libelle"] == "Développement des bourgeons"


def test_prestataire(registre):
    """INT-6 : les deux SIRET sont copiés."""
    assert registre.refus(prestataire_id=registre.id) == "prestataire_id"
    corps = {"siret": SIRET_ETA, "nom": "ETA d'essai", "type": "prestataire"}
    eta = registre.compte.post("/api/etablissements", corps).json()["id"]
    etat = registre.creer(prestataire_id=eta)["etat"]
    assert (etat["prestataire_siret"], etat["exploitation_siret"]) == (SIRET_ETA, SIRET_A)


def test_rentree_anticipee(registre):
    """INT-7 : mentions de l'article 3 de l'arrêté du 4 mai 2017, signalées si absentes."""
    pleine = {
        "delai": "4:30",
        "moment": "2027-05-12T14:30",
        "lieu": "Clos du Haut, rangs 1 à 4",
        "motif": "Fuite d'eau",
        "mesures": "Combinaison et gants",
    }
    fiche = registre.creer(rentree=pleine)
    assert fiche["etat"]["rentree"] == pleine | {"delai": "04:30"}
    assert fiche["a_completer"] == []
    fiche = registre.creer(rentree={"delai": "04:30"})
    assert len(fiche["a_completer"]) == 4
    assert registre.refus(rentree={"delai": "4 h"}) == "delai"


def test_produit_hors_catalogue(registre):
    """Règle 2 : un produit inconnu s'enregistre, avec ce qui manque."""
    fiche = registre.creer({"nom": "Purin d'ortie", "dose": "20", "unite": "L/ha"})
    assert fiche["a_completer"] == ["Purin d'ortie : numéro d'AMM", "Purin d'ortie : cible"]
    vu = registre.verifier(THIOVIT | {"amm": "0000001", "nom": "Ancien"})
    assert "n'est pas au catalogue" in vu["avertissements"][0]


def test_nom_commercial_verifie(registre):
    """Le nom vient du catalogue : une saisie bricolée ne peut pas l'écarter de l'AMM."""
    [t] = registre.creer(THIOVIT | {"nom": "Autre chose"})["etat"]["traitements"]
    assert t["produit"] == "THIOVIT JET MICROBILLES"


# --- Avertissements


def test_dose_depassee(registre):
    """PRO-6 : averti, puis enregistré."""
    trop = THIOVIT | {"dose": "13"}
    [message] = registre.verifier(trop)["avertissements"]
    assert "13 kg/ha dépasse la dose autorisée de 12,5 kg/ha" in message
    assert registre.creer(trop)["avertissements"] == [message]
    juste = THIOVIT | {"dose": "9999", "unite": "g/ha"}
    assert registre.verifier(juste, date="2027-06-01")["avertissements"] == []


def test_dose_non_comparable(registre):
    [message] = registre.verifier(THIOVIT | {"unite": "L/ha"})["avertissements"]
    assert "ne se compare pas" in message


def test_produit_retire(registre):
    # Fin d'utilisation le 15/01/2027.
    assert registre.verifier(KOCIDE, date="2027-01-15")["avertissements"] == []
    [message] = registre.verifier(KOCIDE, date="2027-01-16")["avertissements"]
    assert "15/01/2027" in message


def test_stade_hors_plage(registre):
    assert registre.verifier(NATIVO, stade="65")["avertissements"] == []
    [message] = registre.verifier(NATIVO, stade="81")["avertissements"]
    assert "au plus tard au stade 79" in message
    [message] = registre.verifier(NATIVO, stade="Stade 0")["avertissements"]
    assert "au plus tôt au stade 13" in message
    # L'étape 1 va de 10 à 19 : elle peut convenir.
    assert registre.verifier(NATIVO, stade="Stade 1")["avertissements"] == []


def test_cible_sans_usage(registre):
    """Règle 9 : pas de rapprochement approximatif."""
    [message] = registre.verifier(NATIVO | {"cible": "Oidium"})["avertissements"]
    assert "n'a pas d'usage « Oidium » identique" in message


def test_nombre_d_applications(registre):
    a, b = registre.parcelles[:2]
    registre.creer(NATIVO, date="2027-05-01", parcelles=[a])
    registre.creer(NATIVO, date="2027-05-15", parcelles=[a])
    annulee = registre.creer(NATIVO, date="2027-05-20", parcelles=[b])
    registre.annuler(annulee)
    registre.creer(NATIVO, date="2027-05-21", parcelles=[b])
    [message] = registre.verifier(NATIVO, date="2027-06-01", parcelles=[a, b])["avertissements"]
    assert "plus de 2 applications en 2027" in message
    assert "parcelle 1." in message and "parcelle 2" not in message
    # Une autre année repart de zéro.
    assert registre.creer(NATIVO, date="2026-06-01")["avertissements"] == []


def test_intervalle_du_meme_usage(registre):
    """PRO-6 : le délai vaut pour un usage, pas pour les autres cibles du même produit."""
    epamprage = KOCIDE | {
        "amm": "2110101",
        "nom": "KABUKI",
        "cible": "Epamprage",
        "dose": "0,8",
        "unite": "L/ha",
    }
    desherbage = epamprage | {"cible": "Désherbage", "mode": "Désherbage"}
    registre.creer(epamprage, date="2027-05-10", stade="55")
    ailleurs = registre.verifier(desherbage, date="2027-05-20", stade="55")
    assert ailleurs["avertissements"] == []
    [message] = registre.verifier(epamprage, date="2027-05-20", stade="55")["avertissements"]
    assert "moins de 28 jours entre deux applications contre « Epamprage »" in message
    assert registre.verifier(epamprage, date="2027-06-07", stade="55")["avertissements"] == []


def test_int13_numero_par_campagne(registre):
    """INT-13 : la suite repart à 1 à chaque campagne. Une annulation ne libère pas son numéro."""

    def prochain(jour="2027-05-12"):
        url = f"/api/interventions/numero?etablissement_id={registre.id}&jour={jour}"
        lu = registre.compte.get(url).json()
        return lu["campagne"], lu["numero"]

    def place(id):
        lu = registre.lire(id)
        return lu["campagne"], lu["numero"]

    assert prochain() == (2027, 1)
    cle = str(uuid4())
    envoi = registre.saisie(date="2027-05-12")
    premier = registre.envoyer(envoi, cle=cle).json()["id"]
    # Le même envoi, refait après une coupure, ne prend pas de deuxième numéro.
    assert registre.envoyer(envoi, cle=cle).json()["id"] == premier
    # Un traitement d'automne ouvre déjà la campagne suivante.
    automne = registre.creer(date="2026-11-05")
    assert (place(premier), place(automne["id"]), prochain()) == ((2027, 1), (2027, 2), (2027, 3))
    # Même campagne : la correction garde le numéro.
    assert registre.corriger(automne, registre.saisie(date="2027-06-02")).status_code == 200
    second = registre.lire(automne["id"])
    assert (second["campagne"], second["numero"]) == (2027, 2)
    registre.annuler(second)
    assert prochain() == (2027, 3)
    # Autre campagne : une autre suite.
    assert place(registre.creer(date="2026-10-31")["id"]) == (2026, 1)
    troisieme = registre.creer(date="2027-06-10")
    assert place(troisieme["id"]) == (2027, 3)
    # La date était fausse : le traitement prend la suite de la bonne campagne.
    assert registre.corriger(troisieme, registre.saisie(date="2026-06-10")).status_code == 200
    assert place(troisieme["id"]) == (2026, 2)
    assert [i["numero"] for i in registre.liste(2026)["interventions"]] == [1, 2]


def test_int13_fin_de_vendange_notee(registre):
    """INT-13 : elle décide pour la suite, sans renuméroter ce qui est enregistré."""
    avant = registre.creer(date="2026-10-05")
    assert (avant["campagne"], avant["numero"]) == (2026, 1)
    r = registre.compte.put(
        "/api/ift/vendanges/2026", {"etablissement_id": registre.id, "jour": "2026-09-20"}
    )
    assert r.status_code in (200, 204)
    apres = registre.creer(date="2026-10-06")
    assert (apres["campagne"], apres["numero"]) == (2027, 1)
    # Corriger autre chose que la date ne change pas le numéro.
    dose = registre.saisie(THIOVIT | {"dose": "7"}, date="2026-10-05")
    assert registre.corriger(avant, dose).status_code == 200
    relu = registre.lire(avant["id"])
    assert (relu["version"], relu["campagne"], relu["numero"]) == (2, 2026, 1)


def test_parcelle_traitee_non_supprimable(registre):
    """PAR-13 : un traitement, même annulé, retient sa parcelle."""
    fiche = registre.creer()
    registre.annuler(fiche)
    url = f"/api/parcelles/{registre.parcelles[0]}"
    r = registre.compte.delete(url)
    assert r.status_code == 409
    assert "décochez « Parcelle exploitée »" in r.json()["message"]
    # Jamais traitée : supprimée, et une saisie en cours ne peut plus la désigner.
    assert registre.compte.delete(f"/api/parcelles/{registre.parcelles[1]}").status_code == 204
    assert registre.refus(parcelles=[registre.parcelles[1]]) == "parcelles"


def test_doublon_signale(registre):
    registre.creer()
    [message] = registre.verifier()["avertissements"]
    assert "déjà enregistré à cette date" in message


# --- Rejeu, corrections et annulation


def test_renvoyer_ne_double_pas(registre):
    """INT-10 : même clé, même contenu, une seule intervention."""
    cle, saisie = str(uuid4()), registre.saisie()
    premier = registre.envoyer(saisie, cle)
    assert registre.envoyer(saisie, cle).json() == premier.json()
    assert len(registre.liste()["interventions"]) == 1
    # Modifiée entre-temps : la perdre en silence serait pire que de le dire.
    r = registre.envoyer(saisie | {"commentaire": "vent"}, cle)
    assert r.status_code == 409
    assert "Un premier envoi est bien arrivé" in r.json()["message"]


def test_corriger_garde_tout(registre):
    """INT-8 : ancienne version, auteur, date et motif. Les identifiants restent."""
    a, b, c = registre.parcelles[:3]
    fiche = registre.creer(KOCIDE, THIOVIT, parcelles=[a, b])
    avant = {(t["amm"], t["parcelle_id"]): t["id"] for t in fiche["etat"]["traitements"]}
    saisie = fiche["saisie"]
    saisie["parcelles"] = [{"id": b}, {"id": c}]
    saisie["produits"][0]["dose"] = "3"
    saisie["produits"].append(NATIVO)
    cle = str(uuid4())
    r = registre.corriger(fiche, saisie, cle, motif="Mauvaise parcelle")
    assert r.status_code == 200, r.text
    assert registre.corriger(fiche, saisie, cle, motif="Mauvaise parcelle").status_code == 200, (
        "rejeu"
    )
    # Un motif changé entre deux envois ne se perd pas en silence.
    assert registre.corriger(fiche, saisie, cle, motif="Autre motif").status_code == 409

    apres = registre.lire(fiche["id"])
    actifs = [t for t in apres["etat"]["traitements"] if t["statut"] == "enregistre"]
    annules = [t for t in apres["etat"]["traitements"] if t["statut"] == "annule"]
    assert len(actifs) == 6
    assert {t["id"] for t in annules} == {avant["9700401", a], avant["2000018", a]}
    gardes = {t["id"] for t in actifs}
    assert {avant["9700401", b], avant["2000018", b]} <= gardes

    v2, v1 = apres["versions"]
    assert (v2["numero"], v2["action"], v2["motif"]) == (2, "correction", "Mauvaise parcelle")
    assert (v1["action"], v1["auteur"]) == ("creation", "Claire Martin")
    assert v1["etat"] == fiche["etat"]
    assert v2["etat"] == apres["etat"]


def test_correction_concurrente_ou_vide(registre):
    fiche = registre.creer()
    assert registre.corriger(fiche, fiche["saisie"]).status_code == 422
    assert registre.lire(fiche["id"])["version"] == 1
    assert registre.corriger(fiche, fiche["saisie"] | {"commentaire": "a"}).status_code == 200
    r = registre.corriger(fiche, fiche["saisie"] | {"commentaire": "b"})
    assert r.status_code == 409
    assert registre.lire(fiche["id"])["etat"]["commentaire"] == "a"


def test_annuler(registre):
    a, b = registre.parcelles[:2]
    fiche = registre.creer(parcelles=[a, b])
    saisie = fiche["saisie"] | {"parcelles": [{"id": a}]}
    assert registre.corriger(fiche, saisie).status_code == 200
    fiche = registre.lire(fiche["id"])
    assert registre.annuler(fiche, " ").json()["champ"] == "motif"
    cle = str(uuid4())
    assert registre.annuler(fiche, cle=cle).status_code == 200
    assert registre.annuler(fiche, cle=cle).status_code == 200, "rejeu"
    assert registre.annuler(fiche, "Autre motif", cle=cle).status_code == 409
    lue = registre.lire(fiche["id"])
    assert lue["statut"] == "annule"
    assert {t["statut"] for t in lue["etat"]["traitements"]} == {"annule"}
    [resume] = registre.liste()["interventions"]
    # Toujours lisible, avec ce qu'elle contenait en dernier.
    assert (resume["statut"], len(resume["parcelles"])) == ("annule", 1)
    assert registre.corriger(lue, saisie).status_code == 409


def test_le_registre_ne_se_reecrit_pas(app, registre):
    """INT-8 : la base elle-même refuse, quel que soit le code qui le tente."""
    registre.annuler(registre.creer())
    registre.creer()
    for ordre in (
        "DELETE FROM intervention",
        "DELETE FROM traitement",
        "DELETE FROM revision",
        "UPDATE revision SET motif = 'x'",
        "UPDATE intervention SET statut = 'enregistre' WHERE statut = 'annule'",
        "UPDATE traitement SET dose = '1' WHERE statut = 'annule'",
    ):
        with pytest.raises(IntegrityError, match="ne se réécrit pas"):
            with app.state.ecriture.begin() as db:
                db.execute(text(ordre))


def test_decimal_en_texte(app, registre):
    registre.creer(NATIVO)
    with app.state.lecture.begin() as db:
        assert db.scalar(text("SELECT typeof(dose) FROM traitement")) == "text"
        assert db.query(Traitement).one().dose == Decimal("0.16")


# --- Reprises et brouillons


def test_reprises(registre):
    """PRO-8 : derniers produits, sans répétition, et dernières parcelles."""
    lire = lambda: registre.compte.get(f"{URL}/reprises?etablissement_id={registre.id}").json()  # noqa: E731
    assert lire() == {"parcelles": [], "stade": None, "volume": "", "produits": []}
    a, b = registre.parcelles[:2]
    registre.creer(THIOVIT, date="2027-05-01", parcelles=[a], stade="55")
    registre.creer(NATIVO, THIOVIT | {"dose": "8"}, date="2027-05-12", parcelles=[b], volume="150")
    registre.annuler(registre.creer(KOCIDE, date="2027-05-20"))
    lues = lire()
    assert (lues["parcelles"], lues["volume"]) == ([b], "150")
    assert [(p["produit"], p["dose"]) for p in lues["produits"]] == [
        ("NATIVO", "0.16"),
        ("THIOVIT JET MICROBILLES", "8"),
    ]


def test_dupliquer(registre):
    """INT-9 : la saisie d'une intervention se renvoie telle quelle, à une autre date."""
    fiche = registre.creer(KOCIDE, THIOVIT, parcelles=registre.parcelles)
    r = registre.envoyer(fiche["saisie"] | {"date": "2027-05-26"})
    copie = registre.lire(r.json()["id"])
    assert copie["id"] != fiche["id"]
    assert copie["etat"]["date"] == "2027-05-26"
    ids = {t["id"] for x in (fiche, copie) for t in x["etat"]["traitements"]}
    assert len(ids) == 16


def test_brouillon(registre, connecte_comme):
    """Une saisie inachevée se garde, se reprend ailleurs et disparaît une fois enregistrée."""
    operateur, id = connecte_comme("operateur"), str(uuid4())
    corps = {"etablissement_id": registre.id, "saisie": {"date": "2027-05-12"}}
    assert operateur.put(f"/api/brouillons/{id}", corps).status_code == 200
    corps["saisie"]["commentaire"] = "à finir"
    assert operateur.put(f"/api/brouillons/{id}", corps).status_code == 200
    [garde] = registre.liste()["brouillons"]
    assert (garde["auteur"], garde["saisie"]["commentaire"]) == ("operateur", "à finir")
    assert registre.liste()["interventions"] == []
    assert registre.envoyer(registre.saisie(), brouillon=id).status_code == 201
    assert registre.liste()["brouillons"] == []
    operateur.put(f"/api/brouillons/{id}", corps)
    assert operateur.delete(f"/api/brouillons/{id}").status_code == 204
    assert registre.liste()["brouillons"] == []


def test_par7_la_parcelle_suit_la_campagne(app, registre):
    """Un passage d'automne compte pour la récolte suivante : sa description aussi."""
    [a, *_] = registre.parcelles
    corps = {
        "etablissement_id": registre.id,
        "campagne": "2027",
        "parcelles": [a],
        "precision": None,
        "bio": False,
    }
    assert registre.compte.put("/api/parcelles", corps).is_success
    for jour in ("2026-10-15", "2026-12-15"):
        registre.creer(date=jour, parcelles=[a])
    with app.state.lecture.begin() as db:
        lignes = db.execute(select(Intervention.jour, Traitement.bio).join(Traitement)).all()
    assert {jour.isoformat(): bio for jour, bio in lignes} == {
        "2026-10-15": True,
        "2026-12-15": False,
    }


def test_liste_par_campagne(registre):
    registre.creer(date="2026-05-01")
    registre.creer(date="2027-05-01")
    vue = registre.liste()
    assert (vue["campagne"], vue["campagnes"], len(vue["interventions"])) == (2027, [2027, 2026], 1)
    assert registre.liste(2026)["interventions"][0]["date"] == "2026-05-01"
    # ADM-13 : une campagne vide reste vide, sans en montrer une autre à sa place.
    vide = registre.liste(2025)
    assert (vide["campagne"], vide["interventions"]) == (2025, [])
