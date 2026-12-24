from pathlib import Path

import docx
import pytest

from app.config import get_settings
from app.rag.ingest import read_pages
from tests.helpers import EXPENSES, LEAVE_POLICY, answer_text, ask, upload


def stored_files():
    folder = Path(get_settings().upload_dir)
    return set(folder.iterdir()) if folder.exists() else set()


def test_upload_is_indexed(client, chroma):
    res = upload(client, ("leave.md", LEAVE_POLICY), ("expenses.txt", EXPENSES))
    assert res.status_code == 201

    listing = client.get("/api/documents").json()
    assert {d["filename"]: d["status"] for d in listing["items"]} == {"leave.md": "ready", "expenses.txt": "ready"}
    assert listing["stale_count"] == 0
    assert chroma.get_collection(listing["active_collection"]).count() == 2


def test_empty_file_is_marked_failed(client):
    upload(client, ("empty.txt", "   "))
    doc = client.get("/api/documents").json()["items"][0]
    assert doc["status"] == "failed"
    assert "No text found" in doc["error"]


@pytest.mark.parametrize(
    ("bad_file", "status"),
    [(("run.exe", "nope"), 415), (("huge.txt", b"x" * (1024 * 1024 + 1)), 413)],
)
def test_one_bad_file_rejects_the_whole_batch(client, bad_file, status):
    before = stored_files()

    res = upload(client, ("leave.md", LEAVE_POLICY), bad_file)

    assert res.status_code == status
    assert bad_file[0] in res.json()["detail"]
    assert client.get("/api/documents").json()["items"] == []
    assert stored_files() == before


def test_path_in_filename_is_dropped(client):
    res = upload(client, ("../../etc/notes.txt", LEAVE_POLICY))
    assert res.json()[0]["filename"] == "notes.txt"


def test_delete_removes_file_chunks_and_answers(client, chroma):
    before = stored_files()
    doc_id = upload(client, ("leave.md", LEAVE_POLICY)).json()[0]["id"]
    collection = client.get("/api/documents").json()["active_collection"]

    assert client.delete(f"/api/documents/{doc_id}").status_code == 204

    assert client.get("/api/documents").json()["items"] == []
    assert chroma.get_collection(collection).count() == 0
    assert stored_files() == before
    assert "couldn't find anything" in answer_text(ask(client, "How much sick leave?"))


def test_delete_unknown_document(client):
    assert client.delete("/api/documents/999").status_code == 404


def test_changing_embedding_model_needs_reindex(client, chroma):
    upload(client, ("leave.md", LEAVE_POLICY))
    old = client.get("/api/documents").json()["active_collection"]

    cfg = client.get("/api/settings").json() | {"embedding_model": "hashing-v2"}
    client.put("/api/settings", json=cfg)
    assert client.get("/api/documents").json()["stale_count"] == 1

    assert client.post("/api/documents/reindex").status_code == 202
    listing = client.get("/api/documents").json()
    assert listing["stale_count"] == 0
    assert listing["active_collection"] != old
    assert chroma.get_collection(old).count() == 0


def test_reindex_with_bigger_chunks_leaves_no_leftovers(client, chroma):
    cfg = client.get("/api/settings").json()
    client.put("/api/settings", json=cfg | {"chunk_size": 200, "chunk_overlap": 0})
    upload(client, ("long.txt", LEAVE_POLICY * 10))
    small = client.get("/api/documents").json()["items"][0]["chunk_count"]

    client.put("/api/settings", json=cfg | {"chunk_size": 1000, "chunk_overlap": 0})
    client.post("/api/documents/reindex")

    listing = client.get("/api/documents").json()
    big = listing["items"][0]["chunk_count"]
    assert big < small
    assert chroma.get_collection(listing["active_collection"]).count() == big


def make_pdf(path: Path, pages: list[str]) -> Path:
    """Just enough PDF for pypdf to extract one line of text per page."""
    kids = " ".join(f"{4 + i * 2} 0 R" for i in range(len(pages)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count {len(pages)} >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, line in enumerate(pages):
        stream = f"BT /F1 12 Tf 50 750 Td ({line}) Tj ET"
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + i * 2} 0 R "
            "/Resources << /Font << /F1 3 0 R >> >> >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")

    out, offsets = b"%PDF-1.4\n", []
    for n, obj in enumerate(objects, 1):
        offsets.append(len(out))
        out += f"{n} 0 obj\n{obj}\nendobj\n".encode()
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offsets)
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    path.write_bytes(out)
    return path


def test_pdf_pages_are_numbered_from_one(tmp_path):
    pages = read_pages(make_pdf(tmp_path / "a.pdf", ["first page", "second page"]))
    assert [(t.strip(), n) for t, n in pages] == [("first page", 1), ("second page", 2)]


def test_pdf_page_number_reaches_the_sources(client, tmp_path):
    pdf = make_pdf(tmp_path / "handbook.pdf", ["Laptops need disk encryption.", "Report phishing emails quickly."])
    upload(client, ("handbook.pdf", pdf.read_bytes()))

    sources = ask(client, "How do I report phishing emails?")[0]["sources"]
    assert (sources[0]["filename"], sources[0]["page"]) == ("handbook.pdf", 2)


def test_docx_text(tmp_path):
    d = docx.Document()
    d.add_paragraph("Hello from Word")
    d.save(str(tmp_path / "a.docx"))
    assert read_pages(tmp_path / "a.docx") == [("Hello from Word", None)]
