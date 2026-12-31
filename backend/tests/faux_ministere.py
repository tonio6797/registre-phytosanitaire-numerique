"""Remplace data.gouv.fr et le ministère : sert les fichiers réduits de `fixtures/`.

Sert aussi aux parcours du front : `python -m tests.faux_ministere` écrit son port, puis tourne.
"""

import gzip
import io
import json
import sys
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from app.adapters.communes import livrees
from app.adapters.telepac import dossier

FIXTURES = Path(__file__).parent / "fixtures"
JOUR = (2026, 12, 23, 4, 0, 0)


def archive_ephy(remplacements: dict[str, str] | None = None) -> bytes:
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as archive:
        for fichier in sorted((FIXTURES / "ephy").iterdir()):
            texte = fichier.read_text(encoding="utf-8")
            for avant, apres in (remplacements or {}).items():
                texte = texte.replace(avant, apres)
            archive.writestr(zipfile.ZipInfo(fichier.name, JOUR), texte)
    return tampon.getvalue()


def liste_communes(remplacees: dict[str, dict | None] | None = None) -> bytes:
    """La liste livrée, au format de l'API. `None` retire une commune."""
    lignes = {
        c.insee: {"nom": c.nom, "code": c.insee, "codesPostaux": list(c.codes_postaux)}
        for c in livrees()
    } | (remplacees or {})
    return json.dumps([ligne for ligne in lignes.values() if ligne], ensure_ascii=False).encode()


def plan_cadastral(parcelles: dict[str, list]) -> bytes:
    """Une parcelle par ligne, comme les fichiers publiés."""
    lignes = [
        json.dumps(
            {
                "type": "Feature",
                "id": cle,
                "geometry": {"type": "Polygon", "coordinates": contour[0]},
                "properties": {"id": cle},
            }
        )
        for cle, contour in parcelles.items()
    ]
    texte = '{"type":"FeatureCollection","features":[\n' + ",\n".join(lignes) + "\n]}\n"
    return gzip.compress(texte.encode())


def casier_et_plan() -> tuple[bytes, dict[str, bytes]]:
    """Un casier viticole et un plan inventés, posés sur les parcelles du dossier Telepac."""
    lues = dossier.analyser((FIXTURES / "telepac" / "dossier_2026.xml").read_bytes()).parcelles
    premiere = json.loads(json.dumps(lues[0].contour))
    # La même, glissée de la moitié de sa largeur : à cheval sur le bord.
    xs = [x for x, _ in premiere[0][0]]
    glisse = (max(xs) - min(xs)) * 0.55

    def deplacer(dx: float) -> list:
        return [[[(x + dx, y) for x, y in anneau] for anneau in p] for p in premiere]

    plan = {
        "210540000A0001": premiere,
        "210540000A0002": deplacer(-glisse),
        "210540000A0003": deplacer(1),
    }
    entete, *_ = (FIXTURES / "cvi" / "fiche_de_compte.csv").read_text("utf-8").splitlines()
    lignes = [entete]
    for commune, nom, numero, ordre, cepage, surface in (
        ("210054", "BEAUNE", "0001", "1", "PINOT NOIR N", "0,4"),
        ("210054", "BEAUNE", "0001", "2", "CHARDONNAY B", "0,4"),
        ("210054", "BEAUNE", "0002", "1", "PINOT NOIR N", "0,8"),
        ("210054", "BEAUNE", "0003", "1", "PINOT NOIR N", "0,4"),
        ("210054", "BEAUNE", "0004", "1", "PINOT NOIR N", "0,4"),
        ("210999", "COMMUNE SANS PLAN", "0001", "1", "PINOT NOIR N", "0,4"),
    ):
        lignes.append(
            f"0;FICTIF;0;{commune}   0A{numero};0,8;;{nom};ESSAIS;{ordre};{surface}"
            f";;2009-2010;;{cepage}" + ";" * 9
        )
    fichier = "\r\n".join(lignes).encode()
    return fichier, {"/cadastre/21/21054/cadastre-21054-parcelles.json.gz": plan_cadastral(plan)}


def reponses() -> dict[str, bytes]:
    campagnes = [{"idMetier": annee} for annee in ("2025", "2026")]
    return {
        "/ephy": archive_ephy(),
        "/ift/campagnes": json.dumps(campagnes).encode(),
        **{
            f"/ift/doses-reference/{annee}/GCU4/csv": (
                FIXTURES / "ift" / f"doses_{annee}.csv"
            ).read_bytes()
            for annee in ("2025", "2026")
        },
        "/communes": liste_communes(),
        **casier_et_plan()[1],
    }


def creer_serveur(contenus: dict[str, bytes]) -> ThreadingHTTPServer:
    class Reponse(BaseHTTPRequestHandler):
        def do_GET(self):
            contenu = contenus.get(self.path)
            self.send_response(200 if contenu is not None else 404)
            self.end_headers()
            self.wfile.write(contenu or b"")

        def log_message(self, *_):
            pass

    return ThreadingHTTPServer(("127.0.0.1", 0), Reponse)


if __name__ == "__main__":
    if sys.argv[1:] == ["casier"]:
        sys.stdout.buffer.write(casier_et_plan()[0])
        sys.exit()
    serveur = creer_serveur(reponses())
    print(serveur.server_port, flush=True)
    serveur.serve_forever()
