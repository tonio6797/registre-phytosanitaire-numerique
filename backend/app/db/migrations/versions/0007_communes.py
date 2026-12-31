"""Liste officielle des communes, vérifiée chaque mois (PAR-12)."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "commune",
        sa.Column("insee", sa.String(5), nullable=False),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.Column("codes_postaux", sa.String(500), nullable=False),
        sa.Column("actuelle", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("insee", name="pk_commune"),
    )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
