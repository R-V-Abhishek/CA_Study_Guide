#!/usr/bin/env bash
# Smoke test for the castudy2 image (D1 lane A): scripts/smoke_image.sh <image> [expected-api-version]
# Runs the image against a throwaway postgres:16 on a private network with production-like flags
# (read-only root filesystem, tmpfs /tmp, dropped capabilities, non-root). Cleans up always.
set -euo pipefail

IMAGE="${1:?usage: smoke_image.sh <image> [expected-api-version]}"
SUFFIX="$(date +%s)-$$"
NET="castudy2-smoke-net-$SUFFIX"
DB="castudy2-smoke-db-$SUFFIX"
APP="castudy2-smoke-app-$SUFFIX"
DATA="$(mktemp -d)"
PW="smoke$(date +%s)"
FAILED=0

cleanup() {
  docker rm -f "$APP" "$DB" >/dev/null 2>&1 || true
  docker network rm "$NET" >/dev/null 2>&1 || true
  # The data dir is owned by uid 10001 files; remove through a container if needed.
  rm -rf "$DATA" 2>/dev/null || docker run --rm -v "$DATA:/d" --entrypoint sh "$IMAGE" -c 'rm -rf /d/*' >/dev/null 2>&1 || true
  rmdir "$DATA" 2>/dev/null || true
}
trap cleanup EXIT

fail() { echo "FAIL: $*" >&2; FAILED=1; exit 1; }
pass() { echo "ok: $*"; }

EXPECTED_API="${2:-$(docker image inspect "$IMAGE" --format '{{ index .Config.Labels "io.castudy.api-version" }}')}"
[ -n "$EXPECTED_API" ] && [ "$EXPECTED_API" != "unknown" ] || fail "no expected API version (label missing; pass it as argument 2)"

chmod 777 "$DATA"
docker network create "$NET" >/dev/null
docker run -d --name "$DB" --network "$NET" --network-alias db \
  -e POSTGRES_USER=castudy -e POSTGRES_DB=castudy -e "POSTGRES_PASSWORD=$PW" postgres:16-bookworm >/dev/null
for _ in $(seq 1 60); do
  docker exec "$DB" pg_isready -h 127.0.0.1 -U castudy -d castudy >/dev/null 2>&1 && break
  sleep 1
done
docker exec "$DB" pg_isready -h 127.0.0.1 -U castudy -d castudy >/dev/null || fail "postgres did not start"

COMMON=(--network "$NET" --read-only --tmpfs /tmp:size=128m,mode=1777 --cap-drop ALL
  --security-opt no-new-privileges:true --init --user 10001:10001
  -v "$DATA:/srv/castudy2/data"
  -e CASTUDY_ENV=production
  -e "CASTUDY_DATABASE_URL=postgresql+psycopg://castudy:$PW@db:5432/castudy"
  -e CASTUDY_BLOB_ROOT=/srv/castudy2/data/blobs
  -e CASTUDY_CACHE_ROOT=/srv/castudy2/data/cache
  -e CASTUDY_INBOX_ROOT=/srv/castudy2/data/inbox
  -e CASTUDY_PUBLIC_BASE_URL=https://smoke.invalid
  -e CASTUDY_OIDC_ISSUER=https://smoke.invalid/
  -e CASTUDY_OIDC_CLIENT_ID=smoke
  -e CASTUDY_OIDC_CLIENT_SECRET=smoke-not-a-secret
  -e CASTUDY_OIDC_REDIRECT_URI=https://smoke.invalid/api/auth/callback
  -e CASTUDY_AUTH_ALLOWED_EMAILS=smoke@example.invalid)

# 1. Migrations through the admin entrypoint.
docker run --rm "${COMMON[@]}" --entrypoint caf2 "$IMAGE" db upgrade >/dev/null || fail "caf2 db upgrade"
pass "caf2 db upgrade"

