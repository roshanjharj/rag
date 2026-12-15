import logging
import re
from functools import lru_cache

import chromadb
from langchain_chroma import Chroma

from app.config import get_settings
from app.models import AIConfig, Document
from app.rag.providers import Credential, build_embeddings

log = logging.getLogger(__name__)


@lru_cache
def chroma_client():
    s = get_settings()
    return chromadb.HttpClient(host=s.chroma_host, port=s.chroma_port)


def collection_name(cfg: AIConfig) -> str:
    # Vectors from different embedding models can't share a collection, so each
    # provider/model pair gets its own. Switching models means re-indexing.
    slug = re.sub(r"[^a-z0-9]+", "-", f"{cfg.embedding_provider}-{cfg.embedding_model}".lower())
    return f"kestrel-{slug}"[:60].strip("-")


def get_store(cfg: AIConfig, creds: dict[str, Credential]) -> Chroma:
    return Chroma(
        client=chroma_client(),
        collection_name=collection_name(cfg),
        embedding_function=build_embeddings(cfg, creds),
    )


def chunk_ids(doc_id: int, count: int) -> list[str]:
    return [f"doc{doc_id}-{i}" for i in range(count)]


def remove_chunks(doc: Document) -> None:
    if not doc.collection or not doc.chunk_count:
        return
    try:
        col = chroma_client().get_collection(doc.collection)
        col.delete(ids=chunk_ids(doc.id, doc.chunk_count))
    except Exception:
        # Collection already gone or Chroma unreachable. Not worth failing a delete over.
        log.warning("Could not remove chunks for document %s from %s", doc.id, doc.collection, exc_info=True)
