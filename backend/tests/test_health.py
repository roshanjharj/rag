from app import main
from app.db import get_db


def test_healthy(client):
    assert client.get("/api/health").json() == {
        "database": "ok",
        "vector_store": "ok",
        "chat": "demo/extractive",
        "embeddings": "demo/hashing-384",
    }


def test_reports_a_dead_database_instead_of_crashing(client):
    class DeadSession:
        def execute(self, *args):
            raise ConnectionError("gone")

        get = execute

    main.app.dependency_overrides[get_db] = DeadSession
    try:
        res = client.get("/api/health")
    finally:
        main.app.dependency_overrides.clear()

    assert res.status_code == 200
    assert (res.json()["database"], res.json()["vector_store"]) == ("down", "ok")
