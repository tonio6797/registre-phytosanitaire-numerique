"""Recherche d'une commune par code INSEE, code postal ou nom (PAR-5, PAR-12).

Tout est lu en base, à la demande. Garder les 35 000 communes en mémoire coûtait plus de 20 Mo, et
un petit NAS les écrivait sur son disque : la page des parcelles attendait leur relecture.
"""

import re
from collections.abc import Iterable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.adapters.communes import Commune
from app.db.models import CommuneOfficielle
from app.domain.texte import mots_de_commune

MAXIMUM = 8


def noms(db: Session, codes: Iterable[str | None]) -> dict[str, str]:
    """Une commune disparue garde son nom, mais n'est plus proposée."""
    cherches = {c for c in codes if c}
    return dict(
        db.execute(
            select(CommuneOfficielle.insee, CommuneOfficielle.nom).where(
                CommuneOfficielle.insee.in_(cherches)
            )
        ).all()
    )


def chercher(db: Session, texte: str) -> list[Commune]:
    """Les codes INSEE d'abord, puis les codes postaux. Pour un nom, le plus court d'abord."""
    c = CommuneOfficielle
    code = "".join(texte.split()).upper()
    if len(code) < 2:
        return []
    # Ni « % » ni « _ » ne passent : le code est filtré ici, les mots le sont par la normalisation.
    if re.fullmatch(r"[0-9][0-9AB][0-9]*", code):
        par_insee = c.insee.like(f"{code}%")
        conditions = [or_(par_insee, (" " + c.codes_postaux).like(f"% {code}%"))]
        ordre = (par_insee.desc(), c.insee)
        # Un code postal complet désigne peu de communes : toutes sont utiles.
        maximum = MAXIMUM if len(code) < 5 else None
    else:
        mots = mots_de_commune(texte)
        if not mots:
            return []
        conditions = [(" " + c.recherche).like(f"% {mot}%") for mot in mots]
        ordre = (c.recherche.like(f"{' '.join(mots)}%").desc(), func.length(c.recherche), c.insee)
        maximum = MAXIMUM
    lues = db.execute(
        select(c.insee, c.nom, c.codes_postaux)
        .where(c.actuelle, *conditions)
        .order_by(*ordre)
        .limit(maximum)
    )
    return [Commune(insee, nom, tuple(postaux.split())) for insee, nom, postaux in lues]
