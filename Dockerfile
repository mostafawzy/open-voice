# syntax=docker/dockerfile:1

FROM python:3.12-slim AS builder

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./
COPY src ./src

RUN uv venv /app/.venv \
    && uv pip install --python /app/.venv/bin/python --no-cache .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    OPEN_VOICE_DB_PATH="/app/data/open_voice.db" \
    OPEN_VOICE_CHECKPOINT_PATH="/app/data/checkpoints.db" \
    OPEN_VOICE_DIST_DIR="/app/dist"

WORKDIR /app

RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app

COPY --from=builder /app/.venv /app/.venv
COPY --chown=appuser:appuser src ./src
COPY --chown=appuser:appuser dist ./dist
COPY --chown=appuser:appuser scripts ./scripts

USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/health')" || exit 1

CMD ["uvicorn", "open_voice.api.app:app", "--host", "0.0.0.0", "--port", "8000"]
