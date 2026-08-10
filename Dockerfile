# =============================================================================
# AXIS runtime container image. Multi-stage so the final layer carries
# only the runtime, resolved wheels, and application code.
# =============================================================================

# ---------- stage 1: install ----------------------------------------------------
FROM python:3.12-alpine@sha256:6d43704baacd1bfbe7c295d7f13079d5d8104ed33568873133f8fc69980419df AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_LINK_MODE=copy

WORKDIR /app

# Build tools never cross into the runtime stage. Current musllinux wheels
# avoid compilation on the supported architecture; this is a fallback for
# packages that publish only source distributions on another architecture.
RUN apk add --no-cache build-base libffi-dev

COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
COPY alembic.ini ./

RUN python -m pip install --no-cache-dir --upgrade pip==26.2.1 uv==0.12.3 \
 && uv sync --frozen --no-dev --no-editable

# ---------- stage 2: runtime ----------------------------------------------------
FROM python:3.12-alpine@sha256:6d43704baacd1bfbe7c295d7f13079d5d8104ed33568873133f8fc69980419df AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    AXIS_ENV=production \
    AXIS_HOST=0.0.0.0 \
    AXIS_PORT=8000 \
    PATH="/app/.venv/bin:$PATH"

# Upgrade the base installer before using it, create the non-root runtime
# identity, then omit the installer from the finished application image.
# Runtime dependency changes happen only through a reviewed image rebuild.
RUN python -m pip install --no-cache-dir --upgrade pip==26.2.1 \
 && addgroup -S axis \
 && adduser -S -D -H -G axis axis \
 && python -m pip uninstall --yes pip

WORKDIR /app

COPY --from=builder --chown=axis:axis /app/.venv ./.venv
COPY --from=builder --chown=axis:axis /app/src ./src
COPY --from=builder --chown=axis:axis /app/alembic.ini ./alembic.ini

USER axis

EXPOSE 8000

# Healthcheck: liveness probe (cheap, no DB).
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/v1/healthz', timeout=2).read()" || exit 1

# Default process: API. Compose selects the worker and bootstrap commands.
CMD ["uvicorn", "axis.main:app", "--host", "0.0.0.0", "--port", "8000"]
