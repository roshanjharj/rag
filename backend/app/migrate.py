import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.db import engine

log = logging.getLogger(__name__)

ALEMBIC_INI = Path(__file__).resolve().parent.parent / "alembic.ini"


def alembic_config() -> Config:
    cfg = Config(ALEMBIC_INI)
    cfg.attributes["configure_logging"] = False
    return cfg


def run_migrations() -> None:
    cfg = alembic_config()

    # Databases from before Alembic was added have the tables but no version.
    # Their schema is exactly revision 0001, so mark it as done and carry on.
    tables = inspect(engine).get_table_names()
    if "ai_config" in tables and "alembic_version" not in tables:
        log.info("Existing database found, marking it as revision 0001")
        command.stamp(cfg, "0001")

    command.upgrade(cfg, "head")
