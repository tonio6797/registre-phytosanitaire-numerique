"""Export du registre d'un établissement sur une période (EXP-1 à EXP-5)."""

import io
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.adapters.dgal import notice_2026_09 as notice
from app.adapters.dgal import pdf
from app.adapters.dgal_references import stades_vigne
from app.db.models import Etablissement, Intervention
from app.erreurs import ErreurMetier
from app.services import communes, etablissements, interventions

# Mentions de l'en-tête, dans l'ordre d'affichage (ADM-6).
MENTIONS: tuple[tuple[str, Callable[[Etablissement], str | None]], ...] = (
    ("SIRET", lambda e: e.siret),
    ("SIREN", lambda e: e.siren),
    ("Forme juridique", lambda e: e.forme_juridique),
    ("Capital social", lambda e: e.capital),
    ("Adresse", lambda e: _adresse(e)),
    ("Siège social", lambda e: e.siege),
    ("RCS", lambda e: e.ville_rcs),
    ("Numéro de TVA", lambda e: e.numero_tva),
    ("Code NAF (APE)", lambda e: e.code_naf),
    ("PACAGE", lambda e: e.pacage),
    ("Téléphone", lambda e: e.telephone),
    ("Courriel", lambda e: e.courriel),
)


@dataclass(frozen=True)
class Incomplete:
    id: str
    jour: date
    produits: list[str]
    parcelles: list[str]
    manques: list[str]


@dataclass(frozen=True)
class Apercu:
    debut: date
    fin: date
    interventions: int
    traitements: int
    traitements_incomplets: int
    incompletes: list[Incomplete]
    brouillons: int


def _adresse(e: Etablissement) -> str | None:
    ville = " ".join(filter(None, (e.code_postal, e.commune)))
    return ", ".join(filter(None, (e.adresse, ville))) or None


def mentions(e: Etablissement) -> list[tuple[str, str]]:
    return [(nom, valeur) for nom, lire in MENTIONS if (valeur := lire(e))]


def _controler(debut: date, fin: date) -> None:
    if fin < debut:
        raise ErreurMetier("La fin de la période précède son début.", "fin")


def _lister(db: Session, etablissement_id: int, debut: date, fin: date) -> list[Intervention]:
    """Du plus ancien au plus récent, sans ce qui est annulé."""
    return list(
        db.scalars(
            select(Intervention)
            .where(
                Intervention.etablissement_id == etablissement_id,
                Intervention.statut == interventions.ENREGISTRE,
                Intervention.jour.between(debut, fin),
            )
            .options(selectinload(Intervention.traitements))
            .order_by(Intervention.jour, Intervention.heure_debut, Intervention.cree_le)
        )
    )


def _dans(valeur: str, debut: date, fin: date) -> bool:
    try:
        return debut <= date.fromisoformat(valeur) <= fin
    except ValueError:
        # Date encore vide : ce brouillon concerne peut-être la période.
        return True


def apercu(db: Session, etablissement_id: int, debut: date, fin: date) -> Apercu:
    """Ce que contiendra l'export et ce qui y manquera."""
    etablissements.exploitation(db, etablissement_id)
    _controler(debut, fin)
    lignes = _lister(db, etablissement_id, debut, fin)
    traitements = incomplets = 0
    incompletes = []
    for i in lignes:
        lue = interventions.relire(i)
        traitements += len(lue.produits) * len(lue.parcelles)
        if manques := interventions.a_completer(lue):
            incomplets += interventions.incomplets(lue)
            incompletes.append(
                Incomplete(
                    id=i.id,
                    jour=i.jour,
                    produits=[p["produit"] for p in lue.produits],
                    parcelles=[x["parcelle"] for x in lue.parcelles],
                    manques=manques,
                )
            )
    return Apercu(
        debut=debut,
        fin=fin,
        interventions=len(lignes),
        traitements=traitements,
        traitements_incomplets=incomplets,
        incompletes=incompletes,
        brouillons=sum(
            _dans(b.saisie.get("date") or "", debut, fin)
            for b in interventions.brouillons(db, etablissement_id)
        ),
    )


def _registre(db: Session, e: Etablissement, debut: date, fin: date, trouvees) -> pdf.Registre:
    lues = [(i, interventions.relire(i)) for i in trouvees]
    return pdf.Registre(
        siret=e.siret,
        nom=e.nom,
        mentions=mentions(e),
        debut=debut,
        fin=fin,
        edite_le=datetime.now(interventions.PARIS),
        passages=[pdf.Passage(i.id, lue.entete, lue.produits, lue.parcelles) for i, lue in lues],
        traitements=sum(len(lue.produits) * len(lue.parcelles) for _, lue in lues),
        incomplets=sum(interventions.incomplets(lue) for _, lue in lues),
        communes=communes.noms(db, {x["insee"] for _, lue in lues for x in lue.parcelles}),
        stades={s.code: s.libelle for s in stades_vigne()},
    )


def archive(db: Session, etablissement_id: int, debut: date, fin: date) -> tuple[str, bytes]:
    """Nom et contenu du ZIP : le PDF pour lire, le JSON et le CSV pour les machines."""
    _controler(debut, fin)
    e = etablissements.exploitation(db, etablissement_id)
    trouvees = _lister(db, etablissement_id, debut, fin)
    lignes = [
        notice.ligne(i, t)
        for i in trouvees
        for t in i.traitements
        if t.statut == interventions.ENREGISTRE
    ]
    nom = f"registre_{e.siret}_{debut.isoformat()}_{fin.isoformat()}"
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as zip:
        zip.writestr(f"{nom}.pdf", pdf.composer(_registre(db, e, debut, fin, trouvees)))
        zip.writestr(f"{nom}.json", notice.en_json(lignes))
        zip.writestr(f"{nom}.csv", notice.en_csv(lignes))
    return f"{nom}.zip", sortie.getvalue()
