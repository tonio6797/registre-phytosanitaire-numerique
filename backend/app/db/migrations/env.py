"""Migrations lancées par l'application, sur la connexion qu'elle fournit."""

from alembic import context

from app.db.models import Base

connexion = context.config.attributes["connexion"]
context.configure(
    connection=connexion,
    target_metadata=Base.metadata,
    render_as_batch=True,
    transactional_ddl=True,
)
with context.begin_transaction():
    context.run_migrations()
