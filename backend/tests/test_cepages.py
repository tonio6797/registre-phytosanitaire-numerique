"""PAR-14 : cépages repris du casier viticole. Fichiers inventés : aucun export réel ici."""

import base64
from pathlib import Path

import pytest

from app.adapters import cvi
from app.adapters.source import SourceInvalide

CVI = Path(__file__).parent / "fixtures" / "cvi"
FICHIER = (CVI / "parcellaire.csv").read_bytes()
# En-têtes d'un export des douanes du 25/12/2026, valeurs inventées.
DOUANES = (CVI / "fiche_de_compte.csv").read_bytes()


@pytest.fixture
def casier(registre):
    class Casier:
        def envoyer(self, action, fichier=FICHIER, **options):
            corps = {
                "etablissement_id": registre.id,
                "fichier": base64.b64encode(fichier).decode(),
            }
            return registre.compte.post(f"/api/cepages/{action}", corps | options)

        def importer(self, fichier=FICHIER):
            vu = self.envoyer("apercu", fichier).json()
            r = self.envoyer("import", fichier, colonnes=vu["choix"], unite=vu["unite"])
            assert r.status_code == 201, r.text
            return r.json()

        def lister(self):
            return registre.compte.get(f"/api/cepages?etablissement_id={registre.id}").json()

        def rattacher(self, plantations, parcelle_id):
            corps = {
                "etablissement_id": registre.id,
                "plantations": plantations,
                "parcelle_id": parcelle_id,
            }
            return registre.compte.put("/api/cepages/rattachements", corps)

        def parcelle(self, id):
            url = f"/api/parcelles?etablissement_id={registre.id}"
            lues = registre.compte.get(url).json()["parcelles"]
            return next(p for p in lues if p["id"] == id)

    Casier.parcelles = registre.parcelles
    return Casier()


def test_apercu_propose_sans_rien_ecrire(casier):
    vu = casier.envoyer("apercu").json()
    noms = {c: i if i is None else vu["colonnes"][i]["nom"] for c, i in vu["choix"].items()}
    assert noms == {
        "cepage": "Libellé cépage",
        "surface": "Superficie (ha)",
        "commune": "Commune",
        "section": "Section",
        "numero": "N° parcelle",
        "lieu_dit": "Lieu-dit",
        "ordre": None,
        "annee": "Campagne de plantation",
    }
    assert vu["unite"] == "ha"
    assert vu["cepages"] == [
        {"cepage": "Pinot noir N", "nombre": 3, "surface_m2": 5512},
        {"cepage": "Chardonnay B", "nombre": 1, "surface_m2": 1000},
    ]
    assert (vu["plantations"], vu["sans_cepage"], vu["surfaces_illisibles"]) == (4, 1, ["abc"])
    assert casier.lister() == []


def test_colonnes_choisies_a_la_main(casier):
    """Une proposition fausse se corrige ; sans colonne de cépage, rien n'est importé."""
    choix = casier.envoyer("apercu").json()["choix"]
    vu = casier.envoyer("apercu", colonnes=choix | {"cepage": 6}, unite="a").json()
    assert vu["cepages"][0]["cepage"] == "SO4"
    assert vu["surface_m2"] == 65
    sans = choix | {"cepage": None}
    assert casier.envoyer("apercu", colonnes=sans).json()["plantations"] == 0
    refus = casier.envoyer("import", colonnes=sans, unite="ha")
    assert (refus.status_code, refus.json()["champ"]) == (422, "cepage")
    assert casier.envoyer("apercu", colonnes=choix | {"cepage": 99}).status_code == 422
    assert casier.envoyer("apercu", colonnes={"cepage": 0}).status_code == 422
    assert casier.envoyer("apercu", unite="mètre").status_code == 422


