import asyncio
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.crypto import encrypt, mask
from app.db import get_db
from app.models import ProviderCredential
from app.rag import providers
from app.schemas import AIConfigIn, AIConfigOut, ProviderIn, ProviderOut, TestResult

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=AIConfigOut)
def read_config(db: Session = Depends(get_db)):
    return providers.get_ai_config(db)


@router.put("", response_model=AIConfigOut)
def update_config(body: AIConfigIn, db: Session = Depends(get_db)):
    if body.chunk_overlap >= body.chunk_size:
        raise HTTPException(422, "Chunk overlap has to be smaller than the chunk size.")

    cfg = providers.get_ai_config(db)
    for field, value in body.model_dump().items():
        setattr(cfg, field, value)
    db.commit()
    return cfg


@router.get("/providers", response_model=list[ProviderOut])
def list_providers(db: Session = Depends(get_db)):
    saved = {row.provider: row for row in db.query(ProviderCredential).all()}
    decrypted = providers.load_credentials(db)

    out = []
    for name, info in providers.PROVIDERS.items():
        row = saved.get(name)
        key = decrypted.get(name, providers.Credential()).api_key
        out.append(
            ProviderOut(
                provider=name,
                label=info.label,
                needs_key=info.needs_key,
                has_key=bool(key),
                key_preview=mask(key),
                base_url=row.base_url if row else None,
                api_version=row.api_version if row else None,
                chat_models=list(info.chat_models),
                embedding_models=list(info.embedding_models),
            )
        )
    return out


@router.put("/providers/{name}", response_model=ProviderOut)
def update_provider(name: str, body: ProviderIn, db: Session = Depends(get_db)):
    if name not in providers.PROVIDERS or name == "demo":
        raise HTTPException(404, "Unknown provider")

    row = db.get(ProviderCredential, name) or ProviderCredential(provider=name)
    if body.api_key is not None:
        row.api_key = encrypt(body.api_key.strip()) if body.api_key.strip() else None
    row.base_url = (body.base_url or "").strip() or None
    row.api_version = (body.api_version or "").strip() or None
    db.add(row)
    db.commit()

    return next(p for p in list_providers(db) if p.provider == name)


@router.post("/test", response_model=TestResult)
async def test_connection(db: Session = Depends(get_db)):
    """Sends one tiny prompt and one embedding with whatever is currently saved."""
    cfg = providers.get_ai_config(db)
    creds = providers.load_credentials(db)
    result = TestResult(chat_ok=False, embedding_ok=False)

    t0 = time.perf_counter()
    try:
        if cfg.chat_provider == "demo":
            result.chat_reply = "pong (demo mode, no model called)"
        else:
            llm = providers.build_chat_model(cfg, creds)
            reply = await llm.ainvoke("Reply with the single word: pong")
            result.chat_reply = str(reply.content)[:200]
        result.chat_ok = True
        result.chat_ms = int((time.perf_counter() - t0) * 1000)
    except Exception as exc:
        result.chat_error = str(exc)[:400]

    t0 = time.perf_counter()
    try:
        emb = providers.build_embeddings(cfg, creds)
        vector = await asyncio.to_thread(emb.embed_query, "ping")
        result.embedding_ok = True
        result.embedding_dims = len(vector)
        result.embedding_ms = int((time.perf_counter() - t0) * 1000)
    except Exception as exc:
        result.embedding_error = str(exc)[:400]

    return result
