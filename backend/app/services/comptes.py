"""Comptes et sessions (ADM-1)."""

import hashlib
import re
import secrets
from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.db.models import Compte, SessionCompte, maintenant
from app.domain.roles import Role
from app.erreurs import ErreurMetier, Introuvable
from app.services.mots_de_passe import hacher, verifier

DUREE_SESSION = timedelta(days=30)


def empreinte(jeton: str) -> str:
    return hashlib.sha256(jeton.encode()).hexdigest()


def normaliser_identifiant(valeur: str) -> str:
    return valeur.strip().lower()


def _valider_identifiant(valeur: str) -> str:
    identifiant = normaliser_identifiant(valeur)
    if not re.fullmatch(r"[a-z0-9][a-z0-9._@-]{1,59}", identifiant):
        raise ErreurMetier(
            "L'identifiant compte 2 à 60 caractères : lettres sans accent, chiffres, point, tiret "
            "ou @.",
            "identifiant",
        )
    return identifiant


def _valider_nom(valeur: str) -> str:
    nom = " ".join(valeur.split())
    if not 1 <= len(nom) <= 120:
        raise ErreurMetier("Indiquez un nom de 120 caractères au plus.", "nom")
    return nom


def _valider_role(valeur: str) -> str:
    try:
        return Role(valeur).value
    except ValueError:
        raise ErreurMetier("Choisissez un rôle dans la liste.", "role") from None


def nombre(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(Compte)) or 0


def lister(db: Session) -> list[Compte]:
    return list(db.scalars(select(Compte).order_by(Compte.actif.desc(), Compte.nom)))


def obtenir(db: Session, compte_id: int) -> Compte:
    compte = db.get(Compte, compte_id)
    if compte is None:
        raise Introuvable("Ce compte n'existe pas.")
    return compte


def creer(db: Session, identifiant: str, nom: str, role: str, mot_de_passe: str) -> Compte:
    compte = Compte(
        identifiant=_valider_identifiant(identifiant),
        nom=_valider_nom(nom),
        role=_valider_role(role),
        actif=True,
    )
    if db.scalar(select(Compte.id).where(Compte.identifiant == compte.identifiant)):
        raise ErreurMetier("Cet identifiant est déjà pris.", "identifiant", 409)
    compte.mot_de_passe_hash = hacher(mot_de_passe)
    db.add(compte)
    db.flush()
    return compte


def modifier(db: Session, compte_id: int, nom: str, role: str, actif: bool) -> Compte:
    compte = obtenir(db, compte_id)
    role = _valider_role(role)
    perd_acces = (
        compte.role == Role.EXPLOITANT and compte.actif and not (role == Role.EXPLOITANT and actif)
    )
    if perd_acces:
        autres = db.scalar(
            select(func.count())
            .select_from(Compte)
            .where(Compte.role == Role.EXPLOITANT, Compte.actif, Compte.id != compte.id)
        )
        if not autres:
            raise ErreurMetier(
                "C'est le seul compte exploitant actif. Donnez d'abord ce rôle à un autre compte.",
                statut=409,
            )
    compte.nom, compte.role, compte.actif = _valider_nom(nom), role, actif
    if not actif:
        fermer_sessions(db, compte)
    return compte


def changer_son_nom(compte: Compte, nom: str) -> None:
    """Le registre garde le nom d'alors : il est copié dans chaque révision."""
    compte.nom = _valider_nom(nom)


def definir_mot_de_passe(
    db: Session, compte: Compte, mot_de_passe: str, session_gardee: str | None = None
) -> None:
    compte.mot_de_passe_hash = hacher(mot_de_passe)
    fermer_sessions(db, compte, session_gardee)


def changer_son_mot_de_passe(
    db: Session, session: SessionCompte, ancien: str, nouveau: str
) -> None:
    if not verifier(session.compte.mot_de_passe_hash, ancien):
        raise ErreurMetier("Le mot de passe actuel n'est pas le bon.", "ancien")
    definir_mot_de_passe(db, session.compte, nouveau, session.jeton_hash)


def fermer_sessions(db: Session, compte: Compte, sauf: str | None = None) -> None:
    requete = delete(SessionCompte).where(SessionCompte.compte_id == compte.id)
    if sauf:
        requete = requete.where(SessionCompte.jeton_hash != sauf)
    db.execute(requete)


def ouvrir_session(db: Session, compte: Compte) -> tuple[str, SessionCompte]:
    db.execute(delete(SessionCompte).where(SessionCompte.expire_le <= maintenant()))
    jeton = secrets.token_urlsafe(32)
    session = SessionCompte(
        jeton_hash=empreinte(jeton),
        compte=compte,
        csrf=secrets.token_urlsafe(32),
        expire_le=maintenant() + DUREE_SESSION,
    )
    db.add(session)
    db.flush()
    return jeton, session


def creer_compte_libre(db: Session) -> None:
    """Le registre a besoin d'un auteur, même sans authentification (ADM-12).

    Personne ne connaît ce mot de passe : il faut en choisir un pour remettre l'authentification.
    """
    creer(db, "exploitant", "Exploitant", Role.EXPLOITANT, secrets.token_urlsafe(32))


def session_libre(db: Session) -> SessionCompte | None:
    """Session de l'exploitant, sans mot de passe et jamais enregistrée (ADM-12).

    Remettre l'authentification suffit donc à la fermer partout.
    """
    compte = db.scalars(
        select(Compte)
        .where(Compte.role == Role.EXPLOITANT, Compte.actif)
        .order_by(Compte.id)
        .limit(1)
    ).first()
    if compte is None:
        return None
    return SessionCompte(
        jeton_hash="",
        compte_id=compte.id,
        compte=compte,
        # Un autre site ne peut pas envoyer cet en-tête, quelle que soit sa valeur.
        csrf="sans-authentification",
        expire_le=maintenant() + DUREE_SESSION,
    )


def session_valide(db: Session, jeton: str) -> SessionCompte | None:
    session = db.get(SessionCompte, empreinte(jeton))
    if session is None or session.expire_le <= maintenant() or not session.compte.actif:
        return None
    return session
