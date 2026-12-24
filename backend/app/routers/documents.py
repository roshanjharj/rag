import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import Document
from app.rag.ingest import SUPPORTED, index_document
from app.rag.providers import get_ai_config
from app.rag.vectorstore import collection_name, remove_chunks
from app.schemas import DocumentList, DocumentOut

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.get("", response_model=DocumentList)
def list_documents(db: Session = Depends(get_db)):
    docs = db.query(Document).order_by(Document.created_at.desc()).all()
    active = collection_name(get_ai_config(db))
    stale = sum(1 for d in docs if d.status == "ready" and d.collection != active)
    return DocumentList(items=docs, active_collection=active, stale_count=stale)


async def _save_upload(f: UploadFile, name: str, target: Path) -> int:
    settings = get_settings()
    limit = settings.max_upload_mb * 1024 * 1024
    size = 0
    with target.open("wb") as out:
        while chunk := await f.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise HTTPException(413, f"{name} is bigger than {settings.max_upload_mb} MB")
            out.write(chunk)
    return size


@router.post("", response_model=list[DocumentOut], status_code=201)
async def upload(files: list[UploadFile], tasks: BackgroundTasks, db: Session = Depends(get_db)):
    names = [Path(f.filename or "upload").name for f in files]
    for name in names:
        if Path(name).suffix.lower() not in SUPPORTED:
            raise HTTPException(415, f"{name}: only {', '.join(sorted(SUPPORTED))} files are supported")

    upload_dir = Path(get_settings().upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)

    # All or nothing: background tasks don't run when the request fails, so a
    # half-accepted batch would leave documents stuck in "processing".
    paths: list[Path] = []
    docs: list[Document] = []
    try:
        for f, name in zip(files, names, strict=True):
            target = upload_dir / f"{uuid.uuid4().hex}{Path(name).suffix.lower()}"
            paths.append(target)
            size = await _save_upload(f, name, target)
            docs.append(Document(filename=name, stored_path=str(target), size_bytes=size))
        db.add_all(docs)
        db.commit()
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
        raise

    for doc in docs:
        tasks.add_task(index_document, doc.id)
    return docs


@router.delete("/{doc_id}", status_code=204)
def delete_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if doc is None:
        raise HTTPException(404, "Document not found")

    remove_chunks(doc)
    Path(doc.stored_path).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()


def _reindex_all(ids: list[int]) -> None:
    for doc_id in ids:
        index_document(doc_id)


@router.post("/reindex", status_code=202)
def reindex(tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Re-embeds every document with the current embedding settings."""
    docs = db.query(Document).all()
    for d in docs:
        d.status = "processing"
    db.commit()

    tasks.add_task(_reindex_all, [d.id for d in docs])
    return {"queued": len(docs)}
