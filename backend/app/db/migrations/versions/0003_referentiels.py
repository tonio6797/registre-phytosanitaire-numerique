"""Référentiels : catalogue E-Phy, doses IFT et lots d'import."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_lot",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("campagne", sa.String(4), nullable=True),
        sa.Column("empreinte", sa.String(64), nullable=False),
        sa.Column("analyse", sa.Integer(), nullable=False),
        sa.Column("publie_le", sa.Date(), nullable=True),
        sa.Column("importe_le", sa.DateTime(), nullable=False),
        sa.Column("verifie_le", sa.DateTime(), nullable=False),
        sa.Column("lignes", sa.Integer(), nullable=False),
        sa.Column("ignorees", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_import_lot"),
    )
    op.create_table(
        "produit",
        sa.Column("amm", sa.String(7), nullable=False),
        sa.Column("nom", sa.String(200), nullable=False),
        sa.Column("autres_noms", sa.String(500), nullable=True),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("titulaire", sa.String(200), nullable=True),
        sa.Column("fonctions", sa.String(300), nullable=True),
        sa.Column("substances", sa.String(1000), nullable=True),
        sa.Column("amateur", sa.Boolean(), nullable=False),
        sa.Column("autorise", sa.Boolean(), nullable=False),
        sa.Column("retire_le", sa.Date(), nullable=True),
        sa.Column("amm_reference", sa.String(7), nullable=True),
        sa.Column("usage_vigne", sa.String(10), nullable=True),
        sa.Column("fin_utilisation", sa.Date(), nullable=True),
        sa.Column("recherche", sa.String(800), nullable=False),
        sa.PrimaryKeyConstraint("amm", name="pk_produit"),
    )
    op.create_table(
        "usage",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("amm", sa.String(7), nullable=False),
        sa.Column("libelle", sa.String(200), nullable=False),
        sa.Column("mode", sa.String(100), nullable=True),
        sa.Column("cible", sa.String(100), nullable=True),
        sa.Column("etat", sa.String(40), nullable=False),
        sa.Column("dose", sa.String(30), nullable=True),
        sa.Column("unite", sa.String(40), nullable=True),
        sa.Column("stade_min", sa.String(10), nullable=True),
        sa.Column("stade_max", sa.String(10), nullable=True),
        sa.Column("delai_recolte_jours", sa.Integer(), nullable=True),
        sa.Column("delai_recolte_stade", sa.String(10), nullable=True),
        sa.Column("applications_max", sa.Integer(), nullable=True),
        sa.Column("intervalle_jours", sa.Integer(), nullable=True),
        sa.Column("fin_utilisation", sa.Date(), nullable=True),
        sa.Column("condition", sa.String(2000), nullable=True),
        sa.ForeignKeyConstraint(["amm"], ["produit.amm"], name="fk_usage_amm"),
        sa.PrimaryKeyConstraint("id", name="pk_usage"),
    )
    op.create_table(
        "dose_reference",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("campagne", sa.String(4), nullable=False),
        sa.Column("amm", sa.String(7), nullable=False),
        sa.Column("type_dose", sa.String(2), nullable=False),
        sa.Column("cible_id", sa.String(10), nullable=True),
        sa.Column("cible", sa.String(100), nullable=True),
        sa.Column("dose", sa.String(30), nullable=True),
        sa.Column("unite", sa.String(20), nullable=True),
        sa.Column("segment", sa.String(20), nullable=False),
        sa.Column("biocontrole", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_dose_reference"),
    )
    op.create_index("ix_import_lot_source", "import_lot", ["source"])
    op.create_index("ix_usage_amm", "usage", ["amm"])
    op.create_index("ix_dose_reference_campagne_amm", "dose_reference", ["campagne", "amm"])


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
