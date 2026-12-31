"""Produits préférés de chaque compte (PRO-8)."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "produit_favori",
        sa.Column("compte_id", sa.Integer(), nullable=False),
        sa.Column("amm", sa.String(7), nullable=False),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.ForeignKeyConstraint(["compte_id"], ["compte.id"], name="fk_produit_favori_compte_id"),
        sa.PrimaryKeyConstraint("compte_id", "amm", name="pk_produit_favori"),
    )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