def test_rattachement(casier):
    assert casier.importer() == {"plantations": 4, "rattachees": 0}
    lignes = casier.lister()
    assert [(p["section"], p["numero"]) for p in lignes][:2] == [("0A", "0012")] * 2
    parcelle, autre = casier.parcelles[:2]
    assert casier.parcelle(parcelle)["cepages"] == []
    assert casier.rattacher([p["id"] for p in lignes[:2]], parcelle).status_code == 204
    assert casier.parcelle(parcelle)["cepages"] == [
        {
            "cepage": "Pinot noir N",
            "surface_m2": 2512,
            "annee": "1998/1999",
            "lieu_dit": "Les Essais",
        },
        {
            "cepage": "Chardonnay B",
            "surface_m2": 1000,
            "annee": "2004/2005",
            "lieu_dit": "Les Essais",
        },
    ]
    assert casier.rattacher([lignes[1]["id"]], None).status_code == 204
    assert len(casier.parcelle(parcelle)["cepages"]) == 1
    assert casier.rattacher([lignes[0]["id"]], 9999).status_code == 422
    assert casier.rattacher([9999], autre).status_code == 409
    assert casier.rattacher([], autre).status_code == 409


def test_par16_reprendre_la_surface_du_casier(casier, registre):
    """PAR-16 : le casier donne la surface plantée, l'exploitant choisit de la reprendre."""
    casier.importer()
    lignes = {(p["section"], p["cepage"]): p["id"] for p in casier.lister()}
    a, b = casier.parcelles[:2]
    avant = casier.parcelle(a)
    assert avant["surface_cvi_m2"] is None
    casier.rattacher([lignes["0A", "Pinot noir N"], lignes["0A", "Chardonnay B"]], a)
    assert casier.parcelle(a)["surface_cvi_m2"] == 3512
    # Une plantation sans surface lisible : le total serait faux.
    casier.rattacher([lignes["ZC", "Pinot noir N"], lignes["AB", "Pinot noir N"]], b)
    assert casier.parcelle(b)["surface_cvi_m2"] is None
    ancien = registre.creer(parcelles=[a])

    def reprendre(*choix):
        corps = {"etablissement_id": registre.id, "campagne": avant["campagne"]}
        corps["choix"] = [{"parcelle_id": p, "surface_m2": s} for p, s in choix]
        return registre.compte.put("/api/parcelles/surfaces", corps)

    # Tout ou rien : une parcelle refusée laisse l'autre telle quelle.
    assert reprendre((a, 3512), (b, 3000)).status_code == 409
    assert reprendre((a, 3511)).status_code == 409
    assert reprendre((9999, 1)).status_code == 422
    assert reprendre().status_code == 422
    assert casier.parcelle(a)["surface_m2"] == avant["surface_m2"]
    assert reprendre((a, 3512)).json() == {"parcelles": 1}
    lue = casier.parcelle(a)
    assert (lue["surface_m2"], lue["surface_saisie"]) == (3512, True)
    # Le registre ne bouge pas.
    assert registre.lire(ancien["id"])["etat"] == ancien["etat"]


def test_nouvel_import_garde_les_rattachements(casier):
    casier.importer()
    casier.rattacher([p["id"] for p in casier.lister()], casier.parcelles[0])
    # Le Chardonnay est arraché, le clos est surgreffé.
    suivant = FICHIER.replace(b"Chardonnay B", b"").replace(
        b"0107;1;Pinot noir N", b"0107;1;Aligot\xe9 B"
    )
    assert casier.envoyer("apercu", suivant).json()["remplacees"] == 4
    assert casier.importer(suivant) == {"plantations": 3, "rattachees": 2}
    assert {p["cepage"]: p["parcelle_id"] for p in casier.lister()}["Aligoté B"] is None


