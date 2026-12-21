from alembic import context
from sqlalchemy import create_engine, pool

from app.core.settings import get_settings, normalise_db_url
from app.db.models import Base

config = context.config
target_metadata = Base.metadata


def run_migrations_online() -> None:
    # Tests pass an open connection; normal runs build one from the environment.
    connection = config.attributes.get("connection")
    if connection is not None:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()
        return

    url = get_settings().migration_url
    if not url:
        raise RuntimeError("Set DATABASE_URL_DIRECT or DATABASE_URL before running migrations.")
    engine = create_engine(normalise_db_url(url), poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Offline migrations are not supported; run against a database.")
run_migrations_online()
