"""Mise en page commune aux PDF : registre (EXP-2) et bilan IFT (EXP-7). DESIGN-SYSTEM.md §7."""

import io
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Table,
    TableStyle,
)

from app.domain.surfaces import ares

POLICE, GRAS = "Registre", "Registre-Gras"
DOSSIER = Path(__file__).parent / "polices"
pdfmetrics.registerFont(TTFont(POLICE, DOSSIER / "AtkinsonHyperlegibleNext-Regular.ttf"))
pdfmetrics.registerFont(TTFont(GRAS, DOSSIER / "AtkinsonHyperlegibleNext-Bold.ttf"))
pdfmetrics.registerFontFamily(POLICE, normal=POLICE, bold=GRAS, italic=POLICE, boldItalic=GRAS)
CONNUS = pdfmetrics.getFont(POLICE).face.charToGlyph
REMPLACES = str.maketrans({"\u202f": "\u00a0", "≥": ">=", "≤": "<=", "µ": "u", "μ": "u"})

PAGE = landscape(A4)
MARGE = 14 * mm
LARGEUR = PAGE[0] - 2 * MARGE
# ReportLab écarte le texte des marges : on le reprend pour aligner tableaux et paragraphes.
CADRE = 6

TEXTE = ParagraphStyle("texte", fontName=POLICE, fontSize=9, leading=12)
CELLULE = ParagraphStyle("cellule", TEXTE, fontSize=8.5, leading=11)
DROITE = ParagraphStyle("droite", CELLULE, alignment=2)
PETIT = ParagraphStyle("petit", TEXTE, fontSize=7.5, leading=10)
TITRE = ParagraphStyle("titre", TEXTE, fontName=GRAS, fontSize=17, leading=21, spaceAfter=8)
NOM = ParagraphStyle("nom", TEXTE, fontName=GRAS, fontSize=13, leading=17, spaceAfter=3)
DATE = ParagraphStyle("date", TEXTE, fontName=GRAS, fontSize=11.5, leading=15, spaceBefore=12)
_STYLE = [
    ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ("LINEBELOW", (0, 0), (-1, 0), 0.9, colors.black),
    ("LINEBELOW", (0, 1), (-1, -1), 0.3, colors.grey),
    ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ("TOPPADDING", (0, 0), (-1, -1), 2),
    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
]


@dataclass(frozen=True)
class Bords:
    """En-tête et pied de chaque page."""

    siret: str
    nom: str
    debut: date
    fin: date
    edite_le: datetime


def jour(jour: date) -> str:
    return jour.strftime("%d/%m/%Y")


def brut(texte: str) -> str:
    """Le texte tel que la police peut l'écrire. Le JSON garde l'original."""
    lisible = texte.translate(REMPLACES)
    return "".join(c if c == "\n" or ord(c) in CONNUS else "?" for c in lisible)


def sur(texte: str) -> str:
    """Le texte de l'utilisateur n'est jamais lu comme une balise."""
    return escape(brut(texte), quote=False).replace("\n", "<br/>")


def surface(m2: int | None) -> str:
    return "" if m2 is None else f"{ares(m2)}\u00a0a"


def tableau(entetes: Sequence[str], lignes: list[list[str]], parts: list[int], droites=()):
    """L'en-tête se répète, et une ligne n'est jamais coupée entre deux pages."""
    styles = [DROITE if c in droites else CELLULE for c in range(len(entetes))]
    contenu = [[f"<b>{e}</b>" for e in entetes], *lignes]
    return Table(
        [[Paragraph(c, s) for c, s in zip(rang, styles, strict=True)] for rang in contenu],
        colWidths=[LARGEUR * p / sum(parts) for p in parts],
        repeatRows=1,
        splitInRow=0,
        # Pas d'en-tête seul en bas de page.
        style=TableStyle([*_STYLE, ("NOSPLIT", (0, 0), (-1, 1))]),
    )


class _Pages(Canvas):
    """Attend la dernière page pour écrire « 2 / 5 »."""

    def __init__(self, *args, bords: Bords, **options):
        super().__init__(*args, **options)
        self._pied = bords
        self._etats: list[dict] = []

    def showPage(self) -> None:  # noqa: N802
        self._etats.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        for numero, etat in enumerate(self._etats, 1):
            self.__dict__.update(etat)
            self._bords(numero)
            super().showPage()
        super().save()

    def _bords(self, numero: int) -> None:
        r = self._pied
        haut, bas = PAGE[1] - 10 * mm, 8 * mm
        periode = f"SIRET {r.siret}, du {jour(r.debut)} au {jour(r.fin)}"
        nom = brut(r.nom)
        place = LARGEUR - pdfmetrics.stringWidth(periode, POLICE, 8) - 12
        while pdfmetrics.stringWidth(nom, GRAS, 8) > place:
            nom = nom[:-2] + "…"
        self.setFont(GRAS, 8)
        self.drawString(MARGE, haut, nom)
        self.setFont(POLICE, 8)
        self.drawRightString(PAGE[0] - MARGE, haut, periode)
        self.drawString(MARGE, bas, r.edite_le.strftime("Édité le %d/%m/%Y à %H:%M"))
        self.drawRightString(PAGE[0] - MARGE, bas, f"Page {numero} / {len(self._etats)}")
        self.setLineWidth(0.4)
        self.line(MARGE, haut - 2 * mm, PAGE[0] - MARGE, haut - 2 * mm)


def composer(titre: str, bords: Bords, contenu: list) -> bytes:
    sortie = io.BytesIO()
    document = SimpleDocTemplate(
        sortie,
        pagesize=PAGE,
        leftMargin=MARGE - CADRE,
        rightMargin=MARGE - CADRE,
        topMargin=16 * mm,
        bottomMargin=15 * mm,
        title=f"{titre}, {jour(bords.debut)} au {jour(bords.fin)}",
        author=bords.nom,
        lang="fr-FR",
        pageCompression=1,
    )
    document.build(contenu, canvasmaker=lambda *a, **o: _Pages(*a, bords=bords, **o))
    return sortie.getvalue()
