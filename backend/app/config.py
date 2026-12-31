"""Réglages lus dans les variables d'environnement."""

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

# Le numéro n'est écrit que dans pyproject.toml : « uv version » le change (ADM-14).
VERSION: str = tomllib.loads(
    (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
)["project"]["version"]


@dataclass(frozen=True)
class Reglages:
    dossier_donnees: Path
    dossier_front: Path | None = None
    # Par défaut, le cookie est réservé au HTTPS dès que la connexion se fait en HTTPS.
    https_obligatoire: bool = False
    # Chacun entre avec le compte de l'exploitant, sans écran de connexion (ADM-12).
    sans_authentification: bool = False
    heure_sauvegarde: int = 2
    planificateur_actif: bool = True
    # Le ministère a déjà changé d'adresse : elles restent réglables.
    adresse_ephy: str = (
        "https://www.data.gouv.fr/api/1/datasets/r/cb51408e-2b97-43a4-94e2-c0de5c3bf5b2"
    )
    adresse_ift: str = "https://ecoagri.api.agriculture.gouv.fr/ift/v5/api"
    adresse_communes: str = "https://geo.api.gouv.fr/communes?fields=nom,code,codesPostaux"
    adresse_cadastre: str = (
        "https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes"
    )

    @property
    def base(self) -> Path:
        return self.dossier_donnees / "registre.db"

    @property
    def sauvegardes(self) -> Path:
        return self.dossier_donnees / "backups"

    @property
    def verrou(self) -> Path:
        return self.dossier_donnees / "registre.lock"


def _oui(variable: str) -> bool:
    valeur = os.environ.get(variable, "").strip().lower() or "non"
    if valeur not in {"oui", "non"}:
        raise ValueError(f"{variable} doit valoir oui ou non.")
    return valeur == "oui"


def lire_reglages() -> Reglages:
    front = os.environ.get("REGISTRE_FRONT")
    heure = int(os.environ.get("REGISTRE_HEURE_SAUVEGARDE", "2"))
    if not 0 <= heure <= 23:
        raise ValueError("REGISTRE_HEURE_SAUVEGARDE doit être comprise entre 0 et 23.")
    adresses = {
        champ: os.environ[variable].rstrip("/")
        for champ, variable in (
            ("adresse_ephy", "REGISTRE_ADRESSE_EPHY"),
            ("adresse_ift", "REGISTRE_ADRESSE_IFT"),
            ("adresse_communes", "REGISTRE_ADRESSE_COMMUNES"),
            ("adresse_cadastre", "REGISTRE_ADRESSE_CADASTRE"),
        )
        if os.environ.get(variable)
    }
    for adresse in adresses.values():
        if not adresse.startswith(("https://", "http://")):
            raise ValueError(f"Adresse de référentiel invalide : {adresse}")
    return Reglages(
        dossier_donnees=Path(os.environ.get("REGISTRE_DONNEES", "/data")),
        dossier_front=Path(front) if front else None,
        https_obligatoire=os.environ.get("REGISTRE_HTTPS_OBLIGATOIRE", "non").lower() == "oui",
        sans_authentification=_oui("REGISTRE_SANS_AUTHENTIFICATION"),
        heure_sauvegarde=heure,
        **adresses,
    )
