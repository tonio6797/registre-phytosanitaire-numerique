"""Supprime de ghcr.io les images que plus rien n'utilise. Lancé par nettoyer-images.yml.

Une image pour plusieurs processeurs est un index qui en cite d'autres, sans étiquette. En effacer
une casserait `latest` : on garde donc tout ce que citent les images étiquetées à conserver.
"""

import base64
import json
import os
import re
import sys
import urllib.request
from datetime import UTC, datetime, timedelta

# `latest` et `1.2.3`, qu'image.yml publie. `1.2` et `1.2.3-rc.1` sont gardées par prudence.
GARDEES = re.compile(r"latest|\d+\.\d+(\.\d+(-[0-9A-Za-z.-]+)?)?")
# Une publication en cours envoie ses morceaux avant l'index qui les cite.
DELAI = timedelta(hours=1)
FORMATS = ", ".join(
    [
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
    ]
)


def etiquettes(version: dict) -> list[str]:
    return version["metadata"]["container"]["tags"]


def a_supprimer(versions: list[dict], lire_manifeste, maintenant: datetime) -> list[dict]:
    """`lire_manifeste` lève une erreur s'il échoue : dans le doute, rien n'est supprimé."""
    racines = [v for v in versions if any(GARDEES.fullmatch(t) for t in etiquettes(v))]
    if not any("latest" in etiquettes(v) for v in racines):
        raise RuntimeError("Aucune image « latest » : rien n'est supprimé.")
    utiles = {v["name"] for v in racines}
    for racine in racines:
        utiles |= {m["digest"] for m in lire_manifeste(racine["name"]).get("manifests", [])}
    connues = {v["name"] for v in versions}
    if manquantes := utiles - connues:
        raise RuntimeError(
            f"Liste incomplète, il manque {sorted(manquantes)} : rien n'est supprimé."
        )
    return [
        v
        for v in versions
        if v["name"] not in utiles and maintenant - datetime.fromisoformat(v["created_at"]) > DELAI
    ]


def refuser_si_publication(passages: list[dict]) -> None:
    """Une publication peut réutiliser une image jugée inutile : ne rien supprimer alors."""
    if any(p["status"] != "completed" for p in passages):
        raise RuntimeError(
            "L'action « Image » est en cours : arrêt. Relancez quand elle est finie."
        )


def appeler(adresse: str, autorisation: str, methode: str = "GET", accepter: str = "*/*"):
    demande = urllib.request.Request(  # noqa: S310 : adresses https écrites ici
        adresse, method=methode, headers={"Authorization": autorisation, "Accept": accepter}
    )
    with urllib.request.urlopen(demande, timeout=30) as reponse:  # noqa: S310
        corps = reponse.read()
    return json.loads(corps) if corps else None


def main() -> None:
    proprietaire, depot = os.environ["GITHUB_REPOSITORY"].lower().split("/")
    jeton = os.environ["GITHUB_TOKEN"]
    supprimer = os.environ.get("SUPPRIMER") == "true"
    api = f"https://api.github.com/users/{proprietaire}/packages/container/{depot}/versions"
    porteur = f"Bearer {jeton}"

    depot_api = f"https://api.github.com/repos/{proprietaire}/{depot}"
    passages = f"{depot_api}/actions/workflows/image.yml/runs?per_page=100"

    def verifier_publications() -> None:
        refuser_si_publication(appeler(passages, porteur)["workflow_runs"])

    verifier_publications()
    versions: list[dict] = []
    page = 1
    while lot := appeler(f"{api}?per_page=100&page={page}", porteur):
        versions += lot
        page += 1

    identite = base64.b64encode(f"{proprietaire}:{jeton}".encode()).decode()
    portee = f"service=ghcr.io&scope=repository:{proprietaire}/{depot}:pull"
    acces = appeler(f"https://ghcr.io/token?{portee}", f"Basic {identite}")["token"]

    def lire_manifeste(empreinte: str) -> dict:
        adresse = f"https://ghcr.io/v2/{proprietaire}/{depot}/manifests/{empreinte}"
        return appeler(adresse, f"Bearer {acces}", accepter=FORMATS)

    inutiles = a_supprimer(versions, lire_manifeste, datetime.now(UTC))
    ids = {v["id"] for v in inutiles}
    for v in versions:
        if v["id"] in ids:
            sort = "supprimée" if supprimer else "à supprimer"
            if supprimer:
                verifier_publications()
                appeler(f"{api}/{v['id']}", porteur, "DELETE")
        else:
            sort = "gardée"
        noms = ", ".join(etiquettes(v)) or "sans étiquette"
        print(f"{sort:12} {v['created_at'][:10]} {v['name'][:19]} {noms}", flush=True)
    print(f"{len(versions)} images, dont {len(inutiles)} inutiles.")
    if inutiles and not supprimer:
        print("Rien n'est supprimé. Relancez en cochant « Supprimer ».")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as erreur:
        sys.exit(f"::error::{erreur}")
