"""Saisie, correction et annulation des interventions (INT-1 à INT-10)."""

import hashlib
import json
import re
from collections import defaultdict
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.adapters.dgal_references import stades_vigne
from app.db.models import (
    Brouillon,
    Compte,
    Etablissement,
    FinVendange,
    Intervention,
    Parcelle,
    Produit,
    Revision,
    Traitement,
    Usage,
)
from app.domain.campagne import campagne_de
from app.domain.controles import (
    Application,
    applications_max,
    ecarts_usage,
    localisable,
    manques,
    manques_rentree,
    retrait_depasse,
    usages_vises,
)
from app.domain.doses import (
    UNITES_COURANTES,
    QuantiteInvalide,
    ecrire,
    lire_quantite,
    par_volume,
)
from app.domain.protection import RENTREE_LA_PLUS_LONGUE, fin_de_delai, heures_a_garder
from app.domain.roles import TypeEtablissement
from app.domain.saisie import ParcelleTraitee, ProduitApplique, RentreeAnticipee, Saisie
from app.domain.surfaces import SurfaceInvalide, ares, lire_surface
from app.erreurs import ErreurMetier, Introuvable
from app.services import etablissements, parcelles, produits

PARIS = ZoneInfo("Europe/Paris")
ENREGISTRE, ANNULE = "enregistre", "annule"
DERNIERS_PRODUITS = 8
PRODUITS_MAX = 20

# Copiés d'une version à l'autre tant que la parcelle et l'année ne changent pas.
CHAMPS_PARCELLE = (
    "parcelle_id",
    "parcelle",
    "ilot",
    "numero",
    "insee",
    "longitude",
    "latitude",
    "precision",
    "bio",
    "surface_parcelle_m2",
    "surface_traitee_m2",
)
LIEU = ("ilot", "numero", "insee", "longitude", "latitude")
CHAMPS_PRODUIT = ("ligne", "produit", "amm", "dose", "unite", "cible", "mode")
CHAMPS_INTERVENTION = (
    "exploitation_siret",
    "exploitation_nom",
    "pacage",
    "prestataire_id",
    "prestataire_siret",
    "prestataire_nom",
    "heure_debut",
    "heure_fin",
    "stade",
    "rentree",
    "commentaire",
)


@dataclass(frozen=True)
class Lue:
    """Une saisie contrôlée, prête à enregistrer."""

    entete: dict
    produits: list[dict]
    parcelles: list[dict]


def a_present() -> datetime:
    return datetime.now(PARIS)


def aujourd_hui() -> date:
    return a_present().date()


# --- Lecture de la saisie


def _texte(valeur: str | None, longueur: int, champ: str) -> str | None:
    propre = " ".join((valeur or "").split())
    if len(propre) > longueur:
        raise ErreurMetier(f"Ce texte dépasse {longueur} caractères.", champ)
    return propre or None


def _date(valeur: str) -> date:
    try:
        jour = date.fromisoformat(valeur)
    except ValueError:
        raise ErreurMetier("Indiquez la date du traitement.", "date") from None
    if jour > aujourd_hui():
        raise ErreurMetier("Cette date est à venir. Le registre note ce qui a été fait.", "date")
    if jour.year < 2015:
        raise ErreurMetier("Vérifiez l'année de cette date.", "date")
    return jour


def _heure(valeur: str | None, champ: str) -> str | None:
    if not valeur:
        return None
    if not re.fullmatch(r"([01][0-9]|2[0-3]):[0-5][0-9]", valeur):
        raise ErreurMetier("Indiquez une heure entre 00:00 et 23:59.", champ)
    return valeur


def _quantite(valeur: str, decimales: int, exemple: str, champ: str) -> Decimal:
    try:
        return lire_quantite(valeur, decimales, exemple)
    except QuantiteInvalide as erreur:
        raise ErreurMetier(str(erreur), champ) from None


def _rentree(saisie: RentreeAnticipee | None) -> dict | None:
    if saisie is None:
        return None
    delai = saisie.delai.strip()
    if delai and not re.fullmatch(r"[0-9]{1,2}:[0-5][0-9]", delai):
        raise ErreurMetier("Indiquez le délai en heures et minutes. Exemple : 04:30.", "delai")
    moment = saisie.moment.strip()
    if moment:
        try:
            datetime.strptime(moment, "%Y-%m-%dT%H:%M")
        except ValueError:
            raise ErreurMetier("Indiquez la date et l'heure de la rentrée.", "moment") from None
    return {
        "delai": delai.zfill(5) if delai else "",
        "moment": moment,
        "lieu": _texte(saisie.lieu, 300, "lieu") or "",
        "motif": _texte(saisie.motif, 500, "motif_rentree") or "",
        "mesures": _texte(saisie.mesures, 500, "mesures") or "",
    }


