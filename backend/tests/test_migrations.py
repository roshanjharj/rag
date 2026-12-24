import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.db import Base, engine
from app.migrate import alembic_config, run_migrations
from app.models import AIConfig


def schema_diff():
    with engine.connect() as conn:
        return compare_metadata(MigrationContext.configure(conn), Base.metadata)


@pytest.fixture(autouse=True)
def restore_schema():
    yield
    run_migrations()


def test_migrations_match_the_models():
    """Fails when a model changes without a migration."""
    assert schema_diff() == []


def test_downgrade_and_back():
    command.downgrade(alembic_config(), "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    run_migrations()
    assert schema_diff() == []


def test_database_from_before_alembic_is_adopted(db):
    db.add(AIConfig(id=1, chat_model="keep-me"))
    db.commit()
    with engine.begin() as conn:
        conn.execute(text("drop table alembic_version"))

    run_migrations()

    db.expire_all()
    assert db.get(AIConfig, 1).chat_model == "keep-me"
    assert schema_diff() == []
