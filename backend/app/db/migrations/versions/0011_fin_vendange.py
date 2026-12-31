"""Date de fin de vendange, qui sépare deux campagnes (IFT-1)."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "fin_vendange",
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("annee", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("jour", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(
            ["etablissement_id"],
            ["etablissement.id"],
            name="fk_fin_vendange_etablissement_id",
        ),
        sa.PrimaryKeyConstraint("etablissement_id", "annee", name="pk_fin_vendange"),
    )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
