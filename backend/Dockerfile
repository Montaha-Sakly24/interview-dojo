# Interview Dojo API. Two stages: dependencies are installed with uv in a builder,
# the runtime image only gets the virtualenv and the code, and runs as a non-root user.
FROM python:3.12-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never

# Dependencies first: this layer stays cached until uv.lock changes.
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev


FROM python:3.12-slim

RUN useradd --create-home --uid 1000 dojo
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1

COPY --from=builder --chown=dojo:dojo /app/.venv ./.venv
COPY --from=builder --chown=dojo:dojo /app/src ./src
COPY --chown=dojo:dojo alembic.ini ./
COPY --chown=dojo:dojo alembic ./alembic
COPY --chown=dojo:dojo docker-entrypoint.sh ./

USER dojo
# The Whisper model is downloaded here on the first voice answer (a volume keeps it).
RUN mkdir -p /home/dojo/.cache/huggingface

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=5 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health', timeout=4)"

ENTRYPOINT ["sh", "docker-entrypoint.sh"]
CMD ["uvicorn", "dojo.main:app", "--host", "0.0.0.0", "--port", "8000"]
