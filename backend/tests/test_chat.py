import asyncio

import pytest

from app.models import QueryLog
from app.rag.chain import _text, stream_answer
from app.schemas import ChatRequest
from tests.helpers import EXPENSES, LEAVE_POLICY, answer_text, ask, upload


@pytest.fixture
def docs(client):
    upload(client, ("leave.md", LEAVE_POLICY), ("expenses.txt", EXPENSES))


def test_demo_mode_quotes_the_right_document(client, docs):
    events = ask(client, "What is the hotel limit in London?")

    assert events[0]["type"] == "sources"
    assert events[0]["sources"][0]["filename"] == "expenses.txt"
    assert "250 USD" in answer_text(events)
    assert events[-1]["type"] == "done"


def test_model_gets_context_history_and_question(client, docs, fake_llm):
    history = [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello"}]
    events = ask(client, "How much sick leave do I get?", history)

    assert answer_text(events) == "Ten days."
    system, *rest = fake_llm.seen
    assert "10 days of paid sick leave" in system.content
    assert "leave.md" in system.content
    assert [(m.type, m.content) for m in rest] == [
        ("human", "Hi"),
        ("ai", "Hello"),
        ("human", "How much sick leave do I get?"),
    ]


def test_answer_and_tokens_are_logged(client, docs, fake_llm, db):
    done = ask(client, "How much sick leave?")[-1]

    entry = db.get(QueryLog, done["log_id"])
    assert (entry.status, entry.answer, entry.model) == ("ok", "Ten days.", "gpt-test")
    assert (entry.prompt_tokens, entry.completion_tokens) == (120, 5)
    assert entry.sources


def test_failure_mid_answer_keeps_the_partial_text(client, docs, fake_llm, db):
    fake_llm.fail_after = 1
    events = ask(client, "How much sick leave?")

    assert events[-1]["type"] == "error"
    assert "model went away" in events[-1]["message"]
    entry = db.get(QueryLog, events[-1]["log_id"])
    assert (entry.status, entry.answer) == ("error", "Ten ")


def read_until(event_type: str) -> None:
    """Consume the stream up to an event, then disconnect like a closed tab."""

    async def run():
        stream = stream_answer(ChatRequest(question="How much sick leave?"))
        async for event in stream:
            if event["type"] == event_type:
                break
        await stream.aclose()

    asyncio.run(run())


def test_stopping_early_is_logged_as_cancelled(client, docs, fake_llm, db):
    read_until("token")
    entry = db.query(QueryLog).one()
    assert (entry.status, entry.answer) == ("cancelled", "Ten ")


def test_disconnect_after_the_answer_still_counts_as_ok(client, docs, fake_llm, db):
    read_until("done")
    assert db.query(QueryLog).one().status == "ok"


def test_feedback_can_be_set_and_cleared(client, docs, db):
    log_id = ask(client, "sick leave")[-1]["log_id"]

    for sent, stored in [(1, 1), (-1, -1), (0, None)]:
        assert client.post(f"/api/chat/{log_id}/feedback", json={"rating": sent}).status_code == 204
        db.expire_all()
        assert db.get(QueryLog, log_id).rating == stored

    assert client.post(f"/api/chat/{log_id}/feedback", json={"rating": 5}).status_code == 422
    assert client.post("/api/chat/999/feedback", json={"rating": 1}).status_code == 404


def test_empty_question_is_rejected(client):
    assert client.post("/api/chat", json={"question": ""}).status_code == 422


def test_text_from_anthropic_style_blocks():
    assert _text([{"type": "text", "text": "a"}, {"type": "tool_use"}, {"type": "text", "text": "b"}]) == "ab"