def _prestataire(db: Session, prestataire_id: int | None, avant: Intervention | None) -> dict:
    if avant is not None and prestataire_id == avant.prestataire_id:
        siret, nom = avant.prestataire_siret, avant.prestataire_nom
    elif prestataire_id is None:
        siret = nom = None
    else:
        try:
            trouve = etablissements.obtenir(db, prestataire_id)
        except Introuvable:
            # Saisie restée dans un navigateur, prestataire supprimé depuis (ADM-8).
            raise ErreurMetier(
                "Ce prestataire a été supprimé. Indiquez qui a traité.", "prestataire_id"
            ) from None
        if trouve.type != TypeEtablissement.PRESTATAIRE:
            raise ErreurMetier("Choisissez un prestataire de la liste.", "prestataire_id")
        siret, nom = trouve.siret, trouve.nom
    return {"prestataire_id": prestataire_id, "prestataire_siret": siret, "prestataire_nom": nom}


def _surface(saisie: ParcelleTraitee, totale: int | None) -> int:
    champ = f"surface.{saisie.id}"
    texte = saisie.surface.strip()
    if not texte:
        if totale is None:
            raise ErreurMetier("Indiquez la surface traitée : celle-ci est inconnue.", champ)
        return totale
    if saisie.unite == "%":
        part = _quantite(texte.removesuffix("%"), 2, "50", champ)
        if part > 100:
            raise ErreurMetier("Le pourcentage va de 0 à 100.", champ)
        if totale is None:
            raise ErreurMetier("Indiquez des ares : la surface totale est inconnue.", champ)
        return max(1, int((totale * part / 100).quantize(Decimal(1), ROUND_HALF_UP)))
    try:
        return lire_surface(texte, saisie.unite)
    except SurfaceInvalide as erreur:
        raise ErreurMetier(str(erreur), champ) from None


def _parcelles(
    db: Session, exploitation: Etablissement, saisie: Saisie, campagne: int, figees: dict[int, dict]
) -> list[dict]:
    if not saisie.parcelles:
        raise ErreurMetier("Choisissez au moins une parcelle.", "parcelles")
    voulues = {p.id: p for p in saisie.parcelles}
    if len(voulues) != len(saisie.parcelles):
        raise ErreurMetier("Une parcelle est choisie deux fois.", "parcelles")
    connues: dict[int, Parcelle] = {p.id: p for p in parcelles.toutes(db, exploitation.id)}
    lues = []
    for id, voulue in voulues.items():
        if id not in connues:
            raise ErreurMetier("Une des parcelles choisies n'existe pas.", "parcelles")
        parcelle = connues[id]
        # Avant la première description connue, c'est elle qui sert.
        v = parcelles.version_en_vigueur(parcelle, str(campagne)) or parcelle.versions[0]
        if id in figees:
            copie = figees[id] | {}
            # Une localisation enregistrée reste figée. Absente, une correction la complète.
            actuelle = {c: getattr(v, c) for c in LIEU}
            if localisable(**actuelle) and not localisable(**{c: copie[c] for c in LIEU}):
                copie |= actuelle
        else:
            copie = {
                "parcelle_id": id,
                "parcelle": parcelles.libelle(parcelle, v),
                "ilot": v.ilot,
                "numero": v.numero,
                "insee": v.insee,
                "longitude": v.longitude,
                "latitude": v.latitude,
                "precision": v.precision_retenue,
                "bio": v.bio_retenu,
                "surface_parcelle_m2": v.surface_m2,
            }
        copie["surface_traitee_m2"] = _surface(voulue, copie["surface_parcelle_m2"])
        lues.append(copie)
    return lues


def _unites(db: Session) -> set[str]:
    return {*UNITES_COURANTES, *db.scalars(select(Usage.unite).distinct()).all()} - {None}


