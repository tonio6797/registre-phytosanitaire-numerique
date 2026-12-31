"""Parcelles par campagne, groupes et imports du parcellaire."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "parcelle",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(80), nullable=True),
        sa.ForeignKeyConstraint(
            ["etablissement_id"], ["etablissement.id"], name="fk_parcelle_etablissement_id"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_parcelle"),
    )
    op.create_table(
        "parcelle_campagne",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("parcelle_id", sa.Integer(), nullable=False),
        sa.Column("campagne", sa.String(4), nullable=False),
        sa.Column("retiree", sa.Boolean(), nullable=False),
        sa.Column("ilot", sa.String(4), nullable=True),
        sa.Column("numero", sa.String(3), nullable=True),
        sa.Column("insee", sa.String(5), nullable=True),
        sa.Column("code_culture", sa.String(3), nullable=True),
        sa.Column("precision", sa.String(3), nullable=True),
        sa.Column("bio", sa.Boolean(), nullable=False),
        sa.Column("type_bio", sa.String(20), nullable=True),
        sa.Column("surface_contour_m2", sa.Integer(), nullable=True),
        sa.Column("surface_saisie_m2", sa.Integer(), nullable=True),
        sa.Column("surface_admissible_ares", sa.Integer(), nullable=True),
        sa.Column("contour", sa.JSON(), nullable=True),
        sa.Column("longitude", sa.Double(), nullable=True),
        sa.Column("latitude", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(
            ["parcelle_id"], ["parcelle.id"], name="fk_parcelle_campagne_parcelle_id"
        ),
        sa.UniqueConstraint("parcelle_id", "campagne", name="uq_parcelle_campagne_parcelle_id"),
        sa.PrimaryKeyConstraint("id", name="pk_parcelle_campagne"),
    )
    op.create_table(
        "groupe",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("nom", sa.String(60), nullable=False),
        sa.ForeignKeyConstraint(
            ["etablissement_id"], ["etablissement.id"], name="fk_groupe_etablissement_id"
        ),
        sa.UniqueConstraint("etablissement_id", "nom", name="uq_groupe_etablissement_id"),
        sa.PrimaryKeyConstraint("id", name="pk_groupe"),
    )
    op.create_table(
        "groupe_parcelle",
        sa.Column("groupe_id", sa.Integer(), nullable=False),
        sa.Column("parcelle_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["parcelle_id"], ["parcelle.id"], name="fk_groupe_parcelle_parcelle_id"
        ),
        sa.ForeignKeyConstraint(["groupe_id"], ["groupe.id"], name="fk_groupe_parcelle_groupe_id"),
        sa.PrimaryKeyConstraint("groupe_id", "parcelle_id", name="pk_groupe_parcelle"),
    )
    op.create_table(
        "import_parcellaire",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("campagne", sa.String(4), nullable=False),
        sa.Column("empreinte", sa.String(64), nullable=False),
        sa.Column("version_format", sa.String(80), nullable=False),
        sa.Column("importe_le", sa.DateTime(), nullable=False),
        sa.Column("parcelles", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["etablissement_id"],
            ["etablissement.id"],
            name="fk_import_parcellaire_etablissement_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_import_parcellaire"),
    )
    op.create_index("ix_parcelle_etablissement_id", "parcelle", ["etablissement_id"])


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
