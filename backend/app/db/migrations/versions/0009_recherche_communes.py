"""Nom de commune prêt à être cherché en base (PAR-5)."""

import re
import unicodedata

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def _recherche(nom: str) -> str:
    """Copie de `mots_de_commune` à cette date : une migration ne change plus."""
    texte = unicodedata.normalize("NFKD", nom.lower().replace("œ", "oe").replace("æ", "ae"))
    sans_accent = "".join(c for c in texte if not unicodedata.combining(c))
    abreges = {"st": "saint", "ste": "sainte"}
    return " ".join(abreges.get(m, m) for m in re.findall(r"[a-z0-9]+", sans_accent))


def upgrade() -> None:
    op.add_column(
        "commune", sa.Column("recherche", sa.String(250), nullable=False, server_default="")
    )
    connexion = op.get_bind()
    noms = connexion.execute(sa.text("SELECT insee, nom FROM commune")).all()
    if noms:
        connexion.execute(
            sa.text("UPDATE commune SET recherche = :recherche WHERE insee = :insee"),
            [{"insee": insee, "recherche": _recherche(nom)} for insee, nom in noms],
        )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