def _produits(db: Session, saisie: Saisie, avant: list[Traitement]) -> list[dict]:
    if not saisie.produits:
        raise ErreurMetier("Choisissez au moins un produit.", "produits")
    if len(saisie.produits) > PRODUITS_MAX:
        raise ErreurMetier(f"Une cuve ne peut pas contenir plus de {PRODUITS_MAX} produits.")
    connues = {t.ligne: t for t in avant}
    suivante = max(connues, default=0) + 1
    unites = _unites(db) | {t.unite for t in avant}
    lus, vues = [], set()
    for rang, p in enumerate(saisie.produits):
        champ = f"produit.{rang}"
        amm, nom = _texte(p.amm, 20, champ), _texte(p.nom, 200, champ)
        if amm is not None and not re.fullmatch(r"[0-9]{7}", amm):
            raise ErreurMetier("Un numéro d'AMM compte 7 chiffres.", f"{champ}.amm")
        ligne = p.ligne if p.ligne in connues and p.ligne not in vues else None
        ancienne = connues.get(ligne) if ligne is not None else None
        # Un nom déjà enregistré ne suit pas les changements du catalogue.
        if ancienne is None or (ancienne.amm, ancienne.produit) != (amm, nom):
            produit = db.get(Produit, amm) if amm else None
            if produit is not None:
                noms = [produit.nom, *(produit.autres_noms or "").split(" | ")]
                nom = nom if nom in noms else produit.nom
        if nom is None:
            raise ErreurMetier("Indiquez le nom du produit.", f"{champ}.nom")
        if not p.unite:
            raise ErreurMetier("Choisissez l'unité de la dose.", f"{champ}.unite")
        if p.unite not in unites:
            raise ErreurMetier("Choisissez une unité de la liste.", f"{champ}.unite")
        if ligne is None:
            ligne, suivante = suivante, suivante + 1
        vues.add(ligne)
        lus.append(
            {
                "ligne": ligne,
                "produit": nom,
                "amm": amm,
                "dose": _quantite(p.dose, 4, "2,5", f"{champ}.dose"),
                "unite": p.unite,
                "cible": _texte(p.cible, 100, f"{champ}.cible"),
                "mode": _texte(p.mode, 100, f"{champ}.mode"),
            }
        )
    return lus


def lire(
    db: Session, etablissement_id: int, saisie: Saisie, avant: Intervention | None = None
) -> Lue:
    exploitation = parcelles.exploitation(db, etablissement_id)
    jour = _date(saisie.date)
    actifs = [t for t in avant.traitements if t.statut == ENREGISTRE] if avant else []
    # La description des parcelles suit la campagne, comme au bilan IFT (PAR-7).
    vendanges = fins_de_vendange(db, etablissement_id)
    campagne = campagne_de(jour, vendanges)
    meme_campagne = avant is not None and campagne_de(avant.jour, vendanges) == campagne
    figees = (
        {t.parcelle_id: {c: getattr(t, c) for c in CHAMPS_PARCELLE} for t in actifs}
        if meme_campagne
        else {}
    )
    if saisie.stade is not None and saisie.stade not in {s.code for s in stades_vigne()}:
        raise ErreurMetier("Choisissez un stade de la liste.", "stade")
    choisies = _parcelles(db, exploitation, saisie, campagne, figees)
    appliques = _produits(db, saisie, actifs)
    volume = _quantite(saisie.volume, 2, "150", "volume") if saisie.volume.strip() else None
    if volume is None and (dose := next((p for p in appliques if par_volume(p["unite"])), None)):
        raise ErreurMetier(
            f"Une dose en {dose['unite']} demande le volume de bouillie par hectare.", "volume"
        )
    commentaire = saisie.commentaire.strip()
    if len(commentaire) > 2000:
        raise ErreurMetier("Ce texte dépasse 2000 caractères.", "commentaire")
    source = avant or exploitation
    entete = {
        "jour": jour,
        "heure_debut": _heure(saisie.heure_debut, "heure_debut"),
        "heure_fin": _heure(saisie.heure_fin, "heure_fin"),
        "exploitation_siret": avant.exploitation_siret if avant else exploitation.siret,
        "exploitation_nom": avant.exploitation_nom if avant else exploitation.nom,
        "pacage": source.pacage,
        "stade": saisie.stade,
        "volume": volume,
        "rentree": _rentree(saisie.rentree),
        "commentaire": commentaire or None,
    } | _prestataire(db, saisie.prestataire_id, avant)
    return Lue(entete, appliques, choisies)


# --- Contrôles qui n'empêchent rien (PRO-6)


def _enumerer(noms: list[str]) -> str:
    uniques = list(dict.fromkeys(noms))
    if len(uniques) > 3:
        return f"{', '.join(uniques[:3])} et {len(uniques) - 3} autres"
    return " et ".join([", ".join(uniques[:-1]), uniques[-1]]) if len(uniques) > 1 else uniques[0]


