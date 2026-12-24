import os
import tempfile

import chromadb
import pytest
from sqlalchemy.engine import make_url

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://kestrel:kestrel@localhost:5432/kestrel_test")
# Every test truncates the tables, so refuse to run against anything else.
if not (make_url(TEST_DB).database or "").endswith("_test"):
    raise RuntimeError("TEST_DATABASE_URL must point at a database whose name ends in _test")

# app.db builds its engine on import, so these have to be set before importing app.
os.environ["DATABASE_URL"] = TEST_DB
os.environ["SECRET_KEY"] = "test-secret"
os.environ["UPLOAD_DIR"] = tempfile.mkdtemp(prefix="kestrel-tests-")
os.environ["MAX_UPLOAD_MB"] = "1"

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app import main  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.rag import vectorstore  # noqa: E402
from tests.helpers import FakeChat  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def schema():
    main.init_db()


@pytest.fixture(autouse=True)
def clean_db(schema):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with engine.begin() as conn:
        conn.execute(text(f"truncate {tables} restart identity"))


@pytest.fixture(autouse=True)
def chroma(monkeypatch):
    """A real Chroma, but in memory instead of the server."""
    client = chromadb.EphemeralClient()
    # Ephemeral clients share state within a process, so start empty.
    for col in client.list_collections():
        client.delete_collection(col.name)
    monkeypatch.setattr(vectorstore, "chroma_client", lambda: client)
    monkeypatch.setattr(main, "chroma_client", lambda: client)
    return client


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def fake_llm(client, monkeypatch):
    """Switches the app to OpenAI but answers from a fake model. Never hits the network."""
    llm = FakeChat()
    monkeypatch.setattr("app.rag.chain.build_chat_model", lambda cfg, creds: llm)
    cfg = client.get("/api/settings").json()
    cfg |= {"chat_provider": "openai", "chat_model": "gpt-test"}
    assert client.put("/api/settings", json=cfg).status_code == 200
    return llm
