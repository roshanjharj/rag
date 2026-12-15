from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, Integer, SmallInteger, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


DEFAULT_SYSTEM_PROMPT = (
    "You answer questions using the documents the user has uploaded. "
    "Use only the context below. If the answer isn't in the context, say you don't know "
    "rather than guessing. Keep answers short and mention which document you used."
)


class AIConfig(Base):
    """There is only ever one row (id=1). Edited from the Settings page."""

    __tablename__ = "ai_config"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)

    chat_provider: Mapped[str] = mapped_column(String(32), default="demo")
    chat_model: Mapped[str] = mapped_column(String(128), default="extractive")
    temperature: Mapped[float] = mapped_column(Float, default=0.2)
    max_tokens: Mapped[int] = mapped_column(Integer, default=800)

    embedding_provider: Mapped[str] = mapped_column(String(32), default="demo")
    embedding_model: Mapped[str] = mapped_column(String(128), default="hashing-384")

    chunk_size: Mapped[int] = mapped_column(Integer, default=1000)
    chunk_overlap: Mapped[int] = mapped_column(Integer, default=150)
    top_k: Mapped[int] = mapped_column(Integer, default=4)

    system_prompt: Mapped[str] = mapped_column(Text, default=DEFAULT_SYSTEM_PROMPT)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ProviderCredential(Base):
    __tablename__ = "provider_credentials"

    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    api_key: Mapped[str | None] = mapped_column(Text)  # encrypted, see crypto.py
    base_url: Mapped[str | None] = mapped_column(String(512))
    api_version: Mapped[str | None] = mapped_column(String(32))  # Azure only
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(Integer)

    # processing -> ready | failed
    status: Mapped[str] = mapped_column(String(16), default="processing")
    error: Mapped[str | None] = mapped_column(Text)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)
    # Which Chroma collection the chunks went into. Changes when the embedding model changes.
    collection: Mapped[str | None] = mapped_column(String(128))

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class QueryLog(Base):
    __tablename__ = "query_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)

    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str | None] = mapped_column(Text)

    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(128))

    prompt_tokens: Mapped[int | None] = mapped_column(Integer)
    completion_tokens: Mapped[int | None] = mapped_column(Integer)
    retrieval_ms: Mapped[int | None] = mapped_column(Integer)
    latency_ms: Mapped[int | None] = mapped_column(Integer)

    status: Mapped[str] = mapped_column(String(16), default="ok")  # ok | error
    error: Mapped[str | None] = mapped_column(Text)
    sources: Mapped[list | None] = mapped_column(JSON)

    rating: Mapped[int | None] = mapped_column(SmallInteger)  # 1 / -1 from the thumbs buttons
