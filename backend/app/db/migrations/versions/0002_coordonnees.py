"""Coordonnées et mentions légales des établissements."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

COLONNES = {
    "forme_juridique": 120,
    "capital": 60,
    "adresse": 200,
    "code_postal": 5,
    "commune": 120,
    "siege": 300,
    "numero_tva": 13,
    "code_naf": 6,
    "ville_rcs": 120,
    "telephone": 30,
    "courriel": 254,
}


def upgrade() -> None:
    for nom, longueur in COLONNES.items():
        op.add_column("etablissement", sa.Column(nom, sa.String(longueur), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
