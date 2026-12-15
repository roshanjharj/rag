from dataclasses import dataclass

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.crypto import decrypt
from app.models import AIConfig, ProviderCredential


@dataclass(frozen=True)
class ProviderInfo:
    label: str
    needs_key: bool
    chat_models: tuple[str, ...] = ()
    embedding_models: tuple[str, ...] = ()


# The model lists are only suggestions for the dropdowns. Any model name the
# provider accepts can be typed in. For Azure the "model" is your deployment name.
PROVIDERS: dict[str, ProviderInfo] = {
    "openai": ProviderInfo(
        "OpenAI",
        needs_key=True,
        chat_models=("gpt-4.1-mini", "gpt-4.1", "gpt-4o-mini", "gpt-4o"),
        embedding_models=("text-embedding-3-small", "text-embedding-3-large"),
    ),
    "anthropic": ProviderInfo(
        "Anthropic",
        needs_key=True,
        chat_models=("claude-sonnet-5-5", "claude-haiku-5-5", "claude-opus-5-5"),
    ),
    "azure_openai": ProviderInfo("Azure OpenAI", needs_key=True),
    "ollama": ProviderInfo(
        "Ollama (local)",
        needs_key=False,
        chat_models=("llama3.1", "qwen2.5", "mistral"),
        embedding_models=("nomic-embed-text", "mxbai-embed-large"),
    ),
    "demo": ProviderInfo(
        "Offline demo",
        needs_key=False,
        chat_models=("extractive",),
        embedding_models=("hashing-384",),
    ),
}


@dataclass(frozen=True)
class Credential:
    api_key: str | None = None
    base_url: str | None = None
    api_version: str | None = None


class ProviderError(Exception):
    pass


def get_ai_config(db: Session) -> AIConfig:
    cfg = db.get(AIConfig, 1)
    if cfg is None:
        cfg = AIConfig(id=1)
        db.add(cfg)
        db.commit()
    return cfg


def load_credentials(db: Session) -> dict[str, Credential]:
    creds = {}
    for row in db.query(ProviderCredential).all():
        creds[row.provider] = Credential(
            api_key=decrypt(row.api_key),
            base_url=row.base_url or None,
            api_version=row.api_version or None,
        )
    return creds


def _azure_parts(cred: Credential) -> dict:
    if not cred.base_url:
        raise ProviderError("Azure OpenAI needs an endpoint URL (Settings → Providers).")
    return {
        "azure_endpoint": cred.base_url,
        "api_key": cred.api_key,
        "api_version": cred.api_version or "2024-10-21",
    }


def build_chat_model(cfg: AIConfig, creds: dict[str, Credential]) -> BaseChatModel:
    provider = cfg.chat_provider
    cred = creds.get(provider, Credential())

    # Imports are inside the branches so a broken/missing provider package
    # only affects that provider.
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=cfg.chat_model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            api_key=cred.api_key,  # None falls back to OPENAI_API_KEY
            base_url=cred.base_url,
            stream_usage=True,
        )

    if provider == "anthropic":
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=cfg.chat_model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            api_key=cred.api_key,
        )

    if provider == "azure_openai":
        from langchain_openai import AzureChatOpenAI

        return AzureChatOpenAI(
            azure_deployment=cfg.chat_model,
            temperature=cfg.temperature,
            max_tokens=cfg.max_tokens,
            stream_usage=True,
            **_azure_parts(cred),
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=cfg.chat_model,
            temperature=cfg.temperature,
            num_predict=cfg.max_tokens,
            base_url=cred.base_url or get_settings().ollama_base_url,
        )

    raise ProviderError(f"'{provider}' can't be used as a chat model here.")


def build_embeddings(cfg: AIConfig, creds: dict[str, Credential]) -> Embeddings:
    provider = cfg.embedding_provider
    cred = creds.get(provider, Credential())

    if provider == "demo":
        from app.rag.demo import HashingEmbeddings

        return HashingEmbeddings()

    if provider == "openai":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(model=cfg.embedding_model, api_key=cred.api_key, base_url=cred.base_url)

    if provider == "azure_openai":
        from langchain_openai import AzureOpenAIEmbeddings

        return AzureOpenAIEmbeddings(azure_deployment=cfg.embedding_model, **_azure_parts(cred))

    if provider == "ollama":
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(
            model=cfg.embedding_model,
            base_url=cred.base_url or get_settings().ollama_base_url,
        )

    raise ProviderError(f"'{provider}' doesn't provide embeddings.")
