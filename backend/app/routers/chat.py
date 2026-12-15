import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import QueryLog
from app.rag.chain import stream_answer
from app.schemas import ChatRequest, Feedback

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("")
async def chat(req: ChatRequest):
    async def events():
        async for event in stream_answer(req):
            yield f"data: {json.dumps(event)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        # X-Accel-Buffering stops nginx from holding the stream back.
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{log_id}/feedback", status_code=204)
def feedback(log_id: int, body: Feedback, db: Session = Depends(get_db)):
    entry = db.get(QueryLog, log_id)
    if entry is None:
        raise HTTPException(404, "Unknown message")
    entry.rating = body.rating or None
    db.commit()
