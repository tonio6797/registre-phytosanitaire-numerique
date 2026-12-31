"""Accès à la base, session et rôles."""

import secrets
from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.config import Reglages
from app.db.models import Compte, SessionCompte
from app.domain.roles import Role
from app.erreurs import ErreurMetier
from app.services import comptes

COOKIE = "registre_session"
SANS_EFFET = {"GET", "HEAD", "OPTIONS"}


def reglages(request: Request) -> Reglages:
    return request.app.state.reglages


def base(request: Request) -> Iterator[Session]:
    """Une transaction par requête : validée si tout réussit, annulée sinon."""
    etat = request.app.state
    fabrique = etat.lecture if request.method in SANS_EFFET else etat.ecriture
    with fabrique.begin() as db:
        yield db


# « function » : la transaction est validée avant l'envoi de la réponse.
Base = Annotated[Session, Depends(base, scope="function")]
LesReglages = Annotated[Reglages, Depends(reglages)]


def session_courante(request: Request, db: Base) -> SessionCompte:
    jeton = request.cookies.get(COOKIE)
    if request.app.state.reglages.sans_authentification:
        session = comptes.session_libre(db)
    else:
        session = comptes.session_valide(db, jeton) if jeton else None
    if session is None:
        raise ErreurMetier("Votre session a expiré. Reconnectez-vous.", statut=401)
    if request.method not in SANS_EFFET:
        recu = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(recu.encode(), session.csrf.encode()):
            raise ErreurMetier("Requête refusée. Rechargez la page.", statut=403)
    return session


LaSession = Annotated[SessionCompte, Depends(session_courante, scope="function")]


def exiger(*roles: Role) -> Callable[[SessionCompte], Compte]:
    def controle(session: LaSession) -> Compte:
        if session.compte.role not in roles:
            raise ErreurMetier("Votre rôle ne permet pas cette action.", statut=403)
        return session.compte

    return controle


Exploitant = Depends(exiger(Role.EXPLOITANT), scope="function")
ToutCompte = Depends(exiger(*Role), scope="function")