def _ecarts_repetition(
    db: Session, p: dict, vises: list[Usage], lue: Lue, intervention_id: str | None
) -> list[str]:
    """Nombre d'applications et délai entre deux, parcelle par parcelle.

    Les deux limites viennent de l'usage : seules comptent les applications de même cible et mode.
    """
    jour: date = lue.entete["jour"]
    maximum = applications_max(vises)
    intervalle = min((u.intervalle_jours or 0 for u in vises), default=0)
    marge = timedelta(days=max(intervalle, 1))
    choix = (
        select(
            Traitement.parcelle_id,
            Intervention.id,
            Intervention.jour,
            Traitement.cible,
            Traitement.mode,
        )
        .join(Intervention)
        .where(
            Traitement.statut == ENREGISTRE,
            Traitement.amm == p["amm"],
            Traitement.parcelle_id.in_([x["parcelle_id"] for x in lue.parcelles]),
            Intervention.jour >= min(date(jour.year, 1, 1), jour - marge),
            Intervention.jour <= max(date(jour.year, 12, 31), jour + marge),
        )
    )
    par_parcelle = defaultdict(set)
    for parcelle_id, autre_id, autre_jour, cible, mode in db.execute(choix):
        if autre_id != intervention_id:
            par_parcelle[parcelle_id].add((autre_id, autre_jour, (cible, mode)))
    trop, proches, memes = [], [], []
    for x in lue.parcelles:
        autres = par_parcelle[x["parcelle_id"]]
        meme_usage = {(i, j) for i, j, usage in autres if usage == (p["cible"], p["mode"])}
        dans_l_annee = {i for i, j in meme_usage if j.year == jour.year}
        if maximum and len(dans_l_annee) + 1 > maximum:
            trop.append(x["parcelle"])
        if any(j == jour for _, j, _ in autres):
            memes.append(x["parcelle"])
        elif any(abs((j - jour).days) < intervalle for _, j in meme_usage):
            proches.append(x["parcelle"])
    messages = []
    if memes:
        messages.append(
            f"{p['produit']} est déjà enregistré à cette date sur {_enumerer(memes)}. "
            "Vérifiez que ce n'est pas un doublon."
        )
    if trop:
        messages.append(
            f"{p['produit']} : plus de {maximum} application{'s' if maximum > 1 else ''} "
            f"en {jour.year} contre « {p['cible']} » sur {_enumerer(trop)}."
        )
    if proches:
        messages.append(
            f"{p['produit']} : moins de {intervalle} jours entre deux applications "
            f"contre « {p['cible']} » sur {_enumerer(proches)}."
        )
    return messages


def avertissements(db: Session, lue: Lue, intervention_id: str | None = None) -> list[str]:
    jour, messages = lue.entete["jour"], []
    for p in lue.produits:
        if p["amm"] is None:
            continue
        produit = db.get(Produit, p["amm"])
        if produit is None:
            messages.append(
                f"{p['produit']} : l'AMM {p['amm']} n'est pas au catalogue. "
                "Rien n'a été comparé. Vérifiez le numéro sur l'étiquette."
            )
            continue
        retrait = retrait_depasse(
            p["produit"], produit.autorise, produit.retire_le, produit.fin_utilisation, jour
        )
        usages = produits.usages(db, produit)
        application = Application(p["produit"], p["cible"], p["mode"], p["dose"], p["unite"])
        ecarts = ecarts_usage(application, usages, jour, lue.entete["stade"], lue.entete["volume"])
        if retrait:
            messages.append(retrait)
            # L'usage est retiré avec le produit : une fois suffit.
            ecarts = [e for e in ecarts if "est retiré" not in e]
        elif not usages:
            messages.append(f"{p['produit']} n'a pas d'usage sur la vigne au catalogue.")
        messages += ecarts
        vises = usages_vises(application, usages, jour)
        messages += _ecarts_repetition(db, p, vises, lue, intervention_id)
    grandes = [
        x["parcelle"]
        for x in lue.parcelles
        if x["surface_parcelle_m2"] and x["surface_traitee_m2"] > x["surface_parcelle_m2"]
    ]
    if grandes:
        messages.append(f"La surface traitée dépasse celle de la parcelle : {_enumerer(grandes)}.")
    return messages


# Bien au-delà des délais de rentrée connus : évite seulement de relire tout le registre.
RENTREES_RELUES = timedelta(days=60)


