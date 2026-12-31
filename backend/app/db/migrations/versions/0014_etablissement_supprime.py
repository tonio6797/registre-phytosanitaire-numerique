"""Suppression d'un établissement que le registre ne cite pas (ADM-8)."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("etablissement", sa.Column("supprime_le", sa.DateTime(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
