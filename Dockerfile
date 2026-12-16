# syntax=docker/dockerfile:1.7
#
# Statuscord container image.
#   docker build -t statuscord .                          # slim image (no PNG rendering)
#   docker build -t statuscord:full --target full .       # + headless Chromium for PNG cards / OG images
#
# Configuration is entirely through STATUSCORD_* environment variables (see examples/statuscord.conf).

ARG PYTHON_VERSION=3.13
ARG NODE_VERSION=22

# ---------------------------------------------------------------------------- dashboard (SvelteKit SPA)
FROM node:${NODE_VERSION}-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web/ ./
RUN npm run build

# ---------------------------------------------------------------------------- python dependencies
FROM python:${PYTHON_VERSION}-slim AS deps
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=0
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project --extra redis --extra assets
COPY src/ ./src/
RUN uv sync --frozen --no-dev --no-editable --extra redis --extra assets

FROM deps AS deps-png
RUN uv sync --frozen --no-dev --no-editable --extra redis --extra assets --extra png

# ---------------------------------------------------------------------------- shared runtime
FROM python:${PYTHON_VERSION}-slim AS runtime
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    STATUSCORD_HOST=0.0.0.0 \
    STATUSCORD_PORT=8080 \
    STATUSCORD_DATA_DIR=/data \
    STATUSCORD_LOG_FORMAT=json \
    STATUSCORD_WEB_BUILD_DIR=/app/web/build
RUN useradd --system --uid 10001 --home /app statuscord && mkdir -p /data && chown statuscord /data
WORKDIR /app
COPY --from=web /web/build /app/web/build
COPY LICENSE NOTICE ./
COPY LICENSES/ ./LICENSES/
USER statuscord
VOLUME ["/data"]
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4).status == 200 else 1)"
CMD ["statuscord", "serve"]

# ---------------------------------------------------------------------------- runtime + Chromium (PNG)
FROM runtime AS full
COPY --from=deps-png /opt/venv /opt/venv
USER root
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/playwright STATUSCORD_PNG_BACKEND=chromium
# libatomic1: Playwright's bundled Node needs it on arm64 and the slim base image lacks it.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 \
 && /opt/venv/bin/python -m playwright install --with-deps chromium \
 && apt-get update && apt-get install -y --no-install-recommends fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/* && chmod -R a+rX /opt/playwright
USER statuscord

# Keep the default `docker build .` target free of browser dependencies.
FROM runtime AS slim
COPY --from=deps /opt/venv /opt/venv
