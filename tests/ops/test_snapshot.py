"""Snapshot create/verify/restore on disposable databases (D1 lane B)."""

import hashlib
import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from castudy.cli.main import app
from castudy.db.migrate import upgrade
from castudy.db.models import Account
from castudy.ops import snapshot
from castudy.ops.snapshot import SnapshotError
from castudy.testing.api import seed_library
from castudy.testing.pg_sandbox import PostgresSandbox

PAYLOADS = [b"%PDF-1.7 alpha page", b"%PDF-1.7 beta page", b"%PDF-1.7 gamma page"]


def _put_blob(root: Path, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    path = root / sha[:2] / sha[2:4] / f"{sha}.pdf"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return sha


@pytest.fixture
def blob_root(tmp_path: Path) -> Path:
    root = tmp_path / "blobs"
    for data in PAYLOADS:
        _put_blob(root, data)
    (root / "tmp").mkdir()
    (root / "tmp" / "partial-upload").write_bytes(b"not a blob")
    return root


@pytest.fixture
def seeded(engine: Engine) -> Engine:
    with Session(engine) as session:
        seed_library(session)
        session.add(Account(auth_subject="auth0|owner", display_name="Owner"))
        session.commit()
    return engine


@pytest.fixture
def snap(seeded: Engine, database_url: str, blob_root: Path, tmp_path: Path) -> Path:
    return snapshot.create_snapshot(database_url, blob_root, tmp_path / "out")


@pytest.fixture
def target_url(pg: PostgresSandbox, database_url: str) -> Iterator[str]:
    """A second, empty database in the same sandbox."""
    name = "target_" + database_url.rsplit("/", 1)[1]
    admin = create_engine(pg.url(), isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"CREATE DATABASE {name}"))
    yield pg.url(name).render_as_string(hide_password=False)
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE {name} WITH (FORCE)"))
    admin.dispose()


def _facts(url: str) -> tuple[dict[str, int], str]:
    engine = create_engine(url)
    with engine.connect() as conn:
        result = snapshot._counts(conn), snapshot._alembic_head(conn)
    engine.dispose()
    return result


def _edit_manifest(snap: Path, edit) -> None:  # type: ignore[no-untyped-def]
    path = snap / "manifest.json"
    manifest = json.loads(path.read_text())
    edit(manifest)
    path.write_text(json.dumps(manifest))


def test_create_layout_and_manifest(snap: Path, seeded: Engine) -> None:
    assert re.fullmatch(r"castudy2-snapshot-\d{8}T\d{6}Z-([0-9a-f]{7}|nogit)", snap.name)
    assert sorted(p.name for p in snap.iterdir()) == ["blobs.tar", "db.dump", "manifest.json"]
    manifest = json.loads((snap / "manifest.json").read_text())
    assert manifest["format"] == 1
    assert manifest["alembic_head"] == snapshot._alembic_head(seeded.connect())
    assert manifest["server_version_num"] >= 160000
    assert manifest["tables"]["account"] == 1
    assert manifest["tables"]["alembic_version"] == 1
    assert manifest["tables"]["item"] > 0
    assert manifest["blobs"]["count"] == 3  # tmp/ leftovers are not blobs
    assert manifest["blobs"]["bytes"] == sum(map(len, PAYLOADS))
    assert manifest["db_dump_sha256"] == hashlib.sha256((snap / "db.dump").read_bytes()).hexdigest()
    assert not list(snap.parent.glob(".*.partial"))


def test_round_trip(
    snap: Path, seeded: Engine, database_url: str, target_url: str, tmp_path: Path
) -> None:
    snapshot.verify_snapshot(snap)
    snapshot.verify_snapshot(snap, restore_into=target_url)  # trial restore leaves it populated
    other_blobs = tmp_path / "restored-blobs"
    # restore refuses the populated target, so use a second fresh database for the real one
    with pytest.raises(SnapshotError, match="refusing to overwrite"):
        snapshot.restore_snapshot(snap, target_url, other_blobs)
    assert not other_blobs.exists()

    engine = create_engine(target_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text("DROP SCHEMA castudy CASCADE"))
    engine.dispose()

    snapshot.restore_snapshot(snap, target_url, other_blobs)
    assert _facts(target_url) == _facts(database_url)
    expected = {p.name: p.read_bytes() for p in (tmp_path / "blobs").rglob("*.pdf")}
    assert {p.name: p.read_bytes() for p in other_blobs.rglob("*.pdf")} == expected

    query = text("SELECT id, auth_subject, display_name FROM castudy.account ORDER BY id")
    items = text("SELECT to_jsonb(i) FROM castudy.item i ORDER BY id")
    with seeded.connect() as src, create_engine(target_url).connect() as dst:
        assert src.execute(query).all() == dst.execute(query).all()
        assert src.execute(items).all() == dst.execute(items).all()

    # Sequences continue after the restored rows.
    with Session(create_engine(target_url)) as session:
        old_max = session.execute(text("SELECT max(id) FROM castudy.account")).scalar_one()
        account = Account(auth_subject="auth0|second", display_name="Second")
        session.add(account)
        session.commit()
        assert account.id > old_max


def test_restore_over_empty_migrated_schema(
    snap: Path, target_url: str, database_url: str, tmp_path: Path
) -> None:
    upgrade(target_url)  # schema exists, no rows (apart from alembic_version)
    snapshot.restore_snapshot(snap, target_url, tmp_path / "b")
    assert _facts(target_url) == _facts(database_url)