def test_doublon_reparti_entre_deux_parcelles(casier):
    """Rien ne dit laquelle est laquelle : l'exploitant choisit de nouveau."""
    double = FICHIER + b"Beaune;;ZC;0107;1;Pinot noir N;;0,1000;;2010/2011\n"
    casier.importer(double)
    memes = [p["id"] for p in casier.lister() if p["section"] == "ZC"]
    for ligne, parcelle in zip(memes, casier.parcelles, strict=False):
        casier.rattacher([ligne], parcelle)
    assert casier.importer(double)["rattachees"] == 0


def test_parcelle_supprimee_libere_ses_plantations(casier, registre):
    casier.importer()
    casier.rattacher([casier.lister()[0]["id"]], casier.parcelles[0])
    assert registre.compte.delete(f"/api/parcelles/{casier.parcelles[0]}").status_code == 204
    assert casier.lister()[0]["parcelle_id"] is None


def test_reserve_a_l_exploitant(casier, registre, connecte_comme):
    adresse = f"/api/cepages?etablissement_id={registre.id}"
    assert connecte_comme("operateur").get(adresse).status_code == 403


@pytest.mark.parametrize(
    ("contenu", "message"),
    [
        (b"PK\x03\x04", "classeur Excel"),
        (b"a\0b", "pas un tableau"),
        (b"", "pas un tableau"),
        (b"bonjour", "pas un tableau"),
        ("Cépage;Surface\n".encode(), "aucune parcelle"),
    ],
)
def test_fichier_refuse(contenu, message):
    with pytest.raises(SourceInvalide, match=message):
        cvi.lire_tableau(contenu)


@pytest.mark.parametrize("separateur", [";", ",", "\t"])
def test_variantes_de_format(separateur):
    lignes = [["CEPAGE", "SURFACE", "N° PARCELLE"], ["Merlot N", '"1 a, ou 2"', "0001"]]
    texte = "\r\n".join(separateur.join(x) for x in lignes)
    tableau = cvi.lire_tableau(b"\xef\xbb\xbf" + texte.encode())
    assert [c.nom for c in tableau.colonnes] == lignes[0]
    assert tableau.lignes == [["Merlot N", "1 a, ou 2", "0001"]], "les zéros de tête restent"


def test_colonnes_trompeuses_ecartees():
    contenu = "Porte-greffe cépage;Écart parcelle;Cépage\nSO4;1;Merlot N\n".encode()
    choix = cvi.proposer_colonnes(cvi.lire_tableau(contenu))
    assert (choix["cepage"], choix["numero"], choix["surface"]) == (2, None, None)


@pytest.mark.parametrize(
    ("valeur", "unite", "m2"),
    [
        ("0,2512", "ha", 2512),
        ("0.00015", "ha", 2),
        ("25,12", "a", 2512),
        ("2 512", "ca", 2512),
        ("2\u202f512", "ca", 2512),
        ("1 ha 25 a 12 ca", "ca", 12512),
        ("25 a", "ha", 2500),
        ("0", "ha", None),
        ("-1", "ha", None),
        ("1,2,3", "ha", None),
        ("99999", "ha", None),
    ],
)
def test_surfaces(valeur, unite, m2):
    assert cvi.lire_surface(valeur, unite) == m2


def test_unite_proposee():
    def unite(nom, valeur):
        tableau = cvi.lire_tableau(f"Cépage;{nom}\nMerlot N;{valeur}\n".encode())
        return cvi.proposer_unite(tableau, 1)

    assert unite("Superficie (ares)", "25") == "a"
    assert unite("Contenance ca", "2512") == "ca"
    assert unite("Superficie", "0,25") == "ha"
    assert unite("Superficie", "2512") == "ca"


