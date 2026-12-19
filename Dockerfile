# syntax=docker/dockerfile:1
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONHASHSEED=0 \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 \
    UV_SYSTEM_PYTHON=1

WORKDIR /app

# Install uv for deterministic lockfile-pinned installs
COPY --from=ghcr.io/astral-sh/uv:0.6 /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock README.md ./
COPY src ./src
COPY examples ./examples

RUN uv pip install --no-cache -e .

EXPOSE 8770

# Default entrypoint runs the GliderBench outer CLI
ENTRYPOINT ["gliderbench"]
CMD ["--help"]