@dataclass(frozen=True)
class DelaiCuve:
    message: str
    # Faux si le délai d'un des produits n'est pas connu : `heures` est alors une durée prudente.
    calculable: bool
    heures: int
    # Vide si l'heure de fin n'est pas notée.
    termine: datetime | None


def rentree(db: Session, lue: Lue) -> DelaiCuve | None:
    """Le plus long délai de la cuve (PRO-7). Affiché, jamais enregistré."""
    delais: dict[int, list[str]] = defaultdict(list)
    phrases = []
    a_garder = []
    for p in lue.produits:
        produit = db.get(Produit, p["amm"]) if p["amm"] else None
        delai = produits.rentree(produit, produits.conditions(db, produit)) if produit else None
        if delai is None:
            phrases.append(f"{p['produit']} : délai inconnu, lisez l'étiquette.")
            a_garder.append(RENTREE_LA_PLUS_LONGUE)
        elif delai.heures is None:
            phrases.append(f"{p['produit']} : « {delai.texte} » {delai.explication}")
            a_garder.append(heures_a_garder(delai.texte or ""))
        else:
            delais[delai.heures].append(p["produit"])
    termine = None
    if fin := lue.entete["heure_fin"]:
        jour = lue.entete["jour"]
        # Une fin avant le début : le traitement a passé minuit.
        if (debut := lue.entete["heure_debut"]) and fin < debut:
            jour += timedelta(days=1)
        termine = datetime.combine(jour, time.fromisoformat(fin), PARIS)
    if not delais:
        if not phrases:
            return None
        message = f"Délai de rentrée. {' '.join(phrases)}"
        return DelaiCuve(message, False, max(a_garder), termine)
    heures = max(delais)
    if heures == 0:
        message = f"Délai de rentrée : l'autorisation n'en fixe pas ({_enumerer(delais[0])})."
    else:
        minimum = "au moins " if phrases else ""
        message = f"Délai de rentrée : {minimum}{heures} heures ({_enumerer(delais[heures])})."
    if phrases:
        # Une heure donnée malgré un délai inconnu passerait pour sûre.
        message += " L'heure de rentrée de la cuve n'est pas calculée."
    elif heures and termine:
        limite = fin_de_delai(termine, heures)
        message += f" Pas de rentrée avant le {limite:%d/%m/%Y à %H:%M}."
    message = " ".join([message, *phrases])
    return DelaiCuve(message, not phrases, max([heures, *a_garder]), termine)


def rentrees_en_cours(db: Session, etablissement_id: int) -> list[tuple[Intervention, Lue, str]]:
    """Traitements dont le délai de rentrée court encore, ou peut encore courir (ADM-11).

    Sans heure de fin, le traitement est supposé finir à minuit. Si le délai d'un produit n'est pas
    connu, on retient la plus longue durée citée, 48 heures au moins. Mieux vaut une ligne de trop
    qu'une vigne ouverte trop tôt.
    """
    maintenant = a_present()
    recentes = db.scalars(
        select(Intervention)
        .where(
            Intervention.etablissement_id == etablissement_id,
            Intervention.statut == ENREGISTRE,
            Intervention.jour >= maintenant.date() - RENTREES_RELUES,
        )
        .options(selectinload(Intervention.traitements))
        .order_by(Intervention.jour.desc(), Intervention.cree_le.desc())
    )
    trouvees = []
    for i in recentes:
        lue = relire(i)
        delai = rentree(db, lue)
        if delai is None or delai.heures == 0:
            continue
        minuit = datetime.combine(i.jour + timedelta(days=1), time(), PARIS)
        # En UTC : deux heures du même fuseau se comparent sans voir le changement d'heure.
        if fin_de_delai(delai.termine or minuit, delai.heures).astimezone(UTC) <= maintenant:
            continue
        message = delai.message
        if delai.calculable and not delai.termine:
            message += " L'heure de fin n'est pas notée : comptez depuis la fin du traitement."
        trouvees.append((i, lue, message))
    return trouvees


def incomplets(lue: Lue) -> int:
    """Nombre de traitements auxquels il manque quelque chose."""
    if lue.entete["rentree"] is not None and manques_rentree(lue.entete["rentree"]):
        return len(lue.produits) * len(lue.parcelles)
    return sum(
        bool(manques(amm=p["amm"], cible=p["cible"], **{c: x[c] for c in LIEU}))
        for p in lue.produits
        for x in lue.parcelles
    )


