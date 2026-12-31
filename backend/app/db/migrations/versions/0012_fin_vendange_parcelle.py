"""Date de fin de vendange propre à une parcelle (IFT-1)."""

import sqlalchemy as sa
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fin_vendange_parcelle",
        sa.Column("parcelle_id", sa.Integer(), nullable=False),
        sa.Column("annee", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("jour", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["parcelle_id"], ["parcelle.id"], name="fk_fin_vendange_parcelle_parcelle_id"
        ),
        sa.PrimaryKeyConstraint("parcelle_id", "annee", name="pk_fin_vendange_parcelle"),
    )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
