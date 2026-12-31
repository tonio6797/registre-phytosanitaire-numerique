"""Bilan IFT d'une campagne en PDF et en CSV (EXP-7)."""

import csv
import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from reportlab.platypus import KeepTogether, Paragraph, Spacer

from app.adapters import pdf
from app.adapters.pdf import DATE, NOM, PETIT, TEXTE, TITRE, jour, sur
from app.adapters.pdf import surface as ecrire_surface
from app.adapters.tableur import cellule_csv
from app.domain.ift import ZERO, Segment, Totaux, ecrire_ift
from app.domain.surfaces import ares

SEGMENTS = {
    Segment.FONGICIDES: "Fongicides",
    Segment.HERBICIDES: "Herbicides",
    Segment.BIOCONTROLE: "Biocontrôle",
    Segment.INSECTICIDES: "Insecticides et acaricides",
    Segment.AUTRES: "Autres",
    Segment.SEMENCES: "Traitement des plants",
}
# Toujours affichés, même nuls.
PRINCIPAUX = tuple(SEGMENTS)[:5]

COLONNES = (
    "campagne",
    "date",
    "parcelle",
    "surfaceParcelleAres",
    "produit",
    "numeroAMM",
    "cible",
    "segment",
    "ift",
    "calcul",
    "remarques",
    "campagneDoses",
    "idTraitement",
)


@dataclass(frozen=True)
class Ligne:
    id: str
    jour: date
    produit: str
    amm: str | None
    cible: str | None
    segment: Segment | None
    valeur: Decimal | None
    operation: str
    remarques: list[str]


@dataclass(frozen=True)
class ParcelleBilan:
    nom: str
    surface_m2: int | None
    totaux: Totaux
    lignes: list[Ligne]
    # Premier et dernier jour, si la parcelle a sa propre fin de vendange.
    campagne: tuple[date, date] | None = None


@dataclass(frozen=True)
class Bilan:
    siret: str
    nom: str
    mentions: Sequence[tuple[str, str]]
    annee: int
    debut: date
    fin: date
    edite_le: datetime
    campagne_doses: int
    surface_m2: int
    # Vide : aucune surface connue.
    totaux: Totaux | None
    # Hypothèses et réserves, en phrases.
    reserves: list[str]
    parcelles: list[ParcelleBilan]


def _total(totaux: Totaux) -> Decimal:
    return sum(totaux.values(), ZERO)


def _segments(totaux: Totaux) -> list[Segment]:
    return [s for s in SEGMENTS if s in PRINCIPAUX or s in totaux]


def _accueil(b: Bilan) -> list:
    colonnes = _segments(b.totaux or {})
    if b.totaux is None:
        resultat, tableau = "non calculable", []
    else:
        resultat = ecrire_ift(_total(b.totaux))
        lignes = [[SEGMENTS[s], ecrire_ift(b.totaux.get(s, ZERO))] for s in colonnes]
        tableau = [pdf.tableau(["Segment", "IFT"], lignes, [80, 20], droites=(1,))]
    return [
        Paragraph(f"Bilan IFT de la campagne {b.annee}", TITRE),
        Paragraph(sur(b.nom), NOM),
        *(Paragraph(f"<b>{nom}</b> : {sur(valeur)}", TEXTE) for nom, valeur in b.mentions),
        Spacer(0, 8),
        Paragraph(f"<b>Campagne</b> : du {jour(b.debut)} au {jour(b.fin)}", TEXTE),
        Paragraph(
            f"<b>Doses de référence</b> : {b.campagne_doses - 1}/{b.campagne_doses}, "
            "ministère de l'agriculture",
            TEXTE,
        ),
        *(Paragraph(sur(r), TEXTE) for r in b.reserves),
        Paragraph(f"IFT de l'exploitation : {resultat}", DATE),
        Paragraph(
            "L'IFT (indicateur de fréquence de traitements) compte les doses de référence "
            "appliquées. Celui de l'exploitation est la moyenne des parcelles, pondérée par leur "
            f"surface, parcelles non traitées comprises : {ecrire_surface(b.surface_m2)} en tout. "
            "Ce bilan n'est pas l'IFT signé par le ministère.",
            TEXTE,
        ),
        Spacer(0, 6),
        *tableau,
        Paragraph("Par parcelle", DATE),
        pdf.tableau(
            ["Parcelle", "Surface", *(SEGMENTS[s] for s in colonnes), "Total"],
            [
                [
                    sur(p.nom),
                    ecrire_surface(p.surface_m2) or "inconnue",
                    *(ecrire_ift(p.totaux.get(s, ZERO)) for s in colonnes),
                    f"<b>{ecrire_ift(_total(p.totaux))}</b>",
                ]
                for p in b.parcelles
            ],
            [30, 14, *(14 for _ in colonnes), 9],
            droites=range(1, len(colonnes) + 3),
        ),
    ]