def a_completer(lue: Lue) -> list[str]:
    """Par produit et par parcelle, ce qui manque encore pour l'export."""
    trouves: dict[str, None] = {}
    for p in lue.produits:
        for x in lue.parcelles:
            absents = manques(amm=p["amm"], cible=p["cible"], **{c: x[c] for c in LIEU})
            for absent in absents:
                sujet = x["parcelle"] if "localisation" in absent else p["produit"]
                trouves[f"{sujet} : {absent}"] = None
    if lue.entete["rentree"] is not None:
        trouves |= dict.fromkeys(manques_rentree(lue.entete["rentree"]))
    return list(trouves)


# --- Enregistrement


def _cle(valeur: str) -> str:
    try:
        return str(UUID(valeur))
    except ValueError:
        raise ErreurMetier("Requête illisible. Rechargez la page.") from None


def _empreinte(*contenu: object) -> str:
    return hashlib.sha256(json.dumps(contenu, sort_keys=True).encode()).hexdigest()


def _deja_recue(db: Session, cle: str, empreinte: str) -> Intervention | None:
    """Le même envoi, refait après une coupure, rend ce qu'il avait enregistré."""
    revision = db.scalar(select(Revision).where(Revision.cle == cle))
    if revision is None:
        return None
    if revision.empreinte != empreinte:
        raise ErreurMetier(
            "Un premier envoi est bien arrivé, avant votre dernière modification. "
            "Rouvrez ce traitement depuis la liste pour voir ce qui est enregistré.",
            statut=409,
        )
    return obtenir(db, revision.intervention_id)


def etat(i: Intervention) -> dict:
    """Photographie complète, gardée dans chaque révision et affichée telle quelle."""
    return {
        "statut": i.statut,
        "date": i.jour.isoformat(),
        "volume": None if i.volume is None else ecrire(i.volume).replace(",", "."),
        **{c: getattr(i, c) for c in CHAMPS_INTERVENTION},
        "traitements": [
            {
                "id": t.id,
                "statut": t.statut,
                **{c: getattr(t, c) for c in (*CHAMPS_PRODUIT, *CHAMPS_PARCELLE)},
                "dose": ecrire(t.dose).replace(",", "."),
            }
            # Ordre fixe : les traitements en vigueur, puis ceux qu'une correction a retirés.
            for t in sorted(i.traitements, key=lambda t: (t.statut == ANNULE, t.ordre, t.id))
        ],
    }


def _reviser(
    db: Session,
    i: Intervention,
    *,
    action: str,
    compte: Compte,
    motif: str | None,
    cle: str,
    empreinte: str,
) -> None:
    i.version = (i.version or 0) + 1
    db.add(i)
    db.flush()
    i.revisions.append(
        Revision(
            numero=i.version,
            action=action,
            etat=etat(i),
            compte_id=compte.id,
            auteur=compte.nom,
            motif=motif,
            cle=cle,
            empreinte=empreinte,
        )
    )
    db.flush()


def _appliquer(i: Intervention, lue: Lue) -> None:
    """Garde l'identifiant des traitements connus, annule ceux qui ne sont plus là (INT-8)."""
    for champ, valeur in lue.entete.items():
        setattr(i, champ, valeur)
    anciens = {(t.ligne, t.parcelle_id): t for t in i.traitements if t.statut == ENREGISTRE}
    ordre = 0
    for p in lue.produits:
        for x in lue.parcelles:
            t = anciens.pop((p["ligne"], x["parcelle_id"]), None)
            if t is None:
                t = Traitement(id=str(uuid4()), statut=ENREGISTRE)
                i.traitements.append(t)
            for champ, valeur in (p | x | {"ordre": ordre}).items():
                setattr(t, champ, valeur)
            ordre += 1
    for t in anciens.values():
        t.statut = ANNULE


def fins_de_vendange(db: Session, etablissement_id: int) -> dict[int, date]:
    lignes = db.execute(
        select(FinVendange.annee, FinVendange.jour).where(
            FinVendange.etablissement_id == etablissement_id
        )
    )
    return {annee: jour for annee, jour in lignes}


def prochain_numero(db: Session, etablissement_id: int, jour: date) -> tuple[int, int]:
    """Campagne d'un traitement fait ce jour-là, et le numéro qu'il y recevrait (INT-13).

    Un passage couvre plusieurs parcelles : la vendange de l'exploitation décide, pas les dates
    propres à certaines. Un traitement annulé garde son numéro.
    """
    campagne = campagne_de(jour, fins_de_vendange(db, etablissement_id))
    dernier = db.scalar(
        select(func.max(Intervention.numero)).where(
            Intervention.etablissement_id == etablissement_id, Intervention.campagne == campagne
        )
    )
    return campagne, (dernier or 0) + 1


