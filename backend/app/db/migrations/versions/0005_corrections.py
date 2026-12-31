"""Culture et conduite bio corrigées à la main, à côté des valeurs déclarées (PAR-3)."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("parcelle_campagne", sa.Column("precision_saisie", sa.String(3), nullable=True))
    op.add_column("parcelle_campagne", sa.Column("bio_saisi", sa.Boolean(), nullable=True))


def downgrade() -> None:
    raise NotImplementedError("Le retour en arrière passe par la restauration d'une sauvegarde.")
