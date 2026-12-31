"""Assemblage de l'application."""

import asyncio
import contextlib
import logging
import mimetypes
import time
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import Engine, text
from sqlalchemy.orm import sessionmaker

from app.api import (
    administration,
    campagnes,
    cepages,
    comptes,
    entreprises,
    etablissements,
    exports,
    ift,
    interventions,
    parcelles,
    produits,
    session,
    version,
)
from app.api.dependances import SANS_EFFET
from app.config import VERSION, Reglages, lire_reglages
from app.db.base import (
    creer_moteur,
    migrer,
    revision_actuelle,
    revision_attendue,
    revisions_connues,
)
from app.erreurs import ErreurMetier
from app.jobs import planificateur
from app.services import comptes as service_comptes
from app.services import referentiels, sauvegardes
from app.services.referentiels import Synchroniseur
from app.services.tentatives import LimiteTentatives

journal = logging.getLogger("registre")

# Sans compte, le premier venu peut devenir exploitant : on limite cette période.
DELAI_INITIALISATION = 15 * 60

ENTETES = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; "
        # Seule adresse extérieure : le fond de carte de l'IGN (PAR-4).
        "connect-src 'self' https://data.geopf.fr; object-src 'none'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(self)",
}


def preparer_base(reglages: Reglages) -> Engine:
    """Met la base à jour, après l'avoir sauvegardée si elle contient déjà des données."""
    moteur = creer_moteur(reglages.base)
    actuelle = revision_actuelle(moteur)
    if actuelle is not None and actuelle not in revisions_connues():
        raise RuntimeError(
            "La base vient d'une version plus récente de l'application. Réinstallez cette version, "
            "ou restaurez une sauvegarde plus ancienne."
        )
    if actuelle != revision_attendue():
        if actuelle is not None:
            sauvegardes.sauvegarder(reglages, sauvegardes.AVANT_MIGRATION)
        migrer(moteur)
    return moteur


def _servir_front(app: FastAPI, dossier: Path) -> None:
    racine = dossier.resolve()

    @app.get("/{chemin:path}", include_in_schema=False)
    def front(chemin: str, request: Request) -> FileResponse:
        fichier = (racine / chemin).resolve()
        if fichier.is_file() and fichier.is_relative_to(racine):
            fige = chemin.startswith("assets/")
        elif chemin.startswith("assets/"):
            raise ErreurMetier("Fichier introuvable.", statut=404)
        else:
            # Toute autre adresse est une page de l'application.
            fichier, fige = racine / "index.html", False
        cache = "public, max-age=31536000, immutable" if fige else "no-cache"
        entetes = {"Cache-Control": cache}
        nature = mimetypes.guess_type(fichier.name)[0]
        # Compressé une fois pour toutes à la construction : un petit processeur n'a rien à faire.
        compresse = fichier.with_name(f"{fichier.name}.gz")
        if compresse.is_file():
            entetes["Vary"] = "Accept-Encoding"
            if "gzip" in request.headers.get("Accept-Encoding", ""):
                entetes["Content-Encoding"] = "gzip"
                fichier = compresse
        return FileResponse(fichier, media_type=nature, headers=entetes)


def creer_app(reglages: Reglages | None = None) -> FastAPI:
    reglages = reglages or lire_reglages()

    @contextlib.asynccontextmanager
    async def vie(app: FastAPI) -> AsyncIterator[None]:
        with sauvegardes.verrou_exclusif(reglages):
            moteur = await asyncio.to_thread(preparer_base, reglages)
            app.state.lecture = sessionmaker(moteur, expire_on_commit=False)
            app.state.ecriture = sessionmaker(
                moteur.execution_options(ecriture=True), expire_on_commit=False
            )
            synchroniseur = Synchroniseur(reglages, app.state.ecriture)
            app.state.synchroniseur = synchroniseur
            if reglages.sans_authentification:
                journal.warning(
                    "Authentification désactivée : qui atteint l'application a tous les droits."
                )
                with app.state.ecriture.begin() as db:
                    if service_comptes.nombre(db) == 0:
                        service_comptes.creer_compte_libre(db)
            with app.state.lecture.begin() as db:
                if service_comptes.nombre(db) == 0:
                    app.state.fin_initialisation = time.monotonic() + DELAI_INITIALISATION
                    journal.warning(
                        "Première installation : créez le compte exploitant dans les 15 minutes."
                    )
            tache = None
            if reglages.planificateur_actif:
                await asyncio.to_thread(referentiels.installer_communes, app.state.ecriture)
                tache = asyncio.create_task(
                    planificateur.boucle(reglages, app.state.ecriture, synchroniseur)
                )
            try:
                yield
            finally:
                if tache:
                    tache.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await tache
                synchroniseur.attendre(5)
                moteur.dispose()

    app = FastAPI(
        title="Registre phytosanitaire",
        version=VERSION,
        lifespan=vie,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.reglages = reglages
    app.state.tentatives = LimiteTentatives()
    app.state.fin_initialisation = 0.0

    @app.exception_handler(ErreurMetier)
    async def _erreur_metier(_: Request, erreur: ErreurMetier) -> JSONResponse:
        return JSONResponse(
            {"message": erreur.message, "champ": erreur.champ}, status_code=erreur.statut
        )

    @app.exception_handler(RequestValidationError)
    async def _erreur_saisie(_: Request, erreur: RequestValidationError) -> JSONResponse:
        # Le détail de Pydantic reprend la saisie, parfois un mot de passe : on ne le renvoie pas.
        champs = [str(e["loc"][-1]) for e in erreur.errors() if len(e["loc"]) > 1]
        return JSONResponse(
            {
                "message": "Une information manque ou est illisible.",
                "champ": next(iter(champs), None),
            },
            status_code=422,
        )

    @app.middleware("http")
    async def _proteger(request: Request, suite):
        est_api = request.url.path.startswith("/api")
        if (
            est_api
            and request.method not in SANS_EFFET
            and request.headers.get("Sec-Fetch-Site", "same-origin") not in {"same-origin", "none"}
        ):
            reponse = JSONResponse({"message": "Requête refusée.", "champ": None}, status_code=403)
        else:
            reponse = await suite(request)
        for nom, valeur in ENTETES.items():
            reponse.headers.setdefault(nom, valeur)
        if est_api:
            reponse.headers["Cache-Control"] = "no-store"
        return reponse

    @app.get("/healthz")
    def sante() -> dict[str, str]:
        with app.state.lecture.begin() as db:
            db.execute(text("SELECT count(*) FROM compte"))
        return {"etat": "ok"}

    for module in (
        session,
        comptes,
        etablissements,
        entreprises,
        interventions,
        exports,
        ift,
        campagnes,
        parcelles,
        cepages,
        produits,
        administration,
        version,
    ):
        app.include_router(module.routeur)

    @app.api_route(
        "/api/{chemin:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        include_in_schema=False,
    )
    def _inconnue(chemin: str) -> None:
        raise ErreurMetier("Adresse inconnue.", statut=404)

    if reglages.dossier_front:
        _servir_front(app, reglages.dossier_front)
    return app
