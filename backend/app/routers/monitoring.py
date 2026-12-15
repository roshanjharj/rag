from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Integer, case, cast, func
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import QueryLog
from app.schemas import QueryLogOut

router = APIRouter(prefix="/api/monitoring", tags=["monitoring"])


@router.get("/summary")
def summary(days: int = Query(7, ge=1, le=90), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    q = db.query(QueryLog).filter(QueryLog.created_at >= since)

    is_error = cast(QueryLog.status == "error", Integer)
    totals = q.with_entities(
        func.count(QueryLog.id),
        func.sum(is_error),
        func.avg(QueryLog.latency_ms),
        func.percentile_cont(0.95).within_group(QueryLog.latency_ms),
        func.avg(QueryLog.retrieval_ms),
        func.sum(QueryLog.prompt_tokens),
        func.sum(QueryLog.completion_tokens),
        func.sum(case((QueryLog.rating == 1, 1), else_=0)),
        func.sum(case((QueryLog.rating == -1, 1), else_=0)),
    ).one()
    count, errors, avg_ms, p95_ms, avg_retrieval, tok_in, tok_out, up, down = totals

    day = func.date_trunc("day", QueryLog.created_at).label("day")
    rows = (
        q.with_entities(day, func.count(QueryLog.id), func.sum(is_error), func.avg(QueryLog.latency_ms))
        .group_by(day)
        .all()
    )
    by_day = {r[0].date(): r for r in rows}

    # Fill the gaps so the chart has one point per day even when nothing happened.
    series = []
    today = date.today()
    for i in range(days - 1, -1, -1):
        d = today - timedelta(days=i)
        r = by_day.get(d)
        series.append(
            {
                "day": d.isoformat(),
                "queries": r[1] if r else 0,
                "errors": int(r[2] or 0) if r else 0,
                "avg_latency_ms": round(r[3]) if r and r[3] else None,
            }
        )

    models = (
        q.with_entities(
            QueryLog.provider,
            QueryLog.model,
            func.count(QueryLog.id),
            func.avg(QueryLog.latency_ms),
            func.sum(func.coalesce(QueryLog.prompt_tokens, 0) + func.coalesce(QueryLog.completion_tokens, 0)),
        )
        .group_by(QueryLog.provider, QueryLog.model)
        .order_by(func.count(QueryLog.id).desc())
        .all()
    )

    return {
        "days": days,
        "queries": count,
        "errors": int(errors or 0),
        "error_rate": round((errors or 0) / count, 4) if count else 0,
        "avg_latency_ms": round(avg_ms) if avg_ms else None,
        "p95_latency_ms": round(p95_ms) if p95_ms else None,
        "avg_retrieval_ms": round(avg_retrieval) if avg_retrieval else None,
        "prompt_tokens": int(tok_in or 0),
        "completion_tokens": int(tok_out or 0),
        "thumbs_up": int(up or 0),
        "thumbs_down": int(down or 0),
        "series": series,
        "models": [
            {
                "provider": m[0],
                "model": m[1],
                "queries": m[2],
                "avg_latency_ms": round(m[3]) if m[3] else None,
                "tokens": int(m[4] or 0),
            }
            for m in models
        ],
    }


@router.get("/logs", response_model=list[QueryLogOut])
def logs(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    status: str | None = None,
    db: Session = Depends(get_db),
):
    q = db.query(QueryLog)
    if status:
        q = q.filter(QueryLog.status == status)
    return q.order_by(QueryLog.created_at.desc()).offset(offset).limit(limit).all()
