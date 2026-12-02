import json
from collections.abc import Iterator
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session
from typer.testing import CliRunner

from castudy.cli.main import app
from castudy.db.models import IngestRun
from castudy.settings import get_settings

runner = CliRunner()


@pytest.fixture
def env(
    engine: Engine, database_url: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Path]:
    monkeypatch.setenv("CASTUDY_DATABASE_URL", database_url)
    monkeypatch.setenv("CASTUDY_BLOB_ROOT", str(tmp_path / "blobs"))
    monkeypatch.setenv("CASTUDY_INBOX_ROOT", str(tmp_path / "inbox"))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_status_text_and_json(env: Path) -> None:
    result = runner.invoke(app, ["status"])
    assert result.exit_code == 0, result.output
    assert "awaiting owner MTP page/files" in result.output
    as_json = runner.invoke(app, ["status", "--json"])
    assert json.loads(as_json.output)["mtp"]["held"] == 0


def test_import_command(env: Path) -> None:
    inbox = env / "inbox"
    inbox.mkdir()
    pdf = pymupdf.open()
    pdf.new_page().insert_text((72, 72), "MOCK TEST PAPER SERIES II May 2027")
    (inbox / "mtp.pdf").write_bytes(pdf.tobytes())
    left = runner.invoke(app, ["import"])
    assert left.exit_code == 0 and "unresolved paper: mtp.pdf" in left.output
    done = runner.invoke(app, ["import", "--paper", "6", "--role", "answer"])
    assert done.exit_code == 0 and "imported: mtp.pdf" in done.output
    assert "MTP 2027-05: 1/12" in runner.invoke(app, ["status"]).output
    bad = runner.invoke(app, ["import", "--attempt", "May 2027"])
    assert bad.exit_code == 2


def test_fetch_rejects_unknown_category(env: Path) -> None:
    result = runner.invoke(app, ["fetch", "--category", "videos"])
    assert result.exit_code == 2 and "unknown videos" in result.output


def test_fetch_saved_page_without_parser_points_to_owner_doc(engine: Engine, env: Path) -> None:
    saved = env / "saved.html"
    saved.write_text("<html></html>")
    result = runner.invoke(app, ["fetch", "--discover-only", "--saved-page", str(saved)])
    assert result.exit_code == 2
    assert "docs/owner/mtp-access.md" in result.output
    with Session(engine) as session:
        run = session.scalars(select(IngestRun)).one()
        assert run.status == "failed" and run.trigger.startswith("caf2 fetch")
