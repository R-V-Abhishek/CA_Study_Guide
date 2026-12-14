# CA Study Guide 2.0: one image holding the API and the built web app (D1).
# Code only. ICAI material and data/ are excluded by .dockerignore and checked by scripts/smoke_image.sh.

# --- web build ---
FROM node:26-bookworm-slim AS web
RUN npm install --global pnpm@12.6.0 && pnpm --version
WORKDIR /build/web
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
RUN pnpm build

# --- python environment (uv stays out of the runtime image) ---
FROM python:3.12-slim-bookworm AS pyenv
COPY --from=ghcr.io/astral-sh/uv:0.11.19 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_PROJECT_ENVIRONMENT=/app/.venv
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY castudy ./castudy
RUN uv sync --locked --no-dev --no-editable --no-cache

# --- runtime ---
FROM python:3.12-slim-bookworm AS runtime
ARG VERSION=0.0.0
ARG REVISION=unknown
ARG API_VERSION=unknown

# PostgreSQL 16 client tools (pg_dump, pg_restore, psql) for `caf2 snapshot`: bookworm ships 15, so use PGDG.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl tzdata \
    && curl -fsSL https://www.postgresql.org/media/keys/ACCC4CF8.asc -o /usr/share/keyrings/pgdg.asc \
    && echo "deb [signed-by=/usr/share/keyrings/pgdg.asc] https://apt.postgresql.org/pub/repos/apt bookworm-pgdg main" \
        > /etc/apt/sources.list.d/pgdg.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends postgresql-client-16 \
    && apt-get purge -y --auto-remove curl \
    && rm -rf /var/lib/apt/lists/* /etc/apt/sources.list.d/pgdg.list /usr/share/keyrings/pgdg.asc \
    && pg_dump --version

WORKDIR /app
COPY --from=pyenv /app/.venv ./.venv
COPY --from=web /build/web/dist ./web/dist

RUN groupadd --gid 10001 castudy && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin castudy

ENV PATH="/app/.venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    CASTUDY_WEB_DIST=/app/web/dist \
    CASTUDY_REVISION="${REVISION}"

LABEL org.opencontainers.image.title="castudy2" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.revision="${REVISION}" \
      org.opencontainers.image.source="https://github.com/R-V-Abhishek/CA_Study_Guide" \
      io.castudy.api-version="${API_VERSION}"

USER 10001:10001
EXPOSE 8800
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8800/api/ready', timeout=3).close()"]
CMD ["caf2", "serve", "--host", "0.0.0.0", "--port", "8800", "--proxy-headers", "--forwarded-allow-ips", "172.16.0.0/12,192.168.0.0/16"]
