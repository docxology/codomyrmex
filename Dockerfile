# ── Stage 1: Build ────────────────────────────────────────────────
FROM python:3.13-slim@sha256:ae14d4ce8771606477a81446e7ef429edd6762305fc50c84507c1041fa8285d1 AS builder

WORKDIR /app

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv

# Copy dependency files first for cache efficiency
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src/ src/

# Sync dependencies (frozen lockfile, no dev deps)
RUN uv sync --frozen --no-dev --no-editable --extra security-audit && chmod -R a+rX src

# The optional Project Manager has a separate Bun runtime and lockfile.
FROM oven/bun:1.3.14 AS pm
WORKDIR /home/bun
USER bun
# Docker seeds a new named volume with these Bun-owned state directories.
RUN mkdir -p .claude/MEMORY/STATE/projects .claude/MEMORY/STATE/missions
COPY --chown=bun:bun src/codomyrmex/pai_pm/server/package.json src/codomyrmex/pai_pm/server/bun.lock ./
RUN bun install --frozen-lockfile --production --ignore-scripts
COPY --chown=bun:bun src/codomyrmex/pai_pm/server/ ./
EXPOSE 8888

# ── CLI and Admin dashboard runtime ────────────────────────────────
FROM python:3.13-slim@sha256:ae14d4ce8771606477a81446e7ef429edd6762305fc50c84507c1041fa8285d1 AS runtime

LABEL maintainer="docxology"
LABEL org.opencontainers.image.source="https://github.com/docxology/codomyrmex"
LABEL org.opencontainers.image.description="Codomyrmex — Modular Coding Workspace"

# Security: non-root user
RUN groupadd --gid 1000 codo && \
    useradd --uid 1000 --gid 1000 --create-home codo

WORKDIR /app

# Copy uv and virtualenv from builder
COPY --from=builder /usr/local/bin/uv /usr/local/bin/uv
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
COPY scripts/website/launch_dashboard.py scripts/website/
RUN mkdir -p output data \
    && chmod 0755 /app /app/scripts /app/scripts/website output data \
    && chmod 0644 /app/scripts/website/launch_dashboard.py \
    && chown codo:codo output data

# Copy project config
COPY pyproject.toml ./
RUN chmod 0644 pyproject.toml

# Ensure venv is on PATH
ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# Admin is started explicitly by Compose and the docker-run recipes.
HEALTHCHECK --interval=10s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8787/output/website/index.html', timeout=4).close()"

# Switch to non-root user
USER codo

EXPOSE 8787

ENTRYPOINT ["python", "-m", "codomyrmex.cli"]
CMD ["--help"]
