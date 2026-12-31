"""Registre lisible par l'humain (EXP-2, EXP-5). Mise en page : DESIGN-SYSTEM.md §7."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

from reportlab.platypus import KeepTogether, Paragraph, Spacer

from app.adapters import pdf
from app.adapters.pdf import DATE, NOM, PETIT, TEXTE, TITRE, jour, sur, surface, tableau
from app.domain.controles import localisation_rpg
from app.domain.doses import ecrire

INTITULE = "Registre d'utilisation des produits phytopharmaceutiques"
MANQUANT = "<b>manquant</b>"


@dataclass(frozen=True)
class Passage:
    """Une intervention : tous ses produits ont été appliqués sur toutes ses parcelles."""

    id: str
    entete: dict
    produits: list[dict]
    parcelles: list[dict]


@dataclass(frozen=True)
class Registre:
    siret: str
    nom: str
    # Intitulé et valeur, déjà débarrassés des mentions vides.
    mentions: Sequence[tuple[str, str]]
    debut: date
    fin: date
    edite_le: datetime
    passages: Sequence[Passage]
    traitements: int
    incomplets: int
    communes: dict[str, str]
    stades: dict[str, str]


def _ou_manquant(texte: str | None) -> str:
    return sur(texte) if texte else MANQUANT


def _localisation(x: dict, communes: dict[str, str]) -> str:
    if localisation_rpg(x["ilot"], x["numero"], x["insee"]):
        nom = communes.get(x["insee"])
        commune = f"{nom} ({x['insee']})" if nom else x["insee"]
        return sur(f"Îlot {x['ilot']}, parcelle {x['numero']}, {commune}")
    if x["latitude"] is not None and x["longitude"] is not None:
        return sur(f"GPS {x['latitude']:.5f}, {x['longitude']:.5f}")
    connus = (("Îlot", x["ilot"]), ("parcelle", x["numero"]), ("commune", x["insee"]))
    return ", ".join([f"{nom} {sur(v)}" for nom, v in connus if v] + [MANQUANT])


def _rentree(rentree: dict) -> str:
    moment = rentree.get("moment")
    if moment:
        moment = datetime.fromisoformat(moment).strftime("%d/%m/%Y à %H:%M")
    valeurs = (
        ("délai", rentree.get("delai")),
        ("moment", moment),
        ("lieu", rentree.get("lieu")),
        ("motif", rentree.get("motif")),
        ("mesures", rentree.get("mesures")),
    )
    return "<b>Rentrée anticipée</b> : " + " ; ".join(
        f"{nom} : {_ou_manquant(valeur)}" for nom, valeur in valeurs
    )


def _passage(p: Passage, registre: Registre) -> list:
    e = p.entete
    heures = {
        (True, True): f", de {e['heure_debut']} à {e['heure_fin']}",
        (True, False): f", à partir de {e['heure_debut']}",
        (False, True): f", jusqu'à {e['heure_fin']}",
    }.get((bool(e["heure_debut"]), bool(e["heure_fin"])), "")
    if e["prestataire_siret"]:
        qui = f"{e['prestataire_nom']}, SIRET {e['prestataire_siret']}, pour "
    else:
        qui = ""
    faits = [
        f"<b>Applicateur</b> : {sur(qui)}"
        f"{sur(e['exploitation_nom'])}, SIRET {e['exploitation_siret']}"
    ]
    if e["stade"]:
        libelle = registre.stades.get(e["stade"])
        nom = e["stade"] if e["stade"].startswith("Stade") else f"BBCH {e['stade']}"
        faits.append(f"<b>Vigne</b> : {sur(nom)}" + (f", {sur(libelle)}" if libelle else ""))
    if e["volume"] is not None:
        faits.append(f"<b>Bouillie</b> : {ecrire(e['volume'])} L/ha")
    if e["rentree"] is not None:
        faits.append(_rentree(e["rentree"]))
    if e["commentaire"]:
        faits.append(f"<b>Commentaire</b> : {sur(e['commentaire'])}")
    produits = tableau(
        ["Produit", "N° AMM", "Dose", "Cible", "Mode d'application"],
        [
            [
                sur(x["produit"]),
                _ou_manquant(x["amm"]),
                sur(f"{ecrire(x['dose'])}\u00a0{x['unite']}"),
                _ou_manquant(x["cible"]),
                sur(x["mode"] or ""),
            ]
            for x in p.produits
        ],
        [32, 12, 16, 24, 20],
        droites=(2,),
    )
    parcelles = tableau(
        [
            f"Parcelle, le {jour(e['jour'])}",
            "Localisation",
            "Surface traitée",
            "Surface totale",
            "Bio",
        ],
        [
            [
                sur(x["parcelle"]),
                _localisation(x, registre.communes),
                surface(x["surface_traitee_m2"]),
                surface(x["surface_parcelle_m2"]),
                "Oui" if x["bio"] else "Non",
            ]
            for x in p.parcelles
        ],
        [32, 42, 14, 14, 6],
        droites=(2, 3),
    )
    tete = [
        Paragraph(f"{jour(e['jour'])}{heures}", DATE),
        Paragraph(f"Intervention {p.id}", PETIT),
        *(Paragraph(f, TEXTE) for f in faits),
        Spacer(0, 4),
        produits,
        Spacer(0, 4),
    ]
    return [KeepTogether(tete), parcelles]


def _accueil(r: Registre) -> list:
    s = "s" if r.traitements > 1 else ""
    n = "s" if len(r.passages) > 1 else ""
    compte = f"{r.traitements} traitement{s}, {len(r.passages)} intervention{n}"
    contenu = [
        Paragraph(INTITULE, TITRE),
        Paragraph(sur(r.nom), NOM),
        *(Paragraph(f"<b>{nom}</b> : {sur(valeur)}", TEXTE) for nom, valeur in r.mentions),
        Spacer(0, 8),
        Paragraph(f"<b>Période</b> : du {jour(r.debut)} au {jour(r.fin)}", TEXTE),
        Paragraph(f"<b>Contenu</b> : {compte}. Culture : vigne (VITVI).", TEXTE),
        Paragraph(
            "Un traitement est un produit appliqué sur une parcelle. Les produits d'une "
            "intervention ont été appliqués sur toutes ses parcelles.",
            TEXTE,
        ),
    ]
    if r.incomplets:
        suite = "s sont incomplets" if r.incomplets > 1 else " est incomplet"
        contenu += [
            Spacer(0, 6),
            Paragraph(
                f"<b>{r.incomplets} traitement{suite}.</b> "
                "Chaque donnée absente est marquée « manquant ».",
                TEXTE,
            ),
        ]
    if not r.passages:
        contenu += [Spacer(0, 8), Paragraph("Aucun traitement enregistré sur la période.", TEXTE)]
    return contenu


def composer(registre: Registre) -> bytes:
    contenu = _accueil(registre)
    for passage in registre.passages:
        contenu += _passage(passage, registre)
    r = registre
    return pdf.composer(INTITULE, pdf.Bords(r.siret, r.nom, r.debut, r.fin, r.edite_le), contenu)
