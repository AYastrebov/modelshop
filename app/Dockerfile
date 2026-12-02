# Build context is the repository root (the image needs web/ as well as app/).
FROM node:22-alpine AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.10 /uv /usr/local/bin/uv

WORKDIR /opt/app
COPY app/pyproject.toml app/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project --compile-bytecode
COPY app/modelshop ./modelshop
COPY guides /guides
COPY samples /samples
COPY --from=web /web/dist /web

ENV PATH=/opt/app/.venv/bin:$PATH \
    PYTHONPATH=/opt/app \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp \
    MODELSHOP_PROJECTS=/projects \
    MODELSHOP_GUIDES=/guides \
    MODELSHOP_SAMPLES=/samples \
    MODELSHOP_WEB=/web \
    MODELSHOP_RUNNER_URL=http://runner:8001

EXPOSE 8090
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8090/api/info', timeout=3)"
CMD ["uvicorn", "modelshop.main:app", "--host", "0.0.0.0", "--port", "8090", "--proxy-headers", "--forwarded-allow-ips", "*"]
