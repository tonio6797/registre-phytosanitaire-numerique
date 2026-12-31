"""Mentions de danger, ZNT, conditions d'emploi (PRO-7) et plantations du casier (PAR-14)."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("produit", sa.Column("mentions", sa.String(300), nullable=True))
    for znt in ("znt_aquatique", "znt_arthropodes", "znt_plantes"):
        op.add_column("usage", sa.Column(znt, sa.Integer(), nullable=True))
    op.create_table(
        "condition_emploi",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("amm", sa.String(7), nullable=False),
        sa.Column("categorie", sa.String(60), nullable=False),
        sa.Column("texte", sa.String(8000), nullable=False),
        sa.ForeignKeyConstraint(["amm"], ["produit.amm"], name="fk_condition_emploi_amm_produit"),
        sa.PrimaryKeyConstraint("id", name="pk_condition_emploi"),
    )
    op.create_index("ix_condition_emploi_amm", "condition_emploi", ["amm"])
    op.create_table(
        "plantation",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("parcelle_id", sa.Integer(), nullable=True),
        sa.Column("commune", sa.String(100), nullable=True),
        sa.Column("insee", sa.String(5), nullable=True),
        sa.Column("section", sa.String(100), nullable=True),
        sa.Column("numero", sa.String(100), nullable=True),
        sa.Column("lieu_dit", sa.String(100), nullable=True),
        sa.Column("cepage", sa.String(100), nullable=False),
        sa.Column("surface_m2", sa.Integer(), nullable=True),
        sa.Column("annee", sa.String(100), nullable=True),
        sa.Column("ordre", sa.String(100), nullable=True),
        sa.ForeignKeyConstraint(
            ["etablissement_id"], ["etablissement.id"], name="fk_plantation_etablissement_id"
        ),
        sa.ForeignKeyConstraint(["parcelle_id"], ["parcelle.id"], name="fk_plantation_parcelle_id"),
        sa.PrimaryKeyConstraint("id", name="pk_plantation"),
    )
    op.create_index("ix_plantation_etablissement_id", "plantation", ["etablissement_id"])


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