def test_restore_refuses_target_with_rows(
    snap: Path, target_url: str, database_url: str, tmp_path: Path
) -> None:
    upgrade(target_url)
    engine = create_engine(target_url)
    with Session(engine) as session:
        session.add(Account(auth_subject="auth0|x", display_name="X"))
        session.commit()
    for yes in (False, True):  # --yes still refuses when accounts exist
        with pytest.raises(SnapshotError, match="refusing to overwrite"):
            snapshot.restore_snapshot(snap, target_url, tmp_path / "b", yes=yes)
    assert _facts(target_url)[0]["account"] == 1


def test_restore_yes_replaces_populated_schema_without_accounts(
    snap: Path, target_url: str, database_url: str, tmp_path: Path
) -> None:
    snapshot.restore_snapshot(snap, target_url, tmp_path / "b")
    engine = create_engine(target_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        conn.execute(text("DELETE FROM castudy.account"))
    with pytest.raises(SnapshotError, match="holds .* rows"):
        snapshot.restore_snapshot(snap, target_url, tmp_path / "b")
    snapshot.restore_snapshot(snap, target_url, tmp_path / "b", yes=True)
    assert _facts(target_url) == _facts(database_url)


def test_restore_and_trial_refuse_an_older_server(
    snap: Path, target_url: str, tmp_path: Path
) -> None:
    _edit_manifest(snap, lambda m: m.update(server_version_num=999999))
    with pytest.raises(SnapshotError, match="older than the snapshot's source"):
        snapshot.restore_snapshot(snap, target_url, tmp_path / "b")
    with pytest.raises(SnapshotError, match="older than the snapshot's source"):
        snapshot.verify_snapshot(snap, restore_into=target_url)
    engine = create_engine(target_url)
    with engine.connect() as conn:
        assert not snapshot._schema_exists(conn)
    engine.dispose()


def test_restore_refuses_head_mismatch(
    snap: Path, target_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("castudy.api.health.code_migration_head", lambda: "9999_other")
    with pytest.raises(SnapshotError, match="differs from this code's head"):
        snapshot.restore_snapshot(snap, target_url, tmp_path / "b")
    engine = create_engine(target_url)
    with engine.connect() as conn:
        assert not snapshot._schema_exists(conn)
    engine.dispose()


def test_restore_refuses_conflicting_blob_before_touching_database(
    snap: Path, target_url: str, tmp_path: Path
) -> None:
    root = tmp_path / "b"
    sha = hashlib.sha256(PAYLOADS[0]).hexdigest()
    clash = root / sha[:2] / sha[2:4] / f"{sha}.pdf"
    clash.parent.mkdir(parents=True)
    clash.write_bytes(b"different")
    with pytest.raises(SnapshotError, match="different content"):
        snapshot.restore_snapshot(snap, target_url, root)
    engine = create_engine(target_url)
    with engine.connect() as conn:
        assert not snapshot._schema_exists(conn)
    engine.dispose()
    assert clash.read_bytes() == b"different"


def test_restore_keeps_identical_existing_blobs(
    snap: Path, target_url: str, blob_root: Path
) -> None:
    snapshot.restore_snapshot(snap, target_url, blob_root)  # same store: all identical
    assert len(list(blob_root.rglob("*.pdf"))) == 3


def test_tampered_blob_fails_verify(snap: Path) -> None:
    tar = snap / "blobs.tar"
    raw = tar.read_bytes()
    assert PAYLOADS[1] in raw
    tar.write_bytes(raw.replace(PAYLOADS[1], b"%PDF-1.7 BETA page"))
    with pytest.raises(SnapshotError, match="does not match its hash"):
        snapshot.verify_snapshot(snap)


def test_edited_blob_count_fails_verify(snap: Path) -> None:
    _edit_manifest(snap, lambda m: m["blobs"].update(count=4))
    with pytest.raises(SnapshotError, match="Blob count mismatch"):
        snapshot.verify_snapshot(snap)


def test_edited_table_count_fails_trial_restore(snap: Path, target_url: str) -> None:
    _edit_manifest(snap, lambda m: m["tables"].update(account=5))
    snapshot.verify_snapshot(snap)  # files are intact
    with pytest.raises(SnapshotError, match="Row counts differ"):
        snapshot.verify_snapshot(snap, restore_into=target_url)


def test_wrong_dump_hash_fails_verify(snap: Path) -> None:
    _edit_manifest(snap, lambda m: m.update(db_dump_sha256="0" * 64))
    with pytest.raises(SnapshotError, match="db.dump hash mismatch"):
        snapshot.verify_snapshot(snap)


def test_cli(
    snap: Path, target_url: str, database_url: str, blob_root: Path, tmp_path: Path
) -> None:
    runner = CliRunner()
    out = tmp_path / "cli-out"
    result = runner.invoke(
        app,
        ["snapshot", "create", "--out", str(out), "--database-url", database_url,
         "--blob-root", str(blob_root)],
    )  # fmt: skip
    assert result.exit_code == 0, result.output
    assert Path(result.stdout.strip()).is_dir()
    result = runner.invoke(app, ["snapshot", "verify", str(snap), "--restore-into", target_url])
    assert result.exit_code == 0 and "trial restore matched" in result.stdout
    _edit_manifest(snap, lambda m: m.update(db_dump_sha256="0" * 64))
    result = runner.invoke(app, ["snapshot", "verify", str(snap)])
    assert result.exit_code == 1 and "hash mismatch" in result.output


def test_snapshot_names_the_baked_revision_without_git(monkeypatch: pytest.MonkeyPatch) -> None:
    from castudy.ops import snapshot

    monkeypatch.setenv("CASTUDY_REVISION", "a" * 40)
    assert snapshot._git_commit() == "a" * 40
    monkeypatch.setenv("CASTUDY_REVISION", "unknown")
    assert snapshot._git_commit() != "unknown"