def creer(
    db: Session,
    compte: Compte,
    *,
    etablissement_id: int,
    cle: str,
    saisie: Saisie,
    brouillon: str | None = None,
) -> Intervention:
    cle = _cle(cle)
    empreinte = _empreinte("creation", etablissement_id, asdict(saisie))
    if connue := _deja_recue(db, cle, empreinte):
        return connue
    lue = lire(db, etablissement_id, saisie)
    i = Intervention(id=str(uuid4()), etablissement_id=etablissement_id, statut=ENREGISTRE)
    i.campagne, i.numero = prochain_numero(db, etablissement_id, lue.entete["jour"])
    _appliquer(i, lue)
    _reviser(db, i, action="creation", compte=compte, motif=None, cle=cle, empreinte=empreinte)
    if brouillon and (trouve := db.get(Brouillon, brouillon)) is not None:
        if trouve.etablissement_id == etablissement_id:
            db.delete(trouve)
    return i


def _a_jour(db: Session, intervention_id: str, version: int) -> Intervention:
    i = obtenir(db, intervention_id)
    if i.statut == ANNULE:
        raise ErreurMetier("Ce traitement est annulé : il ne change plus.", statut=409)
    if i.version != version:
        raise ErreurMetier(
            "Ce traitement a été modifié depuis. Rouvrez-le pour voir la dernière version.",
            statut=409,
        )
    return i


def corriger(
    db: Session,
    compte: Compte,
    intervention_id: str,
    *,
    version: int,
    cle: str,
    motif: str | None,
    saisie: Saisie,
) -> Intervention:
    cle = _cle(cle)
    motif = _texte(motif, 500, "motif")
    empreinte = _empreinte("correction", intervention_id, asdict(saisie), motif)
    if connue := _deja_recue(db, cle, empreinte):
        return connue
    i = _a_jour(db, intervention_id, version)
    avant = etat(i)
    lue = lire(db, i.etablissement_id, saisie, i)
    if lue.entete["jour"] != i.jour:
        campagne, numero = prochain_numero(db, i.etablissement_id, lue.entete["jour"])
        if campagne != i.campagne:
            i.campagne, i.numero = campagne, numero
    _appliquer(i, lue)
    if etat(i) == avant:
        raise ErreurMetier("Rien n'a changé : il n'y a rien à enregistrer.")
    _reviser(db, i, action="correction", compte=compte, motif=motif, cle=cle, empreinte=empreinte)
    return i


def annuler(
    db: Session, compte: Compte, intervention_id: str, *, version: int, cle: str, motif: str
) -> Intervention:
    cle = _cle(cle)
    raison = _texte(motif, 500, "motif")
    if raison is None:
        raise ErreurMetier("Dites pourquoi. Exemple : saisi deux fois.", "motif")
    empreinte = _empreinte("annulation", intervention_id, raison)
    if connue := _deja_recue(db, cle, empreinte):
        return connue
    i = _a_jour(db, intervention_id, version)
    for t in i.traitements:
        # Un traitement retiré par une correction est déjà annulé, donc figé.
        if t.statut == ENREGISTRE:
            t.statut = ANNULE
    i.statut = ANNULE
    _reviser(db, i, action="annulation", compte=compte, motif=raison, cle=cle, empreinte=empreinte)
    return i


# --- Consultation


def obtenir(db: Session, intervention_id: str) -> Intervention:
    i = db.get(Intervention, intervention_id)
    if i is None:
        raise Introuvable("Ce traitement n'existe pas.")
    return i


def campagnes(db: Session, etablissement_id: int) -> list[int]:
    """Celles de la numérotation, la plus récente d'abord (INT-13)."""
    choix = (
        select(Intervention.campagne)
        .where(Intervention.etablissement_id == etablissement_id)
        .distinct()
    )
    return sorted(db.scalars(choix), reverse=True)


def lister(db: Session, etablissement_id: int, campagne: int) -> list[Intervention]:
    return list(
        db.scalars(
            select(Intervention)
            .where(
                Intervention.etablissement_id == etablissement_id,
                Intervention.campagne == campagne,
            )
            .options(selectinload(Intervention.traitements))
            .order_by(Intervention.jour.desc(), Intervention.cree_le.desc())
        )
    )


