import logging
from pathlib import Path

from langchain_core.documents import Document as Chunk
from langchain_text_splitters import RecursiveCharacterTextSplitter

from app.db import SessionLocal
from app.models import Document
from app.rag.providers import get_ai_config, load_credentials
from app.rag.vectorstore import chunk_ids, collection_name, get_store, remove_chunks

log = logging.getLogger(__name__)

SUPPORTED = {".pdf", ".txt", ".md", ".docx"}
BATCH = 64


def read_pages(path: Path) -> list[tuple[str, int | None]]:
    """Returns (text, page_number) pairs. Page is None for formats without pages."""
    ext = path.suffix.lower()

    if ext == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(path)
        return [(page.extract_text() or "", i + 1) for i, page in enumerate(reader.pages)]

    if ext == ".docx":
        import docx

        d = docx.Document(str(path))
        return [("\n".join(p.text for p in d.paragraphs), None)]

    if ext in (".txt", ".md"):
        return [(path.read_text(encoding="utf-8", errors="replace"), None)]

    raise ValueError(f"Unsupported file type: {ext}")


def index_document(doc_id: int) -> None:
    """Runs as a background task after upload (and again on re-index)."""
    with SessionLocal() as db:
        doc = db.get(Document, doc_id)
        if doc is None:
            return

        cfg = get_ai_config(db)
        creds = load_credentials(db)

        try:
            splitter = RecursiveCharacterTextSplitter(
                chunk_size=cfg.chunk_size,
                chunk_overlap=min(cfg.chunk_overlap, cfg.chunk_size // 2),
            )
            chunks = []
            for text, page in read_pages(Path(doc.stored_path)):
                for piece in splitter.split_text(text):
                    meta = {"document_id": doc.id, "filename": doc.filename}
                    if page:
                        meta["page"] = page
                    chunks.append(Chunk(page_content=piece, metadata=meta))

            if not chunks:
                raise ValueError("No text found in this file. Scanned PDFs need OCR first.")

            store = get_store(cfg, creds)
            remove_chunks(doc)  # clears the previous copy when re-indexing

            ids = chunk_ids(doc.id, len(chunks))
            for start in range(0, len(chunks), BATCH):
                store.add_documents(chunks[start : start + BATCH], ids=ids[start : start + BATCH])

            doc.status = "ready"
            doc.error = None
            doc.chunk_count = len(chunks)
            doc.collection = collection_name(cfg)
            log.info("Indexed %s: %d chunks", doc.filename, len(chunks))
        except Exception as exc:
            log.exception("Indexing failed for %s", doc.filename)
            doc.status = "failed"
            doc.error = str(exc)[:500]

        db.commit()
