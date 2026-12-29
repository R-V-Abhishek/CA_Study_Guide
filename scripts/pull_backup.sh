#!/bin/bash
# Copy the newest encrypted backup from the server to this Mac, verify it, and keep the last few.
# Run by launchd (see docs/owner/gcp-runbook.md) or by hand. Safe to repeat: it downloads only a new backup.
# It never decrypts anything and never changes the server.
set -euo pipefail
umask 077

HOST=${CASTUDY2_PULL_HOST:-cafdeploy@caf-cloud}
KEY=${CASTUDY2_PULL_KEY:-$HOME/.ssh/castudy2_oracle}
DEST=${CASTUDY2_PULL_DEST:?Set CASTUDY2_PULL_DEST to the folder that holds the copies}
KEEP=${CASTUDY2_PULL_KEEP:-4}
WARN_DAYS=${CASTUDY2_PULL_WARN_DAYS:-9}
REMOTE=/srv/castudy2/backups/encrypted
NAME_RE='^castudy2-snapshot-[0-9]{8}T[0-9]{6}Z-[0-9a-z]+\.tar\.gz\.age$'
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o StrictHostKeyChecking=yes -i "$KEY")

log() { printf '%s %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$*"; }
notify() { [[ -n ${CASTUDY2_PULL_QUIET:-} ]] || osascript -e "display notification \"$1\" with title \"CA Study Guide backup\"" >/dev/null 2>&1 || true; }
copies() { find "$DEST" -maxdepth 1 -type f -name 'castudy2-snapshot-*.tar.gz.age' -exec basename {} \; | sort -r; }

warn_if_stale() {
    local recent
    recent=$(find "$DEST" -maxdepth 1 -type f -name 'castudy2-snapshot-*.tar.gz.age' -mtime "-$WARN_DAYS" | head -n 1)
    if [[ -z $recent ]]; then
        log "WARNING: no new backup copy for $WARN_DAYS days"
        notify "No new backup copy for $WARN_DAYS days. Is Tailscale on?"
    fi
}

mkdir -p "$DEST"
LOCK=$DEST/.lock
if ! mkdir "$LOCK" 2>/dev/null; then
    # A lock older than six hours belongs to a run that was killed.
    [[ -n $(find "$LOCK" -maxdepth 0 -mmin +360) ]] || { log "another copy is running"; exit 0; }
fi
trap 'rm -f "$DEST"/.partial.*; rmdir "$LOCK" 2>/dev/null || true' EXIT

if ! listing=$(ssh "${SSH_OPTS[@]}" "$HOST" "ls -1 $REMOTE" 2>&1); then
    log "cannot reach the server: $(printf '%s' "$listing" | tail -n 1)"
    warn_if_stale
    exit 0
fi
# A backup counts once its checksum file exists: the server writes that last.
newest=$(printf '%s\n' "$listing" | grep -E "$NAME_RE" | sort -r |
    while IFS= read -r n; do if printf '%s\n' "$listing" | grep -Fxq "$n.sha256"; then echo "$n"; break; fi; done)
if [[ -z $newest ]]; then
    log "the server has no finished encrypted backup"
    warn_if_stale
    exit 0
fi

if [[ -f $DEST/$newest && -f $DEST/$newest.sha256 ]]; then
    log "already have $newest"
    warn_if_stale
    exit 0
fi

log "copying $newest"
scp -q "${SSH_OPTS[@]}" "$HOST:$REMOTE/$newest" "$DEST/.partial.age"
scp -q "${SSH_OPTS[@]}" "$HOST:$REMOTE/$newest.sha256" "$DEST/.partial.sha256"
want=$(awk '{print $1; exit}' "$DEST/.partial.sha256")
have=$(shasum -a 256 "$DEST/.partial.age" | awk '{print $1}')
if [[ ! $want =~ ^[0-9a-f]{64}$ || $want != "$have" ]]; then
    log "FAILED: the copy of $newest does not match its checksum"
    notify "The backup copy failed its check."
    exit 1
fi
mv "$DEST/.partial.age" "$DEST/$newest"
mv "$DEST/.partial.sha256" "$DEST/$newest.sha256"
log "copied and verified $newest"

copies | tail -n "+$((KEEP + 1))" | while IFS= read -r old; do
    [[ $old =~ $NAME_RE ]] || continue
    log "removing old copy $old"
    rm -f -- "$DEST/$old" "$DEST/$old.sha256"
done
