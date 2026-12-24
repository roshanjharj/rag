from logging.config import fileConfig

from alembic import context
from sqlalchemy import text

from app import models  # noqa: F401  registers the tables on Base.metadata
from app.db import Base, engine

config = context.config

# When the app runs migrations at startup it has already set up logging.
if config.attributes.get("configure_logging", True):
    fileConfig(config.config_file_name)


def run_offline() -> None:
    context.configure(
        url=engine.url.render_as_string(hide_password=False),
        target_metadata=Base.metadata,
        literal_binds=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            # Two instances starting together would otherwise race each other.
            connection.execute(text("select pg_advisory_xact_lock(72431)"))
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