def _detail(p: ParcelleBilan) -> list:
    tableau = pdf.tableau(
        ["Date", "Produit", "Cible", "Segment", "Calcul", "IFT"],
        [
            [
                jour(x.jour),
                sur(x.produit) + (f"<br/>AMM {x.amm}" if x.amm else ""),
                sur(x.cible or ""),
                SEGMENTS[x.segment] if x.segment else "",
                "<br/>".join(map(sur, (x.operation, *x.remarques))),
                "" if x.valeur is None else ecrire_ift(x.valeur),
            ]
            for x in p.lignes
        ],
        [11, 22, 16, 16, 48, 8],
        droites=(5,),
    )
    titre = f"{p.nom}, IFT {ecrire_ift(_total(p.totaux))}"
    # Le titre reste avec le début de son tableau, qui peut courir sur plusieurs pages.
    bornes = []
    if p.campagne:
        debut, fin = map(jour, p.campagne)
        bornes = [Paragraph(f"Campagne de cette parcelle : du {debut} au {fin}.", TEXTE)]
    return [Paragraph(sur(titre), DATE), *bornes, Spacer(0, 2), tableau]


def en_pdf(b: Bilan) -> bytes:
    contenu = _accueil(b)
    traitees = [p for p in b.parcelles if p.lignes]
    if traitees:
        contenu.append(
            KeepTogether(
                [
                    Paragraph("Détail des calculs", DATE),
                    Paragraph(
                        "IFT = dose appliquée ÷ dose de référence × part de la surface traitée.",
                        PETIT,
                    ),
                ]
            )
        )
    else:
        contenu += [Spacer(0, 8), Paragraph("Aucun traitement pendant cette campagne.", TEXTE)]
    for p in traitees:
        contenu += _detail(p)
    bords = pdf.Bords(b.siret, b.nom, b.debut, b.fin, b.edite_le)
    return pdf.composer(f"Bilan IFT {b.annee}", bords, contenu)


def _nombre(valeur: Decimal) -> str:
    """Virgule décimale : ce fichier est lu par un tableur français, pas par une machine."""
    return f"{valeur:.4f}".replace(".", ",")


def en_csv(b: Bilan) -> bytes:
    """Une ligne par traitement, et une par parcelle sans traitement : elle compte aussi."""
    sortie = io.StringIO(newline="")
    ecrivain = csv.writer(sortie, delimiter=";")
    ecrivain.writerow(COLONNES)
    for p in b.parcelles:
        surface = "" if p.surface_m2 is None else ares(p.surface_m2, "")
        nom = cellule_csv(p.nom)
        if not p.lignes:
            vides = [""] * 4
            ecrivain.writerow(
                [b.annee, "", nom, surface, *vides, _nombre(ZERO), "Aucun traitement"]
                + ["", b.campagne_doses, ""]
            )
        for x in p.lignes:
            ecrivain.writerow(
                [
                    b.annee,
                    jour(x.jour),
                    nom,
                    surface,
                    cellule_csv(x.produit),
                    x.amm or "",
                    cellule_csv(x.cible or ""),
                    SEGMENTS[x.segment] if x.segment else "",
                    "" if x.valeur is None else _nombre(x.valeur),
                    x.operation,
                    " ".join(x.remarques),
                    b.campagne_doses,
                    x.id,
                ]
            )
    return sortie.getvalue().encode("utf-8-sig")
