"""Numéro de chaque traitement, par exploitation et par campagne (INT-13)."""

import sqlalchemy as sa
from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

REFUS = "BEGIN SELECT RAISE(ABORT, 'Le registre ne se réécrit pas'); END"
ANNULEE_FIGEE = (
    "CREATE TRIGGER intervention_annulee_figee BEFORE UPDATE ON intervention "
    f"WHEN OLD.statut = 'annule' {REFUS}"
)


def upgrade() -> None:
    for nom in ("campagne", "numero"):
        op.add_column(
            "intervention", sa.Column(nom, sa.Integer(), nullable=False, server_default="0")
        )
    # Un traitement annulé garde sa place dans la suite : il reçoit aussi son numéro.
    op.execute("DROP TRIGGER intervention_annulee_figee")
    op.execute(
        # Même règle que `domain/campagne.py` : sans fin de vendange notée, le 31 octobre.
        "UPDATE intervention SET campagne = CAST(substr(jour, 1, 4) AS INTEGER) + (jour > coalesce("
        "(SELECT v.jour FROM fin_vendange AS v WHERE v.etablissement_id = "
        "intervention.etablissement_id AND v.annee = CAST(substr(intervention.jour, 1, 4) "
        "AS INTEGER)), substr(jour, 1, 4) || '-10-31'))"
    )
    op.execute(
        "UPDATE intervention SET numero = suite.numero FROM ("
        "SELECT id, row_number() OVER "
        "(PARTITION BY etablissement_id, campagne ORDER BY cree_le, rowid) AS numero "
        "FROM intervention"
        ") AS suite WHERE suite.id = intervention.id"
    )
    op.execute(ANNULEE_FIGEE)
    op.create_index(
        "uq_intervention_etablissement_id_campagne_numero",
        "intervention",
        ["etablissement_id", "campagne", "numero"],
        unique=True,
    )
    op.execute(
        "CREATE TRIGGER intervention_numero_fige BEFORE UPDATE OF numero ON intervention "
        f"WHEN NEW.campagne = OLD.campagne AND NEW.numero <> OLD.numero {REFUS}"
    )


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
