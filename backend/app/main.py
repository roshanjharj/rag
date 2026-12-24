import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import SessionLocal, get_db
from app.migrate import run_migrations
from app.rag.providers import get_ai_config
from app.rag.vectorstore import chroma_client
from app.routers import chat, documents, monitoring, settings

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("kestrel")


def init_db(retries: int = 10) -> None:
    # Postgres can take a few seconds on first boot even after the healthcheck passes.
    for attempt in range(1, retries + 1):
        try:
            run_migrations()
            break
        except OperationalError:
            if attempt == retries:
                raise
            log.info("Database not ready, retrying (%d/%d)", attempt, retries)
            time.sleep(2)

    with SessionLocal() as db:
        get_ai_config(db)  # creates the default row


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Kestrel", version="0.4.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router)
app.include_router(documents.router)
app.include_router(settings.router)
app.include_router(monitoring.router)


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    status = {"database": "ok", "vector_store": "ok"}
    try:
        db.execute(text("select 1"))
    except Exception:
        status["database"] = "down"
    try:
        chroma_client().heartbeat()
    except Exception:
        status["vector_store"] = "down"

    if status["database"] == "down":
        return status | {"chat": "unknown", "embeddings": "unknown"}

    cfg = get_ai_config(db)
    status["chat"] = f"{cfg.chat_provider}/{cfg.chat_model}"
    status["embeddings"] = f"{cfg.embedding_provider}/{cfg.embedding_model}"
    return status
