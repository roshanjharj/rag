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


@router.post("", response_model=list[DocumentOut], status_code=201)
async def upload(files: list[UploadFile], tasks: BackgroundTasks, db: Session = Depends(get_db)):
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    limit = settings.max_upload_mb * 1024 * 1024

    created = []
    for f in files:
        name = Path(f.filename or "upload").name
        ext = Path(name).suffix.lower()
        if ext not in SUPPORTED:
            raise HTTPException(415, f"{name}: only {', '.join(sorted(SUPPORTED))} files are supported")

        target = upload_dir / f"{uuid.uuid4().hex}{ext}"
        size = 0
        with target.open("wb") as out:
            while chunk := await f.read(1024 * 1024):
                size += len(chunk)
                if size > limit:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise HTTPException(413, f"{name} is bigger than {settings.max_upload_mb} MB")
                out.write(chunk)

        doc = Document(filename=name, stored_path=str(target), size_bytes=size)
        db.add(doc)
        db.commit()
        created.append(doc)
        tasks.add_task(index_document, doc.id)

    return created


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
