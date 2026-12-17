# syntax=docker/dockerfile:1.7
#
# Statuscord container image.
#   docker build -t statuscord .                          # slim image (no PNG rendering)
#   docker build -t statuscord:full --target full .       # + headless Chromium for PNG cards / OG images
#   docker build -t statuscord:takumi --target takumi .   # + native Takumi CLI for PNG cards (no browser)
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

# ---------------------------------------------------------------------------- Takumi CLI + fonts (PNG, no browser)
# Prebuilt static (musl) takumi binary from the pinned GitHub release, verified by SHA-256, plus the Noto
# fonts the card font stacks name. takumi never reads system fonts, so only these files are shipped.
FROM python:${PYTHON_VERSION}-slim AS takumi-assets
ARG TARGETARCH
ARG TAKUMI_VERSION=0.3.4
ARG TAKUMI_SHA256_AMD64=9921abc55b4bdf261782065fd90bb71d18087fa89b3bdd12eed104150886506c
ARG TAKUMI_SHA256_ARM64=b66d54b3b2d9aeb4b0b4e90d5ce393e97d1aa84993e4d09fec7969916315423d
RUN apt-get update && apt-get install -y --no-install-recommends fonts-noto-core fonts-noto-cjk fonts-noto-color-emoji \
 && rm -rf /var/lib/apt/lists/*
RUN python <<'EOF'
import hashlib, io, os, shutil, tarfile, urllib.request
arch = os.environ.get("TARGETARCH") or {"x86_64": "amd64", "aarch64": "arm64"}[os.uname().machine]
triple, digest = {
    "amd64": ("x86_64-unknown-linux-musl", os.environ["TAKUMI_SHA256_AMD64"]),
    "arm64": ("aarch64-unknown-linux-musl", os.environ["TAKUMI_SHA256_ARM64"]),
}[arch]
version = os.environ["TAKUMI_VERSION"]
url = f"https://github.com/kane50613/takumi/releases/download/takumi-cli%40{version}/takumi-{triple}.tar.gz"
data = urllib.request.urlopen(url, timeout=120).read()
if hashlib.sha256(data).hexdigest() != digest:
    raise SystemExit(f"takumi {version} ({triple}): SHA-256 mismatch")
os.makedirs("/opt/takumi/bin"); os.makedirs("/opt/takumi/fonts"); os.makedirs("/opt/takumi/licenses")
with tarfile.open(fileobj=io.BytesIO(data)) as tar:
    for member, dest in (("takumi", "bin/takumi"), ("LICENSE-MIT", "licenses/takumi-LICENSE-MIT"),
                         ("LICENSE-APACHE", "licenses/takumi-LICENSE-APACHE"),
                         ("takumi-core/LICENSE-CHROMIUM", "licenses/takumi-LICENSE-CHROMIUM")):
        with tar.extractfile(member) as src, open(f"/opt/takumi/{dest}", "wb") as out:
            shutil.copyfileobj(src, out)
os.chmod("/opt/takumi/bin/takumi", 0o755)
# Mirrors statuscord.render.takumi.DEFAULT_FONTS. Script, CJK, math, symbol and emoji fonts are only
# passed to takumi when a card's text needs them, so shipping them costs disk space, not render time.
scripts = ("Arabic", "Hebrew", "Armenian", "Georgian", "Ethiopic", "Devanagari", "Bengali", "Gurmukhi",
           "Gujarati", "Tamil", "Telugu", "Kannada", "Malayalam", "Sinhala", "Thai", "Lao", "Myanmar", "Khmer")
noto, cjk = "/usr/share/fonts/truetype/noto", "/usr/share/fonts/opentype/noto"
required = [f"{noto}/{n}" for n in ("NotoSans-Regular.ttf", "NotoSans-Bold.ttf", "NotoSans-Italic.ttf",
            "NotoSans-BoldItalic.ttf", "NotoSerif-Regular.ttf", "NotoSerif-Bold.ttf", "NotoSerif-Italic.ttf",
            "NotoSerif-BoldItalic.ttf", "NotoSansMono-Regular.ttf", "NotoSansMono-Bold.ttf",
            "NotoSansMath-Regular.ttf", "NotoSansSymbols-Regular.ttf", "NotoSansSymbols2-Regular.ttf",
            "NotoColorEmoji.ttf")]
required += [f"{cjk}/NotoSansCJK-Regular.ttc", f"{cjk}/NotoSansCJK-Bold.ttc"]
required += [f"{noto}/NotoSans{s}-Regular.ttf" for s in scripts]
optional = [f"{noto}/NotoSans{s}-Bold.ttf" for s in scripts]
for path in required + [p for p in optional if os.path.exists(p)]:
    shutil.copy(path, "/opt/takumi/fonts/")
for package in ("fonts-noto-core", "fonts-noto-cjk", "fonts-noto-color-emoji"):
    shutil.copy(f"/usr/share/doc/{package}/copyright", f"/opt/takumi/licenses/{package}.copyright")
EOF
RUN /opt/takumi/bin/takumi --version && chmod -R a+rX /opt/takumi

# ---------------------------------------------------------------------------- runtime + Takumi (PNG, no browser)
FROM runtime AS takumi
COPY --from=deps /opt/venv /opt/venv
COPY --from=takumi-assets /opt/takumi /opt/takumi
ENV STATUSCORD_PNG_BACKEND=takumi \
    STATUSCORD_TAKUMI_EXECUTABLE=/opt/takumi/bin/takumi \
    STATUSCORD_TAKUMI_FONTS=/opt/takumi/fonts

# Keep the default `docker build .` target free of browser dependencies.
FROM runtime AS slim
COPY --from=deps /opt/venv /opt/venv
