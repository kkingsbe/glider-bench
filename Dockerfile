# syntax=docker/dockerfile:1
# GliderBench: Mission Control and the CLI. See compose.yaml for how it is meant to run.
# Stage 1: build the Mission Control UI (React + TypeScript + Vite). Vite writes it to
# ../src/gliderbench/mission_control/static relative to frontend/, hence the /app layout.
FROM node:24-slim AS ui
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend ./
COPY landing /app/landing
RUN npm run build

# Stage 2: the app.
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=0 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PATH=/opt/venv/bin:$PATH

# uv installs exactly what uv.lock pins; the Docker CLI starts the run_python sandbox
# containers through the host's socket.
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
COPY --from=docker:28-cli /usr/local/bin/docker /usr/local/bin/docker

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY src ./src
COPY --from=ui /app/src/gliderbench/mission_control/static ./src/gliderbench/mission_control/static
COPY examples ./examples
COPY docs/design-v2 ./docs/design-v2
RUN uv sync --frozen --no-dev --no-editable

COPY docker/entrypoint.sh /usr/local/bin/gliderbench-entrypoint
RUN chmod 0755 /usr/local/bin/gliderbench-entrypoint

# Everything a run writes lives under /data: runs, endpoint profiles and presets, private seeds.
ENV GLIDERBENCH_HOME=/data/home \
    GLIDERBENCH_EVALUATOR_DIR=/data/evaluator
WORKDIR /data
EXPOSE 8770
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8770/api/health', timeout=4)"]

# Starts as root only to hand /data and the Docker socket to the unprivileged user (PUID/PGID).
ENTRYPOINT ["gliderbench-entrypoint"]
CMD ["ui", "--runs-dir", "/data/runs", "--host", "0.0.0.0", "--port", "8770"]
