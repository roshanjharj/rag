import asyncio
import logging
import time
from dataclasses import asdict, dataclass

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.db import SessionLocal
from app.models import AIConfig, QueryLog
from app.rag import demo
from app.rag.providers import Credential, build_chat_model, get_ai_config, load_credentials
from app.rag.vectorstore import get_store
from app.schemas import ChatRequest

log = logging.getLogger(__name__)


@dataclass
class Hit:
    document_id: int
    filename: str
    page: int | None
    text: str
    score: float


def retrieve(question: str, cfg: AIConfig, creds: dict[str, Credential]) -> list[Hit]:
    store = get_store(cfg, creds)
    results = store.similarity_search_with_score(question, k=cfg.top_k)

    hits = []
    for chunk, distance in results:
        meta = chunk.metadata
        hits.append(
            Hit(
                document_id=meta.get("document_id"),
                filename=meta.get("filename", "unknown"),
                page=meta.get("page"),
                text=chunk.page_content,
                # Chroma returns squared L2. For normalised vectors that maps to
                # cosine similarity as 1 - d/2. Rough, but fine for display.
                score=round(max(0.0, 1 - distance / 2), 3),
            )
        )
    return hits


def build_messages(cfg: AIConfig, hits: list[Hit], req: ChatRequest):
    if hits:
        blocks = []
        for i, h in enumerate(hits, 1):
            where = h.filename + (f", page {h.page}" if h.page else "")
            blocks.append(f"[{i}] {where}\n{h.text}")
        context = "\n\n".join(blocks)
    else:
        context = "(nothing relevant was found in the documents)"

    messages = [SystemMessage(f"{cfg.system_prompt}\n\nContext:\n{context}")]
    for turn in req.history[-10:]:
        cls = HumanMessage if turn.role == "user" else AIMessage
        messages.append(cls(turn.content))
    messages.append(HumanMessage(req.question))
    return messages


def _text(content) -> str:
    # OpenAI streams plain strings, Anthropic streams a list of content blocks.
    if isinstance(content, str):
        return content
    return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type") == "text")


def _save(entry: QueryLog) -> int:
    with SessionLocal() as db:
        db.add(entry)
        db.commit()
        return entry.id


def _source_payload(hits: list[Hit]) -> list[dict]:
    out = []
    for h in hits:
        d = asdict(h)
        d["text"] = h.text[:600]
        out.append(d)
    return out


async def stream_answer(req: ChatRequest):
    """Yields events for the chat endpoint: sources, token..., then done or error."""
    with SessionLocal() as db:
        cfg = get_ai_config(db)
        creds = load_credentials(db)

    started = time.perf_counter()
    entry = QueryLog(question=req.question, provider=cfg.chat_provider, model=cfg.chat_model)
    parts: list[str] = []

    try:
        t0 = time.perf_counter()
        hits = await asyncio.to_thread(retrieve, req.question, cfg, creds)
        entry.retrieval_ms = int((time.perf_counter() - t0) * 1000)
        entry.sources = _source_payload(hits)
        yield {"type": "sources", "sources": entry.sources}

        if cfg.chat_provider == "demo":
            async for piece in demo.stream_text(demo.extractive_answer(req.question, hits)):
                parts.append(piece)
                yield {"type": "token", "text": piece}
        else:
            llm = build_chat_model(cfg, creds)
            final = None
            async for chunk in llm.astream(build_messages(cfg, hits, req)):
                final = chunk if final is None else final + chunk
                piece = _text(chunk.content)
                if piece:
                    parts.append(piece)
                    yield {"type": "token", "text": piece}

            usage = getattr(final, "usage_metadata", None) or {}
            entry.prompt_tokens = usage.get("input_tokens")
            entry.completion_tokens = usage.get("output_tokens")

        entry.answer = "".join(parts)
        entry.latency_ms = int((time.perf_counter() - started) * 1000)
        log_id = await asyncio.to_thread(_save, entry)

    except (asyncio.CancelledError, GeneratorExit):
        # Browser hit "stop" or went away. Still worth recording.
        entry.status = "cancelled"
        entry.answer = "".join(parts) or None
        entry.latency_ms = int((time.perf_counter() - started) * 1000)
        _save(entry)
        raise

    except Exception as exc:
        log.exception("Chat request failed")
        entry.status = "error"
        entry.error = str(exc)[:1000]
        entry.answer = "".join(parts) or None
        entry.latency_ms = int((time.perf_counter() - started) * 1000)
        log_id = await asyncio.to_thread(_save, entry)
        yield {"type": "error", "message": str(exc)[:300], "log_id": log_id}
        return

    # Outside the try: a disconnect from here on must not turn a finished
    # answer into a "cancelled" one.
    yield {
        "type": "done",
        "log_id": log_id,
        "latency_ms": entry.latency_ms,
        "prompt_tokens": entry.prompt_tokens,
        "completion_tokens": entry.completion_tokens,
    }
