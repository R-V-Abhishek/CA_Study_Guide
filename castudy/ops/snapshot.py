"""Content and account snapshots: `create`, `verify` and `restore` (stage D1, lane B).

A snapshot is a directory `castudy2-snapshot-<UTC stamp>-<short commit|nogit>/` holding

* `db.dump`      `pg_dump -Fc --no-owner --no-privileges -n castudy`
* `blobs.tar`    the blob store files by relative path (uncompressed)
* `manifest.json` format, created time, git commit, Alembic head, per-table row counts, the
  dump's SHA-256 and the blob count, byte total and list hash.

Consistency: row counts and the dump come from one view. `create` opens a REPEATABLE READ
transaction, exports its snapshot with `pg_export_snapshot()`, counts inside it, and keeps it
open while `pg_dump --snapshot=<id>` runs, so both see exactly the same committed data.
Page renders (the cache root) are not part of a snapshot.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, create_engine, text
from sqlalchemy.engine import make_url

from castudy.db.models import SCHEMA

FORMAT = 1
DUMP_NAME = "db.dump"
BLOBS_NAME = "blobs.tar"
MANIFEST_NAME = "manifest.json"
_BLOB_PATH = re.compile(r"[0-9a-f]{2}/[0-9a-f]{2}/(?P<sha>[0-9a-f]{64})\.pdf")
_CHUNK = 1 << 20


class SnapshotError(Exception):
    """A snapshot is invalid, or an operation was refused. The message is user-facing."""


@dataclass(frozen=True)
class BlobSummary:
    count: int
    bytes: int
    list_sha256: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(_CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def _address(rel: str) -> str:
    match = _BLOB_PATH.fullmatch(rel)
    assert match is not None
    return match.group("sha")


def _libpq(database_url: str) -> tuple[str, dict[str, str]]:
    """A libpq URL without the password, plus the environment that carries the password."""
    url = make_url(database_url).set(drivername="postgresql")
    env = dict(os.environ)
    if url.password is not None:
        env["PGPASSWORD"] = url.password
    return url.set(password=None).render_as_string(hide_password=False), env


def _run(argv: list[str], env: dict[str, str], what: str) -> None:
    try:
        result = subprocess.run(argv, env=env, capture_output=True, text=True, check=False)
    except FileNotFoundError as exc:
        raise SnapshotError(f"{argv[0]} not found on PATH (needed to {what})") from exc
    if result.returncode != 0:
        raise SnapshotError(f"{argv[0]} failed to {what}: {result.stderr.strip()[-2000:]}")


def _git_commit() -> str | None:
    """HEAD of the checkout, or in the image (no .git) the release revision it was built from."""
    baked = os.environ.get("CASTUDY_REVISION", "")
    if re.fullmatch(r"[0-9a-f]{40}", baked):
        return baked
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=False,
        )
    except FileNotFoundError:
        return None
    sha = result.stdout.strip()
    return sha if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", sha) else None


# ---------------------------------------------------------------- database facts


def _tables(conn: Connection) -> list[str]:
    rows = conn.execute(
        text("SELECT tablename FROM pg_tables WHERE schemaname = :s ORDER BY tablename"),
        {"s": SCHEMA},
    )
    return [r[0] for r in rows]


def _counts(conn: Connection) -> dict[str, int]:
    quote = conn.dialect.identifier_preparer.quote
    return {
        name: int(conn.execute(text(f"SELECT count(*) FROM {SCHEMA}.{quote(name)}")).scalar_one())
        for name in _tables(conn)
    }


def _server_version(conn: Connection) -> int:
    return int(conn.execute(text("SHOW server_version_num")).scalar_one())


def _check_server(conn: Connection, manifest: dict[str, Any]) -> None:
    """A dump restores only into a server at least as new as its source: a newer minor
    release can carry catalogue options (e.g. per-column `attoptions`) an older one rejects."""
    source = manifest.get("server_version_num")
    if source is not None and _server_version(conn) < int(source):
        raise SnapshotError(
            f"Target PostgreSQL {_server_version(conn)} is older than the snapshot's source "
            f"{source}; restore into PostgreSQL {source} or newer"
        )


def _alembic_head(conn: Connection) -> str:
    heads = conn.execute(text(f"SELECT version_num FROM {SCHEMA}.alembic_version")).scalars().all()
    if len(heads) != 1:
        raise SnapshotError(f"{SCHEMA}.alembic_version holds {len(heads)} rows, expected 1")
    return str(heads[0])


def _schema_exists(conn: Connection) -> bool:
    found = conn.execute(text("SELECT 1 FROM pg_namespace WHERE nspname = :s"), {"s": SCHEMA})
    return found.first() is not None


# ---------------------------------------------------------------- blobs


def _blob_files(root: Path) -> list[tuple[str, Path]]:
    """(relative posix path, file) for every file laid out as `aa/bb/<sha256>.pdf`."""
    found: list[tuple[str, Path]] = []
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            rel = path.relative_to(root).as_posix()
            if path.is_file() and _BLOB_PATH.fullmatch(rel):
                found.append((rel, path))
    return found


def _list_hash(entries: list[tuple[str, str]]) -> str:
    digest = hashlib.sha256()
    for rel, sha in sorted(entries):
        digest.update(f"{rel} {sha}\n".encode())
    return digest.hexdigest()


def _write_blobs(root: Path, dest: Path) -> BlobSummary:
    entries: list[tuple[str, str]] = []
    total = 0
    with tarfile.open(dest, "w", format=tarfile.PAX_FORMAT) as tar:
        for rel, path in _blob_files(root):
            sha = _sha256_file(path)
            if sha != _address(rel):
                raise SnapshotError(f"Blob {rel} does not match its address; store is corrupt")
            info = tarfile.TarInfo(rel)
            info.size = path.stat().st_size
            info.mode = 0o644
            with path.open("rb") as handle:
                tar.addfile(info, handle)
            entries.append((rel, sha))
            total += info.size
    return BlobSummary(len(entries), total, _list_hash(entries))


def _read_blobs(tar_path: Path) -> BlobSummary:
    """Check every tar member against its address and summarise the archive."""
    entries: list[tuple[str, str]] = []
    total = 0
    try:
        with tarfile.open(tar_path, "r") as tar:
            for member in tar:
                if not member.isfile() or not _BLOB_PATH.fullmatch(member.name):
                    raise SnapshotError(f"{BLOBS_NAME}: unexpected member {member.name!r}")
                handle = tar.extractfile(member)
                assert handle is not None
                digest = hashlib.sha256()
                while chunk := handle.read(_CHUNK):
                    digest.update(chunk)
                if digest.hexdigest() != _address(member.name):
                    raise SnapshotError(f"{BLOBS_NAME}: {member.name} does not match its hash")
                entries.append((member.name, digest.hexdigest()))
                total += member.size
    except tarfile.TarError as exc:
        raise SnapshotError(f"{BLOBS_NAME} is not a readable tar: {exc}") from exc
    if len({rel for rel, _ in entries}) != len(entries):
        raise SnapshotError(f"{BLOBS_NAME}: duplicate members")
    return BlobSummary(len(entries), total, _list_hash(entries))


def _conflicting_blobs(tar_path: Path, root: Path) -> list[str]:
    """Blobs already present in `root` with different bytes."""
    conflicts: list[str] = []
    with tarfile.open(tar_path, "r") as tar:
        for member in tar:
            existing = root / member.name
            if existing.is_file() and _sha256_file(existing) != _address(member.name):
                conflicts.append(member.name)
    return conflicts


def _extract_blobs(tar_path: Path, root: Path) -> int:
    """Write missing blobs atomically; identical existing files are left alone."""
    written = 0
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "tmp"
    tmp.mkdir(exist_ok=True)
    with tarfile.open(tar_path, "r") as tar:
        for member in tar:
            dest = root / member.name
            if dest.exists():
                continue
            handle = tar.extractfile(member)
            assert handle is not None
            with tempfile.NamedTemporaryFile(dir=tmp, delete=False) as out:
                shutil.copyfileobj(handle, out)
            dest.parent.mkdir(parents=True, exist_ok=True)
            Path(out.name).replace(dest)
            written += 1
    return written


# ---------------------------------------------------------------- create


def create_snapshot(database_url: str, blob_root: Path, out_parent: Path) -> Path:
    out_parent.mkdir(parents=True, exist_ok=True)
    created = datetime.now(UTC).replace(microsecond=0)
    commit = _git_commit()
    stamp = created.strftime("%Y%m%dT%H%M%SZ")
    name = f"castudy2-snapshot-{stamp}-{commit[:7] if commit else 'nogit'}"
    final = out_parent / name
    if final.exists():
        raise SnapshotError(f"{final} already exists")
    work = out_parent / f".{name}.partial"
    work.mkdir()
    try:
        libpq_url, env = _libpq(database_url)
        engine = create_engine(database_url)
        try:
            with engine.connect().execution_options(isolation_level="REPEATABLE READ") as conn:
                snapshot_id = conn.execute(text("SELECT pg_export_snapshot()")).scalar_one()
                if not _schema_exists(conn):
                    raise SnapshotError(f"Schema {SCHEMA} does not exist in the database")
                counts = _counts(conn)
                head = _alembic_head(conn)
                server = _server_version(conn)
                # The exporting transaction stays open until pg_dump has finished.
                _run(
                    [
                        "pg_dump", "-Fc", "--no-owner", "--no-privileges", "-n", SCHEMA,
                        f"--snapshot={snapshot_id}", "-f", str(work / DUMP_NAME),
                        f"--dbname={libpq_url}",
                    ],
                    env,
                    "dump the database",
                )  # fmt: skip
                conn.rollback()
        finally:
            engine.dispose()
        blobs = _write_blobs(blob_root, work / BLOBS_NAME)
        manifest = {
            "format": FORMAT,
            "created": created.isoformat().replace("+00:00", "Z"),
            "git_commit": commit,
            "alembic_head": head,
            "server_version_num": server,
            "tables": counts,
            "db_dump_sha256": _sha256_file(work / DUMP_NAME),
            "blobs": {
                "count": blobs.count,
                "bytes": blobs.bytes,
                "list_sha256": blobs.list_sha256,
            },
        }
        (work / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n")
        work.rename(final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return final


# ---------------------------------------------------------------- verify / restore


def load_manifest(snapshot: Path) -> dict[str, Any]:
    path = snapshot / MANIFEST_NAME
    if not path.is_file():
        raise SnapshotError(f"{path} not found")
    try:
        manifest: dict[str, Any] = json.loads(path.read_text())
        if manifest["format"] != FORMAT:
            raise SnapshotError(f"Unsupported snapshot format {manifest['format']!r}")
        manifest["alembic_head"], manifest["tables"], manifest["db_dump_sha256"]
        manifest["blobs"]["count"], manifest["blobs"]["bytes"], manifest["blobs"]["list_sha256"]
    except (KeyError, TypeError, ValueError) as exc:
        raise SnapshotError(f"{path} is not a valid manifest: {exc!r}") from exc
    return manifest


def verify_files(snapshot: Path) -> dict[str, Any]:
    """Check the dump hash and the blob archive against the manifest; return the manifest."""
    manifest = load_manifest(snapshot)
    dump, tar = snapshot / DUMP_NAME, snapshot / BLOBS_NAME
    for path in (dump, tar):
        if not path.is_file():
            raise SnapshotError(f"{path} not found")
    actual = _sha256_file(dump)
    if actual != manifest["db_dump_sha256"]:
        raise SnapshotError(
            f"{DUMP_NAME} hash mismatch: manifest {manifest['db_dump_sha256']}, actual {actual}"
        )
    blobs = _read_blobs(tar)
    expected = manifest["blobs"]
    for field in ("count", "bytes", "list_sha256"):
        if getattr(blobs, field) != expected[field]:
            raise SnapshotError(
                f"Blob {field} mismatch: manifest {expected[field]}, actual {getattr(blobs, field)}"
            )
    return manifest


def _restore_dump(database_url: str, dump: Path) -> None:
    libpq_url, env = _libpq(database_url)
    _run(
        [
            "pg_restore", "--no-owner", "--no-privileges", "--single-transaction",
            "--exit-on-error", f"--dbname={libpq_url}", str(dump),
        ],
        env,
        "restore the database",
    )  # fmt: skip


def _compare_database(database_url: str, manifest: dict[str, Any]) -> None:
    engine = create_engine(database_url)
    try:
        with engine.connect() as conn:
            counts, head = _counts(conn), _alembic_head(conn)
    finally:
        engine.dispose()
    if head != manifest["alembic_head"]:
        raise SnapshotError(f"Alembic head {head} differs from manifest {manifest['alembic_head']}")
    if counts != manifest["tables"]:
        diff = {
            t: (manifest["tables"].get(t), counts.get(t))
            for t in sorted(set(counts) | set(manifest["tables"]))
            if counts.get(t) != manifest["tables"].get(t)
        }
        raise SnapshotError(f"Row counts differ from manifest (manifest, actual): {diff}")


def verify_snapshot(snapshot: Path, restore_into: str | None = None) -> dict[str, Any]:
    manifest = verify_files(snapshot)
    if restore_into is not None:
        engine = create_engine(restore_into)
        try:
            with engine.connect() as conn:
                _check_server(conn, manifest)
                if _schema_exists(conn):
                    raise SnapshotError(f"Schema {SCHEMA} already exists in the --restore-into DB")
        finally:
            engine.dispose()
        _restore_dump(restore_into, snapshot / DUMP_NAME)
        _compare_database(restore_into, manifest)
    return manifest


def restore_snapshot(
    snapshot: Path, database_url: str, blob_root: Path, *, yes: bool = False
) -> dict[str, Any]:
    from castudy.api.health import code_migration_head

    manifest = load_manifest(snapshot)
    code_head = code_migration_head()
    if manifest["alembic_head"] != code_head:
        raise SnapshotError(
            f"Snapshot Alembic head {manifest['alembic_head']} differs from this code's "
            f"head {code_head}; restore with the matching release"
        )
    verify_files(snapshot)

    drop = False
    engine = create_engine(database_url)
    try:
        with engine.connect() as conn:
            _check_server(conn, manifest)
            if _schema_exists(conn):
                counts = {t: n for t, n in _counts(conn).items() if t != "alembic_version"}
                rows = sum(counts.values())
                if rows and not yes:
                    raise SnapshotError(
                        f"Target schema {SCHEMA} holds {rows} rows; refusing to overwrite "
                        "(--yes is accepted only when it has no accounts)"
                    )
                if counts.get("account", 0):
                    raise SnapshotError(
                        f"Target schema {SCHEMA} has {counts['account']} account rows; "
                        "refusing to overwrite"
                    )
                drop = True
    finally:
        engine.dispose()

    # Blobs are checked first: a conflicting file aborts before the database is touched.
    conflicts = _conflicting_blobs(snapshot / BLOBS_NAME, blob_root)
    if conflicts:
        raise SnapshotError(
            f"{len(conflicts)} blob(s) exist in {blob_root} with different content, "
            f"e.g. {conflicts[0]}; refusing to overwrite"
        )
    if drop:
        engine = create_engine(database_url, isolation_level="AUTOCOMMIT")
        try:
            with engine.connect() as conn:
                conn.execute(text(f"DROP SCHEMA {SCHEMA} CASCADE"))
        finally:
            engine.dispose()
    _restore_dump(database_url, snapshot / DUMP_NAME)
    _compare_database(database_url, manifest)
    _extract_blobs(snapshot / BLOBS_NAME, blob_root)
    return manifest
