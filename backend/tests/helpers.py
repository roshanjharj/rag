import json

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult

LEAVE_POLICY = (
    "Employees get 24 days of paid annual leave per calendar year. "
    "Employees can take up to 10 days of paid sick leave a year."
)
EXPENSES = "Hotel bookings must stay under 180 USD per night in most cities, or 250 USD per night in London."


class FakeChat(BaseChatModel):
    """Streams a fixed reply and remembers the messages it was sent."""

    reply: list[str] = ["Ten ", "days."]
    fail_after: int | None = None
    seen: list = []

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=AIMessage("".join(self.reply)))])

    def _stream(self, messages, stop=None, run_manager=None, **kwargs):
        self.seen = messages
        for i, word in enumerate(self.reply):
            if self.fail_after == i:
                raise RuntimeError("model went away")
            yield ChatGenerationChunk(message=AIMessageChunk(content=word))
        usage = {"input_tokens": 120, "output_tokens": 5, "total_tokens": 125}
        yield ChatGenerationChunk(message=AIMessageChunk(content="", usage_metadata=usage))


def upload(client, *files: tuple[str, str | bytes]):
    return client.post("/api/documents", files=[("files", f) for f in files])


def ask(client, question: str, history=()) -> list[dict]:
    res = client.post("/api/chat", json={"question": question, "history": list(history)})
    assert res.status_code == 200
    return [json.loads(line[6:]) for line in res.text.splitlines() if line.startswith("data: ")]


def answer_text(events: list[dict]) -> str:
    return "".join(e["text"] for e in events if e["type"] == "token")
