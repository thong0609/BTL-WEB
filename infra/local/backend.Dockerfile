# One backend image for the Docker Desktop stack (infra/compose.local.yaml): every API, worker
# and the one-shot setup/seed jobs, selected by the container command. Build context: repo root.
FROM python:3.12.8-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.19 /uv /usr/local/bin/uv
ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_NO_CACHE=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH=/opt/venv/bin:$PATH
WORKDIR /workspace
COPY pyproject.toml uv.lock ./
COPY apps ./apps
COPY packages ./packages
RUN uv sync --frozen --no-dev --all-packages --no-editable \
    && useradd --system --uid 10001 appuser \
    && mkdir -p /var/lib/commerce/catalog-images \
    && chown appuser /var/lib/commerce/catalog-images
COPY scripts ./scripts
COPY infra/local ./infra/local
USER appuser