def test_fichier_des_douanes(casier):
    vu = casier.envoyer("apercu", DOUANES).json()
    noms = {c: i if i is None else vu["colonnes"][i]["nom"] for c, i in vu["choix"].items()}
    assert noms == {
        "cepage": "Libellé cépage",
        "surface": "Superficie de la plantation",
        "commune": "Libellé de la commune",
        "section": None,
        "numero": "Référence cadastrale de la parcelle",
        "lieu_dit": "Lieu-dit",
        "ordre": "Numéro d'ordre de la plantation sur la parcelle",
        "annee": "Campagne de plantation",
    }
    assert (vu["unite"], vu["surface_m2"], vu["sans_cepage"]) == ("ha", 6512, 0)
    assert (vu["premiere"]["section"], vu["premiere"]["numero"]) == ("0A", "0012")
    casier.importer(DOUANES)
    lignes = casier.lister()
    assert [(p["section"], p["numero"], p["annee"]) for p in lignes] == [
        ("0A", "0012", "1998-1999"),
        ("0A", "0012", "1998-1999"),
        ("ZC", "0107", None),
    ]
    # Même cépage, même année, même référence : le numéro d'ordre les distingue.
    for ligne, parcelle in zip(lignes, casier.parcelles, strict=False):
        casier.rattacher([ligne["id"]], parcelle)
    assert casier.importer(DOUANES) == {"plantations": 3, "rattachees": 3}
    assert [p["parcelle_id"] for p in casier.lister()] == casier.parcelles[:3]


def test_communes_distinguees_sans_colonne_de_commune(casier):
    """Même section et même numéro dans deux communes : l'INSEE de la référence les sépare."""
    fichier = b"Cepage;Reference cadastrale\nMerlot N;210054   0A0012\nMerlot N;210999   0A0012\n"
    casier.importer(fichier)
    lignes = casier.lister()
    assert {(p["commune"], p["insee"]) for p in lignes} == {(None, "21054"), (None, "21999")}
    liens = dict(zip((p["insee"] for p in lignes), casier.parcelles, strict=False))
    for p in lignes:
        casier.rattacher([p["id"]], liens[p["insee"]])
    assert casier.importer(fichier)["rattachees"] == 2
    assert {p["insee"]: p["parcelle_id"] for p in casier.lister()} == liens


@pytest.mark.parametrize("commune", ["21054", "Beaune"])
def test_autre_ecriture_de_la_reference_au_reimport(casier, commune):
    """« 0A, 1 » puis « a, 0001 » : même plantation, le rattachement est gardé."""

    def fichier(section, numero):
        entete = "Cépage;Commune;Section;Numéro parcelle"
        return f"{entete}\nMerlot N;{commune};{section};{numero}\n".encode()

    casier.importer(fichier("0A", "1"))
    casier.rattacher([casier.lister()[0]["id"]], casier.parcelles[0])
    assert casier.importer(fichier("a", "0001"))["rattachees"] == 1
    assert casier.importer(fichier("B", "0001"))["rattachees"] == 0


@pytest.mark.parametrize(
    ("reference", "lue"),
    [
        ("210054 0A0012", ("21054", "0A", "0012")),
        ("210054 990001", ("21054", "99", "0001")),
        ("210054 A0012", ("21054", "A", "0012")),
        ("2A0004 ZX0999", ("2A004", "ZX", "0999")),
        ("210054123ZX0999", ("21054", "123 ZX", "0999")),
        ("210054000ZX0999", ("21054", "ZX", "0999")),
        # Forme inconnue : rien n'est deviné.
        ("974411 ZX0999", (None, "ZX", "0999")),
        ("0012", (None, None, "0012")),
        ("Beaune 0A 12", (None, None, "Beaune 0A 12")),
    ],
)
def test_reference_cadastrale(reference, lue):
    assert cvi.decouper_reference(reference) == lue


def test_ecran_perime_apres_un_nouvel_import(casier):
    """Un onglet resté ouvert ne rattache pas les plantations d'un autre import (PAR-14)."""
    casier.importer()
    perimees = [p["id"] for p in casier.lister()]
    casier.importer()
    assert casier.rattacher(perimees[:1], casier.parcelles[0]).status_code == 409
    assert all(p["parcelle_id"] is None for p in casier.lister())
