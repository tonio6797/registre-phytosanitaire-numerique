"""Interventions, traitements, révisions et brouillons (INT-1 à INT-10)."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None

# Une migration qui recrée l'une de ces tables doit recréer ses déclencheurs.
DECLENCHEURS = {
    "revision_sans_modification": "UPDATE ON revision",
    "revision_sans_suppression": "DELETE ON revision",
    "intervention_sans_suppression": "DELETE ON intervention",
    "traitement_sans_suppression": "DELETE ON traitement",
    "intervention_annulee_figee": "UPDATE ON intervention WHEN OLD.statut = 'annule'",
    "traitement_annule_fige": "UPDATE ON traitement WHEN OLD.statut = 'annule'",
}


def upgrade() -> None:
    op.create_table(
        "intervention",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("statut", sa.String(10), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("jour", sa.Date(), nullable=False),
        sa.Column("heure_debut", sa.String(5), nullable=True),
        sa.Column("heure_fin", sa.String(5), nullable=True),
        sa.Column("exploitation_siret", sa.String(14), nullable=False),
        sa.Column("exploitation_nom", sa.String(160), nullable=False),
        sa.Column("pacage", sa.String(9), nullable=True),
        sa.Column("prestataire_id", sa.Integer(), nullable=True),
        sa.Column("prestataire_siret", sa.String(14), nullable=True),
        sa.Column("prestataire_nom", sa.String(160), nullable=True),
        sa.Column("stade", sa.String(10), nullable=True),
        sa.Column("volume", sa.String(30), nullable=True),
        sa.Column("rentree", sa.JSON(), nullable=True),
        sa.Column("commentaire", sa.String(2000), nullable=True),
        sa.Column("cree_le", sa.DateTime(), nullable=False),
        sa.CheckConstraint("statut IN ('enregistre', 'annule')", name="ck_intervention_statut"),
        sa.ForeignKeyConstraint(
            ["etablissement_id"], ["etablissement.id"], name="fk_intervention_etablissement_id"
        ),
        sa.ForeignKeyConstraint(
            ["prestataire_id"], ["etablissement.id"], name="fk_intervention_prestataire_id"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_intervention"),
    )
    op.create_index(
        "ix_intervention_etablissement_id_jour", "intervention", ["etablissement_id", "jour"]
    )
    op.create_table(
        "traitement",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("intervention_id", sa.String(36), nullable=False),
        sa.Column("statut", sa.String(10), nullable=False),
        sa.Column("ordre", sa.Integer(), nullable=False),
        sa.Column("ligne", sa.Integer(), nullable=False),
        sa.Column("produit", sa.String(200), nullable=False),
        sa.Column("amm", sa.String(7), nullable=True),
        sa.Column("dose", sa.String(30), nullable=False),
        sa.Column("unite", sa.String(40), nullable=False),
        sa.Column("cible", sa.String(100), nullable=True),
        sa.Column("mode", sa.String(100), nullable=True),
        sa.Column("parcelle_id", sa.Integer(), nullable=False),
        sa.Column("parcelle", sa.String(80), nullable=False),
        sa.Column("ilot", sa.String(4), nullable=True),
        sa.Column("numero", sa.String(3), nullable=True),
        sa.Column("insee", sa.String(5), nullable=True),
        sa.Column("longitude", sa.Double(), nullable=True),
        sa.Column("latitude", sa.Double(), nullable=True),
        sa.Column("precision", sa.String(3), nullable=True),
        sa.Column("bio", sa.Boolean(), nullable=False),
        sa.Column("surface_parcelle_m2", sa.Integer(), nullable=True),
        sa.Column("surface_traitee_m2", sa.Integer(), nullable=False),
        sa.CheckConstraint("statut IN ('enregistre', 'annule')", name="ck_traitement_statut"),
        sa.ForeignKeyConstraint(
            ["intervention_id"], ["intervention.id"], name="fk_traitement_intervention_id"
        ),
        sa.ForeignKeyConstraint(["parcelle_id"], ["parcelle.id"], name="fk_traitement_parcelle_id"),
        sa.PrimaryKeyConstraint("id", name="pk_traitement"),
    )
    op.create_index("ix_traitement_intervention_id", "traitement", ["intervention_id"])
    op.create_index("ix_traitement_parcelle_id_amm", "traitement", ["parcelle_id", "amm"])
    op.create_table(
        "revision",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("intervention_id", sa.String(36), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("action", sa.String(12), nullable=False),
        sa.Column("etat", sa.JSON(), nullable=False),
        sa.Column("compte_id", sa.Integer(), nullable=False),
        sa.Column("auteur", sa.String(120), nullable=False),
        sa.Column("motif", sa.String(500), nullable=True),
        sa.Column("le", sa.DateTime(), nullable=False),
        sa.Column("cle", sa.String(36), nullable=False),
        sa.Column("empreinte", sa.String(64), nullable=False),
        sa.ForeignKeyConstraint(
            ["intervention_id"], ["intervention.id"], name="fk_revision_intervention_id"
        ),
        sa.ForeignKeyConstraint(["compte_id"], ["compte.id"], name="fk_revision_compte_id"),
        sa.UniqueConstraint("intervention_id", "numero", name="uq_revision_intervention_id"),
        sa.UniqueConstraint("cle", name="uq_revision_cle"),
        sa.PrimaryKeyConstraint("id", name="pk_revision"),
    )
    op.create_table(
        "brouillon",
        sa.Column("id", sa.String(36), nullable=False),
        sa.Column("etablissement_id", sa.Integer(), nullable=False),
        sa.Column("compte_id", sa.Integer(), nullable=False),
        sa.Column("saisie", sa.JSON(), nullable=False),
        sa.Column("modifie_le", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(
            ["etablissement_id"], ["etablissement.id"], name="fk_brouillon_etablissement_id"
        ),
        sa.ForeignKeyConstraint(["compte_id"], ["compte.id"], name="fk_brouillon_compte_id"),
        sa.PrimaryKeyConstraint("id", name="pk_brouillon"),
    )
    op.create_index("ix_brouillon_etablissement_id", "brouillon", ["etablissement_id"])
    for nom, evenement in DECLENCHEURS.items():
        op.execute(
            f"CREATE TRIGGER {nom} BEFORE {evenement} "
            "BEGIN SELECT RAISE(ABORT, 'Le registre ne se réécrit pas'); END"
        )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
