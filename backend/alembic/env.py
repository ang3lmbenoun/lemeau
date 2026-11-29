import os

from alembic import context
from sqlalchemy import create_engine, pool

config = context.config
target_metadata = None


def _url():
    from app.db_url import database_url
    return database_url()


def run_migrations_offline() -> None:
    u = _url()
    context.configure(url=u if isinstance(u, str) else u.render_as_string(hide_password=False), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