def _parts(i: Intervention) -> tuple[list[Traitement], list[dict], list[dict]]:
    """Traitements en vigueur, puis produits et parcelles sans répétition."""
    actifs = [t for t in i.traitements if t.statut == ENREGISTRE]
    # Tout annulé : on montre ce que c'était au moment de l'annulation.
    if not actifs and i.revisions and i.statut == ANNULE and len(i.revisions) > 1:
        derniers = {
            t["id"] for t in i.revisions[-2].etat["traitements"] if t["statut"] == ENREGISTRE
        }
        actifs = [t for t in i.traitements if t.id in derniers]
    lignes = {t.ligne: {c: getattr(t, c) for c in CHAMPS_PRODUIT} for t in actifs}
    lieux = {t.parcelle_id: {c: getattr(t, c) for c in CHAMPS_PARCELLE} for t in actifs}
    return actifs, list(lignes.values()), list(lieux.values())


def relire(i: Intervention) -> Lue:
    _, appliques, lieux = _parts(i)
    entete = {c: getattr(i, c) for c in CHAMPS_INTERVENTION} | {
        "jour": i.jour,
        "volume": i.volume,
    }
    return Lue(entete, appliques, lieux)


def saisie_de(i: Intervention) -> Saisie:
    """De quoi rouvrir le formulaire, pour corriger ou dupliquer (INT-8, INT-9)."""
    _, appliques, lieux = _parts(i)
    return Saisie(
        date=i.jour.isoformat(),
        heure_debut=i.heure_debut,
        heure_fin=i.heure_fin,
        prestataire_id=i.prestataire_id,
        stade=i.stade,
        volume="" if i.volume is None else ecrire(i.volume),
        rentree=RentreeAnticipee(**i.rentree) if i.rentree is not None else None,
        commentaire=i.commentaire or "",
        parcelles=[
            ParcelleTraitee(
                id=x["parcelle_id"],
                surface=""
                if x["surface_traitee_m2"] == x["surface_parcelle_m2"]
                else ares(x["surface_traitee_m2"], ""),
                unite="a",
            )
            for x in lieux
        ],
        produits=[
            ProduitApplique(
                nom=p["produit"],
                amm=p["amm"],
                dose=ecrire(p["dose"]),
                unite=p["unite"],
                cible=p["cible"],
                mode=p["mode"],
                ligne=p["ligne"],
            )
            for p in appliques
        ],
    )


def reprises(db: Session, etablissement_id: int) -> tuple[Intervention | None, list[dict]]:
    """Dernière intervention, et derniers produits utilisés sans répétition (PRO-8)."""
    recentes = list(
        db.scalars(
            select(Intervention)
            .where(
                Intervention.etablissement_id == etablissement_id,
                Intervention.statut == ENREGISTRE,
            )
            .options(selectinload(Intervention.traitements))
            .order_by(Intervention.jour.desc(), Intervention.cree_le.desc())
            .limit(60)
        )
    )
    derniers: dict[tuple, dict] = {}
    for i in recentes:
        for p in _parts(i)[1]:
            derniers.setdefault((p["amm"], p["produit"]), p)
    return next(iter(recentes), None), list(derniers.values())[:DERNIERS_PRODUITS]


# --- Brouillons


def brouillons(db: Session, etablissement_id: int) -> list[Brouillon]:
    return list(
        db.scalars(
            select(Brouillon)
            .where(Brouillon.etablissement_id == etablissement_id)
            .order_by(Brouillon.modifie_le.desc())
        )
    )


def garder_brouillon(
    db: Session, compte: Compte, *, id: str, etablissement_id: int, saisie: Saisie
) -> Brouillon:
    """Crée ou remplace. Aucun contrôle : c'est une saisie inachevée."""
    parcelles.exploitation(db, etablissement_id)
    contenu = asdict(saisie)
    if len(json.dumps(contenu)) > 200_000:
        raise ErreurMetier("Ce brouillon est trop volumineux.")
    brouillon = db.get(Brouillon, _cle(id))
    if brouillon is None:
        brouillon = Brouillon(id=_cle(id), etablissement_id=etablissement_id)
    elif brouillon.etablissement_id != etablissement_id:
        raise ErreurMetier("Ce brouillon est celui d'une autre exploitation.", statut=409)
    brouillon.compte_id, brouillon.saisie = compte.id, contenu
    brouillon.modifie_le = datetime.now(UTC)
    db.add(brouillon)
    db.flush()
    return brouillon


def supprimer_brouillon(db: Session, id: str) -> None:
    brouillon = db.get(Brouillon, id)
    if brouillon is not None:
        db.delete(brouillon)
