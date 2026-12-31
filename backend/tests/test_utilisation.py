"""PRO-9 : produits utilisés pendant la campagne et nombre d'applications."""

from datetime import date

from app.services import interventions
from tests.registre import KOCIDE, NATIVO, THIOVIT


def lire(registre, annee=None):
    suite = f"&annee={annee}" if annee else ""
    r = registre.compte.get(f"/api/produits/utilises?etablissement_id={registre.id}{suite}")
    assert r.status_code == 200, r.text
    return r.json()


def test_rien_encore(registre):
    assert lire(registre) == {"annee": 2027, "produits": []}


def test_maximum_par_parcelle(registre):
    a, b = registre.parcelles[:2]
    registre.creer(NATIVO, THIOVIT, date="2027-05-01", parcelles=[a])
    registre.creer(NATIVO, date="2027-05-02", parcelles=[b])
    registre.annuler(registre.creer(NATIVO, date="2027-05-03", parcelles=[a]))
    lue = lire(registre)
    assert [p["nom"] for p in lue["produits"]] == ["NATIVO", "THIOVIT JET MICROBILLES"]
    nativo = lue["produits"][0]
    # Deux passages, mais une seule application sur chaque parcelle.
    assert (nativo["passages"], nativo["dernier"]) == (2, "2027-05-02")
    [usage] = nativo["usages"]
    assert (usage["cible"], usage["applications"], usage["maximum"]) == ("Oïdium(s)", 1, 2)
    assert len(usage["parcelles"]) == 2
    assert nativo["produit"]["amm"] == NATIVO["amm"]
    for jour in ("2027-05-15", "2027-05-29"):
        registre.creer(NATIVO, date=jour, parcelles=[a])
    [usage] = lire(registre)["produits"][0]["usages"]
    # Au-delà du maximum : compté tel quel, sur la seule parcelle concernée.
    assert (usage["applications"], len(usage["parcelles"])) == (3, 1)


def test_chaque_cible_a_part(registre):
    registre.creer(NATIVO, date="2027-05-01")
    registre.creer(NATIVO | {"cible": "Cible inconnue"}, date="2027-05-15")
    [nativo] = lire(registre)["produits"]
    # Règle 9 : sans usage identique, aucun maximum n'est supposé.
    assert [(u["cible"], u["applications"], u["maximum"]) for u in nativo["usages"]] == [
        ("Cible inconnue", 1, None),
        ("Oïdium(s)", 1, 2),
    ]


def test_produit_sans_amm(registre):
    registre.creer(THIOVIT | {"amm": None, "nom": "Tisane d'ortie", "cible": None, "mode": None})
    [tisane] = lire(registre)["produits"]
    assert (tisane["amm"], tisane["nom"], tisane["produit"]) == (None, "Tisane d'ortie", None)
    assert tisane["usages"][0]["maximum"] is None


def test_campagne_de_vendange_a_vendange(registre, monkeypatch):
    a, b = registre.parcelles[:2]
    registre.creer(KOCIDE, date="2026-10-15", parcelles=[a, b])
    registre.creer(NATIVO, date="2027-05-01", parcelles=[a])
    assert [p["nom"] for p in lire(registre)["produits"]] == ["NATIVO"]
    # Vendange finie plus tôt sur une seule parcelle : son cuivre d'octobre passe en 2027.
    corps = {
        "etablissement_id": registre.id,
        "jour": "2026-09-20",
        "parcelles": [a],
    }
    r = registre.compte.put("/api/ift/vendanges/2026/parcelles", corps)
    assert r.status_code == 204, r.text
    [kocide, _] = lire(registre)["produits"]
    assert (kocide["nom"], len(kocide["usages"][0]["parcelles"])) == ("KOCIDE 2000", 1)
    # L'hiver suivant, rien n'est encore traité : la dernière campagne reste visible.
    monkeypatch.setattr(interventions, "aujourd_hui", lambda: date(2027, 12, 1))
    lue = lire(registre)
    assert (lue["annee"], len(lue["produits"])) == (2027, 2)
    # ADM-13 : celle choisie dans l'en-tête, même vide.
    assert [p["nom"] for p in lire(registre, 2026)["produits"]] == ["KOCIDE 2000"]
    assert lire(registre, 2028) == {"annee": 2028, "produits": []}
