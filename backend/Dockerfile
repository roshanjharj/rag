FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

COPY requirements.txt .
RUN pip install -r requirements.txt


# Used by docker-compose.test.yml
FROM base AS test
COPY requirements-dev.txt .
RUN pip install -r requirements-dev.txt
COPY . .
CMD ["pytest", "--cov"]


FROM base AS runtime
COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

RUN useradd --create-home kestrel && mkdir -p /data/uploads && chown -R kestrel /data
USER kestrel

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
