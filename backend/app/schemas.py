from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ChatProvider = Literal["openai", "anthropic", "azure_openai", "ollama", "demo"]
EmbeddingProvider = Literal["openai", "azure_openai", "ollama", "demo"]


class AIConfigOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    chat_provider: str
    chat_model: str
    temperature: float
    max_tokens: int
    embedding_provider: str
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    system_prompt: str
    updated_at: datetime


class AIConfigIn(BaseModel):
    chat_provider: ChatProvider
    chat_model: str = Field(min_length=1, max_length=128)
    temperature: float = Field(ge=0, le=2)
    max_tokens: int = Field(ge=16, le=16000)
    embedding_provider: EmbeddingProvider
    embedding_model: str = Field(min_length=1, max_length=128)
    chunk_size: int = Field(ge=200, le=8000)
    chunk_overlap: int = Field(ge=0, le=2000)
    top_k: int = Field(ge=1, le=20)
    system_prompt: str = Field(min_length=1, max_length=8000)


class ProviderOut(BaseModel):
    provider: str
    label: str
    needs_key: bool
    has_key: bool
    key_preview: str | None
    base_url: str | None
    api_version: str | None
    chat_models: list[str]
    embedding_models: list[str]


class ProviderIn(BaseModel):
    # None = leave the stored key alone, "" = remove it
    api_key: str | None = None
    base_url: str | None = None
    api_version: str | None = None


class TestResult(BaseModel):
    chat_ok: bool
    chat_ms: int | None = None
    chat_reply: str | None = None
    chat_error: str | None = None
    embedding_ok: bool
    embedding_ms: int | None = None
    embedding_dims: int | None = None
    embedding_error: str | None = None


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    size_bytes: int
    status: str
    error: str | None
    chunk_count: int
    collection: str | None
    created_at: datetime


class DocumentList(BaseModel):
    items: list[DocumentOut]
    active_collection: str
    stale_count: int  # docs indexed with a different embedding model


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


class Feedback(BaseModel):
    rating: Literal[1, -1, 0]


class QueryLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    question: str
    answer: str | None
    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    retrieval_ms: int | None
    latency_ms: int | None
    status: str
    error: str | None
    sources: list | None
    rating: int | None