# 2. Start the app with the image's default command.
docker run -d --name "$APP" "${COMMON[@]}" "$IMAGE" >/dev/null
for _ in $(seq 1 60); do
  [ "$(docker inspect -f '{{.State.Running}}' "$APP")" = true ] || { docker logs "$APP" >&2; fail "app exited"; }
  docker exec "$APP" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8800/api/ready', timeout=2).close()" \
    >/dev/null 2>&1 && break
  sleep 1
done

READY="$(docker exec "$APP" python -c "import urllib.request; r=urllib.request.urlopen('http://127.0.0.1:8800/api/ready', timeout=3); print(r.status, r.read().decode())")" \
  || { docker logs "$APP" >&2; fail "/api/ready did not return 200"; }
case "$READY" in 200*) ;; *) fail "/api/ready: $READY" ;; esac
case "$READY" in *"\"api_version\":\"$EXPECTED_API\""*|*"\"api_version\": \"$EXPECTED_API\""*) ;; *) fail "api_version is not $EXPECTED_API: $READY" ;; esac
pass "/api/ready 200 api_version=$EXPECTED_API"

INDEX="$(docker exec "$APP" python -c "import urllib.request; r=urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8800/', headers={'Accept': 'text/html'}), timeout=3); print(r.status, r.headers.get('content-type')); print(r.read(2048).decode())")"
case "$INDEX" in 200*text/html*"<!doctype html>"*"<title>CA Final study</title>"*) pass "/ serves the web app" ;; *) fail "/ is not the HTML app: ${INDEX:0:200}" ;; esac

# 3. Health check status and identity.
for _ in $(seq 1 40); do
  [ "$(docker inspect -f '{{.State.Health.Status}}' "$APP")" = healthy ] && break
  sleep 2
done
[ "$(docker inspect -f '{{.State.Health.Status}}' "$APP")" = healthy ] || fail "container health is not healthy"
pass "container HEALTHCHECK healthy"
[ "$(docker exec "$APP" id -u)" = 10001 ] || fail "not running as uid 10001"
pass "runs as uid 10001 on a read-only root filesystem"

# 4. Rendering: build a tiny PDF in the container and render page 1 with PyMuPDF.
RENDER="$(docker exec "$APP" python -c "
import pymupdf
doc = pymupdf.open()
page = doc.new_page()
page.insert_text((72, 72), 'Smoke test: Rs 1,234.50 (q.1) fi fl', fontsize=14)
pix = doc[0].get_pixmap(dpi=100)
png = pix.tobytes('png')
assert png[:8] == b'\x89PNG\r\n\x1a\n' and len(png) > 1000, 'bad render'
print(pix.width, pix.height, len(png))
")" || fail "PyMuPDF render"
pass "PyMuPDF rendered a page (width height png-bytes: $RENDER)"

# 5. Tools and timezone.
docker exec "$APP" sh -c 'pg_dump --version | grep -q "(PostgreSQL) 16\." && pg_restore --version >/dev/null && psql --version >/dev/null' \
  || fail "PostgreSQL 16 client tools missing"
pass "PostgreSQL 16 client tools present"
docker exec "$APP" caf2 snapshot --help >/dev/null || fail "caf2 snapshot --help"
pass "caf2 snapshot --help"
docker exec "$APP" python -c "from zoneinfo import ZoneInfo; ZoneInfo('Asia/Kolkata')" || fail "tzdata missing"
pass "tzdata (Asia/Kolkata)"

# 6. No ICAI material or data in the image.
PDFS="$(docker run --rm --entrypoint sh "$IMAGE" -c "find / -xdev -iname '*.pdf' -not -path '/proc/*' 2>/dev/null" || true)"
[ -z "$PDFS" ] || fail "PDF files inside the image: $PDFS"
pass "no *.pdf in the image"
BADDIRS="$(docker run --rm --entrypoint sh "$IMAGE" -c "ls -d /app/data /data /app/web/node_modules 2>/dev/null" || true)"
[ -z "$BADDIRS" ] || fail "unexpected directories in the image: $BADDIRS"
pass "no data/ or node_modules in the image"

echo "SMOKE PASSED: $IMAGE"
