import importlib.util
import json
import stat
from pathlib import Path
from types import ModuleType

import psycopg
import pytest
from psycopg.errors import ReadOnlySqlTransaction
from psycopg.rows import dict_row
from sqlalchemy.engine import make_url

from castudy.v1import.models import V1Export

SCHEMA = """
CREATE SCHEMA app; CREATE SCHEMA ref; CREATE SCHEMA ops;
CREATE TABLE ops.alembic_version (version_num text);
INSERT INTO ops.alembic_version VALUES ('v1head');
CREATE TABLE ref.paper (id text PRIMARY KEY, code text, name text);
CREATE TABLE ref.node (id text PRIMARY KEY, paper_id text, parent_id text, level text,
  name text, seq int, status text);
CREATE TABLE app.user_account (id int PRIMARY KEY, name text, email text, issuer text,
  subject text, status text);
CREATE TABLE app.settings (user_id int, target_attempt_id text, selected_paper_ids text[],
  exam_start_date date, hours_per_week numeric, minutes_per_subtopic int,
  revision_intervals int[]);
CREATE TABLE app.progress (user_id int, node_id text, status text, status_changed_at timestamptz,
  first_done_at timestamptz, last_revised_at timestamptz, verify_flag bool);
CREATE TABLE app.progress_event (id bigint, user_id int, node_id text, from_status text,
  to_status text, at timestamptz);
CREATE TABLE app.note (user_id int, node_id text, body text, updated_at timestamptz);
CREATE TABLE app.revision_event (id bigint, user_id int, node_id text, outcome text,
  at timestamptz);
CREATE TABLE app.mock_test (id bigint, user_id int, paper_id text, attempt_id text, label text,
  score numeric(5,1), max_score numeric(5,1), taken_on date, notes text);
CREATE TABLE app.study_session (id bigint, user_id int, node_id text, started_at timestamptz,
  ended_at timestamptz, minutes int);
INSERT INTO ref.paper VALUES ('s2023.P1', 'P1', 'Financial Reporting');
INSERT INTO ref.node VALUES ('n1', 's2023.P1', NULL, 'chapter', 'Leases', 1, 'active'),
  ('n2', 's2023.P1', 'n1', 'topic', 'Lessee', 1, 'active');
INSERT INTO app.user_account VALUES
  (1, 'Owner', 'o@example.test', 'https://x/', 'auth0|1', 'active'),
  (2, 'Other', NULL, NULL, 'auth0|2', 'disabled');
INSERT INTO app.settings VALUES
  (1, '2027-05', '{s2023.P1}', '2027-05-02', 20.0, 45, '{3,7,21,60}');
INSERT INTO app.progress VALUES (1, 'n2', 'done', now(), now(), NULL, false),
  (2, 'n1', 'done', now(), now(), NULL, false);
INSERT INTO app.progress_event VALUES (1, 1, 'n2', NULL, 'done', now());
INSERT INTO app.note VALUES (1, 'n2', 'a note', now());
INSERT INTO app.revision_event VALUES (1, 1, 'n2', 'ok', now());
INSERT INTO app.mock_test VALUES (1, 1, 's2023.P1', NULL, 'M1', 52.5, 100.0, '2026-11-15', NULL);
INSERT INTO app.study_session VALUES (1, 1, 'n2', now(), now(), 30);
"""


def _load() -> ModuleType:
    path = Path(__file__).parents[2] / "scripts" / "v1_export.py"
    spec = importlib.util.spec_from_file_location("v1_export", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def v1_url(database_url: str) -> str:
    plain = make_url(database_url).set(drivername="postgresql").render_as_string(False)
    with psycopg.connect(plain, autocommit=True) as conn:
        conn.execute(SCHEMA)  # type: ignore[arg-type]
    return database_url  # a SQLAlchemy-style URL: the script strips "+psycopg"


def test_export_shape_and_file_mode(v1_url: str, tmp_path: Path) -> None:
    module = _load()
    out = tmp_path / "v1.json"
    module.main(["--database-url", v1_url, "--out", str(out)])
    assert stat.S_IMODE(out.stat().st_mode) == 0o600
    data = json.loads(out.read_text())
    assert data["format"] == "castudy-v1-export/1"
    assert data["source"]["alembic_revision"] == "v1head"
    assert data["user"]["subject"] == "auth0|1"
    assert data["counts"] == {
        "progress": 1,  # the other user's row is not exported
        "progress_events": 1,
        "notes": 1,
        "revision_events": 1,
        "mock_tests": 1,
        "study_sessions": 1,
        "papers": 1,
        "nodes": 2,
    }
    assert data["mock_tests"][0]["score"] == 52.5
    assert data["settings"]["selected_paper_ids"] == ["s2023.P1"]
    V1Export.model_validate(data)  # the importer accepts exactly this shape


def test_several_active_users_need_user_id(v1_url: str, tmp_path: Path) -> None:
    module = _load()
    plain = make_url(v1_url).set(drivername="postgresql").render_as_string(False)
    with psycopg.connect(plain, autocommit=True) as conn:
        conn.execute("UPDATE app.user_account SET status = 'active'")
    with pytest.raises(SystemExit, match="choose one with --user-id"):
        module.main(["--database-url", v1_url, "--out", str(tmp_path / "x.json")])
    module.main(["--database-url", v1_url, "--out", str(tmp_path / "x.json"), "--user-id", "2"])
    assert json.loads((tmp_path / "x.json").read_text())["user"]["id"] == 2


def test_export_transaction_is_read_only(v1_url: str) -> None:
    module = _load()
    plain = make_url(v1_url).set(drivername="postgresql").render_as_string(False)
    with psycopg.connect(plain, row_factory=dict_row) as conn:
        module.build_export(conn, None)
        assert conn.execute("SHOW transaction_read_only").fetchone() == {
            "transaction_read_only": "on"
        }
        with pytest.raises(ReadOnlySqlTransaction):
            conn.execute("UPDATE app.note SET body = 'changed'")
        conn.rollback()
        assert conn.execute("SELECT body FROM app.note").fetchone() == {"body": "a note"}
