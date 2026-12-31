"""Connexion, première installation et compte personnel."""

import time
from datetime import datetime

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependances import COOKIE, Base, LaSession
from app.api.schemas import CompteLu
from app.db.models import Compte, SessionCompte
from app.domain.roles import Role
from app.erreurs import ErreurMetier
from app.services import comptes
from app.services.mots_de_passe import verifier

routeur = APIRouter(prefix="/api", tags=["session"])


class Identifiants(BaseModel):
    identifiant: str
    mot_de_passe: str


class Initialisation(Identifiants):
    nom: str


class ChangementMotDePasse(BaseModel):
    ancien: str
    nouveau: str


class ChangementNom(BaseModel):
    nom: str


class SessionLue(BaseModel):
    compte: CompteLu
    csrf: str
    expire_le: datetime
    # Vrai si l'on est entré sans mot de passe (ADM-12).
    libre: bool


def _en_https(request: Request) -> bool:
    """Le navigateur dit lui-même s'il est en HTTPS : aucun réglage de proxy n'est nécessaire."""
    origine = request.headers.get("Origin", "")
    return request.url.scheme == "https" or origine.startswith("https://")


def _repondre(request: Request, response: Response, jeton: str, session: SessionCompte):
    response.set_cookie(
        COOKIE,
        jeton,
        max_age=int(comptes.DUREE_SESSION.total_seconds()),
        httponly=True,
        secure=request.app.state.reglages.https_obligatoire or _en_https(request),
        samesite="lax",
        path="/api",
    )
    return _lire(session)


def _lire(session: SessionCompte) -> SessionLue:
    return SessionLue(
        compte=CompteLu.model_validate(session.compte),
        csrf=session.csrf,
        expire_le=session.expire_le,
        libre=not session.jeton_hash,
    )


@routeur.get("/demarrage")
def demarrage(request: Request, db: Base) -> dict[str, bool]:
    """Dit au navigateur quel écran afficher avant toute connexion."""
    return {
        "a_initialiser": comptes.nombre(db) == 0,
        "delai_depasse": time.monotonic() > request.app.state.fin_initialisation,
    }


@routeur.post("/initialisation", status_code=201)
def initialiser(
    corps: Initialisation, request: Request, response: Response, db: Base
) -> SessionLue:
    if comptes.nombre(db):
        raise ErreurMetier("L'application est déjà installée. Connectez-vous.", statut=409)
    if time.monotonic() > request.app.state.fin_initialisation:
        raise ErreurMetier(
            "Le délai de 15 minutes est dépassé. Redémarrez l'application, puis recommencez.",
            statut=403,
        )
    compte = comptes.creer(db, corps.identifiant, corps.nom, Role.EXPLOITANT, corps.mot_de_passe)
    return _repondre(request, response, *comptes.ouvrir_session(db, compte))


@routeur.post("/session", status_code=201)
def connecter(corps: Identifiants, request: Request, response: Response) -> SessionLue:
    etat = request.app.state
    identifiant = comptes.normaliser_identifiant(corps.identifiant)[:60]
    adresse = request.client.host if request.client else ""
    if etat.tentatives.bloque(adresse, identifiant):
        raise ErreurMetier("Trop d'essais. Attendez 15 minutes avant de recommencer.", statut=429)
    # Vérification hors transaction d'écriture : un calcul lent ne bloque pas les saisies.
    with etat.lecture.begin() as db:
        trouve = db.execute(
            select(Compte.id, Compte.mot_de_passe_hash).where(
                Compte.identifiant == identifiant, Compte.actif
            )
        ).first()
    if not verifier(trouve.mot_de_passe_hash if trouve else None, corps.mot_de_passe):
        etat.tentatives.echec(adresse, identifiant)
        raise ErreurMetier("Identifiant ou mot de passe incorrect.", statut=401)
    etat.tentatives.succes(adresse, identifiant)
    with etat.ecriture.begin() as db:
        compte = comptes.obtenir(db, trouve.id)
        if not compte.actif or compte.mot_de_passe_hash != trouve.mot_de_passe_hash:
            raise ErreurMetier("Identifiant ou mot de passe incorrect.", statut=401)
        return _repondre(request, response, *comptes.ouvrir_session(db, compte))


@routeur.get("/session")
def lire_session(session: LaSession) -> SessionLue:
    return _lire(session)


@routeur.delete("/session", status_code=204)
def deconnecter(session: LaSession, response: Response, db: Base) -> None:
    if session.jeton_hash:
        db.delete(session)
    response.delete_cookie(COOKIE, path="/api")


@routeur.put("/session/nom")
def changer_nom(corps: ChangementNom, session: LaSession, db: Base) -> CompteLu:
    """Son propre nom, quel que soit le rôle (ADM-10). Le rôle reste à l'exploitant."""
    comptes.changer_son_nom(session.compte, corps.nom)
    return CompteLu.model_validate(session.compte)


@routeur.put("/session/mot-de-passe", status_code=204)
def changer_mot_de_passe(corps: ChangementMotDePasse, session: LaSession, db: Base) -> None:
    comptes.changer_son_mot_de_passe(db, session, corps.ancien, corps.nouveau)
