from datetime import timedelta

from app.models import QueryLog, utcnow


def add_logs(db, *rows):
    for row in rows:
        db.add(QueryLog(**{"question": "q", "provider": "openai", "model": "gpt-test"} | row))
    db.commit()


def test_summary_with_no_data(client):
    s = client.get("/api/monitoring/summary?days=7").json()
    assert (s["queries"], s["error_rate"], s["avg_latency_ms"]) == (0, 0, None)
    assert len(s["series"]) == 7


def test_summary_totals(client, db):
    add_logs(
        db,
        {"latency_ms": 100, "prompt_tokens": 10, "completion_tokens": 5, "rating": 1},
        {"latency_ms": 200, "prompt_tokens": 20, "completion_tokens": 5, "rating": -1},
        {"latency_ms": 300, "status": "error"},
        {"latency_ms": 9999, "created_at": utcnow() - timedelta(days=30)},
    )
    s = client.get("/api/monitoring/summary?days=7").json()

    assert (s["queries"], s["errors"], s["error_rate"]) == (3, 1, 0.3333)
    assert (s["avg_latency_ms"], s["p95_latency_ms"]) == (200, 290)
    assert (s["prompt_tokens"], s["completion_tokens"]) == (30, 10)
    assert (s["thumbs_up"], s["thumbs_down"]) == (1, 1)
    assert s["series"][-1]["queries"] == 3
    assert s["models"] == [
        {"provider": "openai", "model": "gpt-test", "queries": 3, "avg_latency_ms": 200, "tokens": 40}
    ]


def test_logs_are_newest_first_and_filterable(client, db):
    add_logs(
        db,
        {"question": "old", "created_at": utcnow() - timedelta(hours=1)},
        {"question": "new"},
        {"question": "broken", "status": "error", "created_at": utcnow() - timedelta(hours=2)},
    )
    assert [r["question"] for r in client.get("/api/monitoring/logs").json()] == ["new", "old", "broken"]
    assert [r["question"] for r in client.get("/api/monitoring/logs?status=error").json()] == ["broken"]
    assert [r["question"] for r in client.get("/api/monitoring/logs?limit=1&offset=1").json()] == ["old"]
