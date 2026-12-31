"""Socle : comptes, sessions, établissements, tâches."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "compte",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("identifiant", sa.String(60), nullable=False),
        sa.Column("nom", sa.String(120), nullable=False),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("mot_de_passe_hash", sa.String(255), nullable=False),
        sa.Column("actif", sa.Boolean(), nullable=False),
        sa.Column("cree_le", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "role IN ('exploitant', 'operateur', 'lecteur')", name=op.f("ck_compte_role")
        ),
        sa.PrimaryKeyConstraint("id", name="pk_compte"),
        sa.UniqueConstraint("identifiant", name="uq_compte_identifiant"),
    )
    op.create_table(
        "etablissement",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("siret", sa.String(14), nullable=False),
        sa.Column("nom", sa.String(160), nullable=False),
        sa.Column("type", sa.String(20), nullable=False),
        sa.Column("pacage", sa.String(9), nullable=True),
        sa.Column("actif", sa.Boolean(), nullable=False),
        sa.Column("cree_le", sa.DateTime(), nullable=False),
        sa.CheckConstraint(
            "type IN ('exploitation', 'prestataire')", name=op.f("ck_etablissement_type")
        ),
        sa.CheckConstraint("length(siret) = 14", name=op.f("ck_etablissement_siret")),
        sa.PrimaryKeyConstraint("id", name="pk_etablissement"),
        sa.UniqueConstraint("siret", name="uq_etablissement_siret"),
    )
    op.create_table(
        "execution_tache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tache", sa.String(60), nullable=False),
        sa.Column("terminee_le", sa.DateTime(), nullable=False),
        sa.Column("reussie", sa.Boolean(), nullable=False),
        sa.Column("message", sa.String(500), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_execution_tache"),
    )
    op.create_index("ix_execution_tache_tache", "execution_tache", ["tache"])
    op.create_table(
        "session_compte",
        sa.Column("jeton_hash", sa.String(64), nullable=False),
        sa.Column("compte_id", sa.Integer(), nullable=False),
        sa.Column("csrf", sa.String(64), nullable=False),
        sa.Column("expire_le", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["compte_id"], ["compte.id"], name="fk_session_compte_compte_id"),
        sa.PrimaryKeyConstraint("jeton_hash", name="pk_session_compte"),
    )
    op.create_index("ix_session_compte_compte_id", "session_compte", ["compte_id"])


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
