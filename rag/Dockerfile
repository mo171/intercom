# One image, two services (docker-compose.yml): SERVE=answer and SERVE=ingest.

FROM python:3.12-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /srv
COPY pyproject.toml uv.lock ./
# docker-compose.phoenix.yml asks for the recording libraries; the normal image has none
ARG GROUPS_TO_ADD=""
RUN uv sync --locked --no-default-groups $GROUPS_TO_ADD --no-install-project

FROM python:3.12-slim-bookworm
# Nobody needs admin rights in here, least of all a file reader
RUN useradd --system --uid 10001 --no-create-home rag
WORKDIR /srv
COPY --from=build /srv/.venv .venv
COPY pyproject.toml ./
COPY app app
COPY prompts prompts
RUN python -m compileall -q app
ENV PATH=/srv/.venv/bin:$PATH PYTHONUNBUFFERED=1 LOG_FORMAT=json PORT=8000
USER rag
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=40s --retries=3 \
  CMD ["python", "-c", "import os,urllib.request as r; r.urlopen(f\"http://127.0.0.1:{os.environ['PORT']}/health\", timeout=3)"]
# exec: signals reach uvicorn, so a stop lets running answers finish
CMD ["sh", "-c", "exec uvicorn app.api.main:app --host 0.0.0.0 --port $PORT --timeout-graceful-shutdown 30"]
