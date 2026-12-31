"""Suppression d'une parcelle jamais traitée (PAR-13)."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("parcelle", sa.Column("supprimee_le", sa.DateTime(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
