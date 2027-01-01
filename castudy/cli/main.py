"""`caf2` command line."""

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from castudy import __version__
from castudy.acquire.client import PoliteClient
from castudy.acquire.download import FetchOutcome, run_fetch
from castudy.acquire.importer import Overrides, import_inbox
from castudy.acquire.models import CATEGORIES
from castudy.acquire.report import build_report, render_text
from castudy.db import migrate
from castudy.extract.golden import check_all as golden_check_all
from castudy.extract.golden import record as golden_record
from castudy.extract.process import ProcessConfig, process_unit
from castudy.extract.report import (
    attention_list,
    extraction_summary,
    render_attention,
    render_summary,
)
from castudy.extract.run import ensure_vocabulary, load_docrefs, run_extract
from castudy.extract.units import build_units
from castudy.ops import snapshot as snapshot_ops
from castudy.settings import get_settings
from castudy.sheets import cli as sheets_cli
from castudy.store.blob_store import BlobStore

app = typer.Typer(no_args_is_help=True, help="CA Study Guide 2.0")
db_app = typer.Typer(no_args_is_help=True, help="Database schema commands")
app.add_typer(db_app, name="db")
golden_app = typer.Typer(no_args_is_help=True, help="Golden-set regression checks")
app.add_typer(golden_app, name="golden")
labels_app = typer.Typer(no_args_is_help=True, help="Golden concept labels (B3)")
app.add_typer(labels_app, name="golden-labels")
snapshot_app = typer.Typer(no_args_is_help=True, help="Content and account snapshots (D1)")
app.add_typer(snapshot_app, name="snapshot")
content_app = typer.Typer(
    no_args_is_help=True, help="Content packs: manual tags between databases (R1)"
)
app.add_typer(content_app, name="content")
app.add_typer(sheets_cli.app, name="sheets")


@contextmanager
def _snapshot_errors() -> Iterator[None]:
    try:
        yield
    except snapshot_ops.SnapshotError as exc:
        typer.echo(f"snapshot: {exc}", err=True)
        raise typer.Exit(1) from exc


@snapshot_app.command("create")
def snapshot_create(
    out: Annotated[Path, typer.Option(help="Parent directory for the snapshot.")],
    database_url: Annotated[str | None, typer.Option(help="Default: settings.")] = None,
    blob_root: Annotated[Path | None, typer.Option(help="Default: settings.")] = None,
) -> None:
    """Dump the castudy schema and the blob store into a new snapshot directory."""
    settings = get_settings()
    with _snapshot_errors():
        path = snapshot_ops.create_snapshot(
            database_url or settings.database_url, blob_root or settings.blob_root, out
        )
    typer.echo(str(path))


@snapshot_app.command("verify")
def snapshot_verify(
    snapshot: Annotated[Path, typer.Argument(help="Snapshot directory.")],
    restore_into: Annotated[
        str | None, typer.Option(help="Restore into this empty database and compare counts.")
    ] = None,
) -> None:
    """Check a snapshot's hashes and blobs, and optionally a trial restore."""
    with _snapshot_errors():
        manifest = snapshot_ops.verify_snapshot(snapshot, restore_into)
    blobs = manifest["blobs"]
    typer.echo(
        f"OK {snapshot.name}: {len(manifest['tables'])} tables, {blobs['count']} blobs, "
        f"head {manifest['alembic_head']}" + (", trial restore matched" if restore_into else "")
    )


@snapshot_app.command("restore")
def snapshot_restore(
    snapshot: Annotated[Path, typer.Argument(help="Snapshot directory.")],
    database_url: Annotated[str, typer.Option(help="Target database.")],
    blob_root: Annotated[Path, typer.Option(help="Target blob store.")],
    yes: Annotated[bool, typer.Option(help="Replace a populated schema with no accounts.")] = False,
) -> None:
    """Restore a snapshot into an empty target (never overwrites accounts)."""
    with _snapshot_errors():
        manifest = snapshot_ops.restore_snapshot(snapshot, database_url, blob_root, yes=yes)
    typer.echo(f"Restored {snapshot.name} at head {manifest['alembic_head']}; counts match")


@app.command()
def version() -> None:
    """Print the castudy version."""
    typer.echo(__version__)


@db_app.command("upgrade")
def db_upgrade(revision: str = typer.Argument("head")) -> None:
    """Apply migrations up to REVISION (default: head)."""
    migrate.upgrade(get_settings().database_url, revision)
    typer.echo(f"Database upgraded to {revision}")


@db_app.command("downgrade")
def db_downgrade(revision: str = typer.Argument(..., help="Target, e.g. 0005_study_api")) -> None:
    """Undo migrations down to REVISION (a release rollback, run with the newer image)."""
    migrate.downgrade(get_settings().database_url, revision)
    typer.echo(f"Database downgraded to {revision}")


@contextmanager
def _session(database_url: str) -> Iterator[Session]:
    engine = create_engine(database_url)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def _check_categories(categories: list[str] | None) -> list[str] | None:
    if not categories:
        return None
    unknown = sorted(set(categories) - set(CATEGORIES))
    if unknown:
        raise typer.BadParameter(
            f"unknown {', '.join(unknown)}; choose from {', '.join(CATEGORIES)}",
            param_hint="--category",
        )
    return categories


@app.command()
def fetch(
    discover_only: Annotated[
        bool, typer.Option("--discover-only", help="Only update the manifest.")
    ] = False,
    category: Annotated[
        list[str] | None,
        typer.Option("--category", help="Limit the manifest update and downloads (repeatable)."),
    ] = None,
    limit: Annotated[int | None, typer.Option("--limit", min=0, help="Cap file requests.")] = None,
    recheck: Annotated[
        bool,
        typer.Option("--recheck", help="Also re-check files already held (304s; ~20 min)."),
    ] = False,
    saved_page: Annotated[
        list[Path] | None,
        typer.Option("--saved-page", exists=True, dir_okay=False, help="Owner-saved page."),
    ] = None,
) -> None:
    """Discover ICAI publications, update the manifest and download in-scope files.

    This is the only command that touches the network (ICAI, through one polite client).
    """
    categories = _check_categories(category)
    settings = get_settings()
    trigger = " ".join(
        [
            "caf2 fetch",
            *(["--discover-only"] if discover_only else []),
            *(f"--category {name}" for name in categories or ()),
            *([f"--limit {limit}"] if limit is not None else []),
            *(["--recheck"] if recheck else []),
            *(f"--saved-page {path.name}" for path in saved_page or ()),
        ]
    )
    with PoliteClient() as client, _session(settings.database_url) as session:
        try:
            outcome = run_fetch(
                client,
                session,
                BlobStore(settings.blob_root),
                trigger=trigger,
                discover_only=discover_only,
                categories=categories,
                limit=limit,
                recheck=recheck,
                saved_pages=saved_page or (),
            )
        except NotImplementedError as exc:
            typer.echo(f"Cannot read saved page: {exc}. See docs/owner/mtp-access.md.", err=True)
            raise typer.Exit(2) from exc
    typer.echo(fetch_summary(outcome))


def fetch_summary(outcome: FetchOutcome) -> str:
    found = outcome.discovery
    lines = [
        f"Run {outcome.run_id} {outcome.status}: {len(found.pages)} pages,"
        f" {len(found.unrouted)} unrouted, {len(found.page_errors)} page errors,"
        f" {len(found.links)} links, {found.rows_inserted} rows inserted,"
        f" {found.rows_changed} rows changed, {len(found.conflicts)} conflicts",
    ]
    if outcome.downloads is not None:
        got = outcome.downloads
        lines.append(
            f"Downloads: {got.new} new, {got.changed} changed, {got.unchanged} unchanged,"
            f" {got.not_modified} not modified, {len(got.failed)} failed"
        )
    lines += [f"  page error: {error.url}: {error.error}" for error in found.page_errors]
    return "\n".join(lines)


@app.command()
def status(
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead.")] = False,
) -> None:
    """Print the completeness report (database only, no network)."""
    from castudy.concepts.report import concepts_summary, render_concepts

    with _session(get_settings().database_url) as session:
        report = build_report(session)
        extraction = extraction_summary(session)
        concepts = concepts_summary(session)
    if as_json:
        data = report.as_json() | {"extraction": extraction.as_json(), "concepts": concepts}
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        text = render_text(report) + render_summary(extraction) + render_concepts(concepts)
        typer.echo(text, nl=False)


@app.command("import")
def import_(
    inbox: Annotated[
        Path | None, typer.Option("--inbox", help="Default: settings inbox_root.")
    ] = None,
    paper: Annotated[int | None, typer.Option("--paper", min=1, max=6)] = None,
    series: Annotated[int | None, typer.Option("--series", min=1, max=2)] = None,
    attempt: Annotated[str | None, typer.Option("--attempt", help="YYYY-MM")] = None,
    role: Annotated[str | None, typer.Option("--role", help="question or answer")] = None,
) -> None:
    """Import MTP PDFs the owner downloaded into the inbox (docs/owner/mtp-access.md)."""
    if attempt is not None and not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", attempt):
        raise typer.BadParameter("expected YYYY-MM", param_hint="--attempt")
    if role not in (None, "question", "answer"):
        raise typer.BadParameter("expected question or answer", param_hint="--role")
    settings = get_settings()
    folder = inbox or settings.inbox_root
    if not folder.is_dir():
        raise typer.BadParameter(f"{folder} is not a directory", param_hint="--inbox")
    overrides = Overrides(
        paper=paper,
        series=2 if series == 2 else 1 if series == 1 else None,
        attempt=attempt,
        role="answer" if role == "answer" else "question" if role == "question" else None,
    )
    with _session(settings.database_url) as session:
        result = import_inbox(session, BlobStore(settings.blob_root), folder, overrides)
    typer.echo(
        f"Imported {len(result.imported)}, already imported {len(result.already)},"
        f" unresolved {len(result.unresolved)}, invalid {len(result.invalid)}"
    )
    for name in result.imported:
        typer.echo(f"  imported: {name}")
    for name in result.already:
        typer.echo(f"  already imported (no-op): {name}")
    for name, missing in result.unresolved.items():
        typer.echo(f"  left in inbox, unresolved {', '.join(missing)}: {name}")
    for name, reason in result.invalid.items():
        typer.echo(f"  left in inbox, invalid: {name}: {reason}")


@app.command()
def extract(
    category: Annotated[
        list[str] | None,
        typer.Option("--category", help="Only units containing this category (repeatable)."),
    ] = None,
    document: Annotated[
        str | None, typer.Option("--document", help="Only the unit containing this SHA-256.")
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Re-extract even when nothing changed.")
    ] = False,
    jobs: Annotated[int | None, typer.Option("--jobs", min=1, help="Worker processes.")] = None,
) -> None:
    """Extract items from every new or changed document (offline; never touches ICAI)."""
    categories = _check_categories(category)
    settings = get_settings()
    trigger = " ".join(
        [
            "caf2 extract",
            *(f"--category {c}" for c in categories or ()),
            *([f"--document {document[:12]}"] if document else []),
            *(["--force"] if force else []),
        ]
    )
    with _session(settings.database_url) as session:
        outcome = run_extract(
            session,
            blob_root=settings.blob_root,
            cache_root=settings.cache_root,
            trigger=trigger,
            categories=categories,
            document=document,
            force=force,
            jobs=jobs,
            progress=lambda message: typer.echo(f"  {message}", err=True),
        )
    data = outcome.as_json()
    items = data["items"]
    assert isinstance(items, dict)
    typer.echo(
        f"Run {outcome.run_id}: {outcome.units} units extracted, {outcome.skipped} unchanged,"
        f" {outcome.pages} pages ({outcome.ocr_pages} OCR) in {outcome.seconds:.0f}s"
    )
    typer.echo("Documents: " + ", ".join(f"{k} {v}" for k, v in sorted(outcome.outcomes.items())))
    typer.echo(
        f"Items: {items['inserted']} inserted, {items['updated']} updated,"
        f" {items['unchanged']} unchanged, {len(outcome.deleted)} deleted;"
        f" {items['published']} published, {items['attention']} attention"
    )
    for line in outcome.deleted:
        typer.echo(f"  deleted (vanished on re-extraction): {line}")
    for line in outcome.failed:
        typer.echo(f"  failed: {line}")


@app.command()
def attention(
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON instead.")] = False,
) -> None:
    """The needs-attention list: documents and items with the failing checks."""
    with _session(get_settings().database_url) as session:
        entries = attention_list(session)
    if as_json:
        typer.echo(json.dumps([e.__dict__ for e in entries], indent=2, ensure_ascii=False))
    else:
        typer.echo(render_attention(entries), nl=False)


def _process_config() -> ProcessConfig:
    settings = get_settings()
    vocabulary_path = settings.cache_root / "vocabulary.txt"
    from castudy.extract.pages import load_vocabulary

    return ProcessConfig(
        blob_root=settings.blob_root,
        ocr_cache=settings.cache_root / "ocr",
        vocabulary=load_vocabulary(vocabulary_path) if vocabulary_path.exists() else None,
    )


@golden_app.command("check")
def golden_check() -> None:
    """Re-extract every golden unit from the blobs and compare (no database needed)."""
    reports = golden_check_all(_process_config())
    failed = 0
    for report in reports:
        if report.skipped:
            typer.echo(f"SKIP {report.path}: {report.skipped}")
        elif report.differences:
            failed += 1
            typer.echo(f"FAIL {report.path}: {len(report.differences)} differences")
            for diff in report.differences[:20]:
                typer.echo(f"    {diff}")
        else:
            typer.echo(f"ok   {report.path}")
    typer.echo(f"{len(reports)} golden files, {failed} failed")
    if failed:
        raise typer.Exit(1)


@golden_app.command("record")
def golden_record_cmd(
    document: Annotated[str, typer.Option("--document", help="SHA-256 of the unit's primary.")],
    verified: Annotated[
        str, typer.Option("--verified", help="How the items were verified (kept in the file).")
    ],
) -> None:
    """Record a golden file for a unit after verifying its items against the renders."""
    settings = get_settings()
    with _session(settings.database_url) as session:
        docs = load_docrefs(session)
    ensure_vocabulary(docs, settings.blob_root, settings.cache_root, 4)
    units = [u for u in build_units(docs) if u.primary.sha256 == document]
    if not units:
        raise typer.BadParameter("no unit has this document as primary", param_hint="--document")
    path = golden_record(process_unit(units[0], _process_config()), verified)
    typer.echo(f"wrote {path} (full text under data/golden/)")


@app.command()
def preview(
    family: Annotated[
        str | None, typer.Option("--family", help="Every unit of this family (summary).")
    ] = None,
    document: Annotated[
        str | None, typer.Option("--document", help="One unit by any member's SHA-256 (detail).")
    ] = None,
    jobs: Annotated[int | None, typer.Option("--jobs", min=1)] = None,
    out: Annotated[
        Path | None,
        typer.Option("--out", help="Also write full results as JSON (keep under data/)."),
    ] = None,
) -> None:
    """Run extraction without writing anything (reads the manifest; for extractor work)."""
    from castudy.extract.preview import preview_units

    if (family is None) == (document is None):
        raise typer.BadParameter("give exactly one of --family or --document")
    settings = get_settings()
    with _session(settings.database_url) as session:
        docs = load_docrefs(session)
    units = [
        u
        for u in build_units(docs)
        if (family and u.family == family)
        or (document and document in {d.sha256 for d in u.documents})
    ]
    if not units:
        raise typer.BadParameter("no matching unit")
    typer.echo(
        preview_units(units, _process_config(), jobs=jobs, detail=document is not None, out=out),
        nl=False,
    )


@app.command()
def concepts(
    paper: Annotated[
        list[int] | None, typer.Option("--paper", min=1, max=6, help="Only these papers.")
    ] = None,
) -> None:
    """Build the concept trees, citation rules and weightages (offline, idempotent)."""
    from castudy.concepts.run import PAPERS, run_concepts

    papers = tuple(sorted(set(paper))) if paper else PAPERS
    trigger = " ".join(["caf2 concepts", *(f"--paper {p}" for p in papers if paper)])
    with _session(get_settings().database_url) as session:
        outcome = run_concepts(
            session,
            trigger=trigger,
            papers=papers,
            progress=lambda message: typer.echo(f"  {message}", err=True),
        )
    typer.echo(f"Run {outcome.run_id}: {len(outcome.trees)} trees in {outcome.seconds:.1f}s")
    for number, tree in sorted(outcome.trees.items()):
        typer.echo(
            f"  P{number}: {tree['nodes']}; inserted {tree['inserted']}, updated"
            f" {tree['updated']}, unchanged {tree['unchanged']}, deleted {len(tree['deleted'])},"  # type: ignore[arg-type]
            f" kept vanished {len(tree['kept_vanished'])}"  # type: ignore[arg-type]
        )
    typer.echo(f"Rules: {outcome.rules}")
    for line in outcome.unexplained_files:
        typer.echo(f"  unexplained file: {line}")
    for line in outcome.weightage_problems:
        typer.echo(f"  weightage: {line}")
    typer.echo(f"{len(outcome.warnings)} tree warnings (see the run report)")


@app.command()
def tag(
    family: Annotated[
        list[str] | None, typer.Option("--family", help="Only items of this category.")
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Rewrite tags even when signatures match.")
    ] = False,
) -> None:
    """Tag every published item through the cascade and report the golden-label metrics."""
    from castudy.concepts.links import after_tags
    from castudy.concepts.metrics import render
    from castudy.concepts.run import run_tag

    families = _check_categories(family)
    trigger = " ".join(
        ["caf2 tag", *(f"--family {f}" for f in families or ()), *(["--force"] if force else [])]
    )
    with _session(get_settings().database_url) as session:
        outcome = run_tag(
            session,
            trigger=trigger,
            families=families,
            force=force,
            progress=lambda message: typer.echo(f"  {message}", err=True),
            after_tags=after_tags,
        )
    tags = outcome.tags
    typer.echo(
        f"Run {outcome.run_id}: {outcome.items} items in {outcome.seconds:.0f}s;"
        f" {tags['changed']} changed, {tags['unchanged']} unchanged; tagged {tags['tagged']},"
        f" leftover {tags['leftover']}"
    )
    typer.echo(f"Primary methods: {tags['methods']}")
    for key, value in outcome.extra.items():
        typer.echo(f"{key}: {value if not isinstance(value, list) else len(value)}")
    if outcome.scored is not None:
        typer.echo(render(outcome.scored), nl=False)
    if outcome.previous:
        typer.echo(f"  previous run overall: {outcome.previous}")


@app.command()
def analyse(
    paper: Annotated[
        list[int] | None, typer.Option("--paper", min=1, max=6, help="Only this paper.")
    ] = None,
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Compute and report, then roll back.")
    ] = False,
) -> None:
    """Rebuild the exam analysis tables (slots, marks, links, comments) in one transaction."""
    from castudy.analysis.common import ANALYSE_TRIGGER
    from castudy.analysis.run import run_analyse

    trigger = " ".join(
        [
            ANALYSE_TRIGGER,
            *(f"--paper {p}" for p in paper or ()),
            *(["--dry-run"] if dry_run else []),
        ]
    )
    with _session(get_settings().database_url) as session:
        outcome = run_analyse(
            session, papers=frozenset(paper) if paper else None, dry_run=dry_run, trigger=trigger
        )
    head = "Dry run (rolled back)" if outcome.run_id is None else f"Run {outcome.run_id}"
    typer.echo(f"{head}: rule_version {outcome.report['rule_version']}")
    for number, row in outcome.report["papers"].items():
        typer.echo(
            f"  P{number}: {row['attempts']} attempts, {row['slots']} slots,"
            f" {row['leaves']} leaves,"
            f" {row['attributed_pct']}% of marks attributed, {row['not_counted']} not counted;"
            f" links {row['links']}; comments {row['comments']['comments']}"
            f" ({row['comments']['question_level']} at question level)"
        )


@labels_app.command("check")
def golden_labels_check() -> None:
    """Validate the committed golden labels against the stored concept tree."""
    from sqlalchemy import select

    from castudy.concepts.golden import load_labels, validate
    from castudy.db.models import Concept

    labels = load_labels()
    with _session(get_settings().database_url) as session:
        known = set(session.scalars(select(Concept.path)))
    problems = validate(labels, known or None)
    decided = sum(label.decided for label in labels)
    typer.echo(f"{len(labels)} labels ({decided} decided), {len(problems)} problems")
    for problem in problems[:50]:
        typer.echo(f"  {problem}")
    if problems:
        raise typer.Exit(1)


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Bind address (dev default: all interfaces).")] = (
        "0.0.0.0"
    ),
    port: Annotated[int, typer.Option(help="Port.")] = 8000,
    reload: Annotated[bool, typer.Option(help="Reload on code changes.")] = False,
    proxy_headers: Annotated[
        bool, typer.Option(help="Trust X-Forwarded-* from --forwarded-allow-ips (production).")
    ] = False,
    forwarded_allow_ips: Annotated[
        str, typer.Option(help="Comma-separated proxy addresses or networks to trust.")
    ] = "127.0.0.1",
) -> None:
    """Serve the API and the web app. Production (D1) runs `--host 0.0.0.0 --port 8800
    --proxy-headers` inside the container, published only on the host's 127.0.0.1."""
    import uvicorn

    uvicorn.run(
        "castudy.api.app:create_app",
        factory=True,
        host=host,
        port=port,
        reload=reload,
        proxy_headers=proxy_headers,
        forwarded_allow_ips=forwarded_allow_ips,
    )


@app.command("api-schema")
def api_schema(
    write: Annotated[bool, typer.Option("--write", help="Rewrite docs/api/openapi.json.")] = False,
) -> None:
    """Print the OpenAPI schema, or rewrite the committed snapshot (integrator only)."""
    from castudy.api.app import create_app
    from castudy.settings import Settings

    schema = json.dumps(create_app(Settings(env="test")).openapi(), indent=2, sort_keys=True)
    if write:
        target = Path(__file__).parents[2] / "docs" / "api" / "openapi.json"
        target.write_text(schema + "\n")
        typer.echo(f"wrote {target}")
    else:
        typer.echo(schema)


@app.command()
def backfill(
    citations: Annotated[
        bool, typer.Option("--citations", help="Fill item_citation for search.")
    ] = False,
    blueprints: Annotated[
        bool, typer.Option("--blueprints", help="Fill document max_marks/choices for mocks.")
    ] = False,
) -> None:
    """Fill B4 columns on data extracted and tagged earlier (no re-extract, no re-tag)."""
    if not (citations or blueprints):
        raise typer.BadParameter("give --citations and/or --blueprints")
    with _session(get_settings().database_url) as session:
        if citations:
            from castudy.concepts.run import run_citations

            added, removed = run_citations(session)
            typer.echo(f"item_citation: {added} added, {removed} removed")
        if blueprints:
            from castudy.practice.backfill import backfill_blueprints

            counts = backfill_blueprints(
                session, _process_config(), progress=lambda m: typer.echo(f"  {m}", err=True)
            )
            typer.echo(f"blueprints: {dict(counts)}")


@app.command("import-v1")
def import_v1_command(
    file: Annotated[Path, typer.Argument(help="Export from scripts/v1_export.py.")],
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Report only; write nothing.")] = False,
    subject: Annotated[
        str | None, typer.Option(help="v2 account auth_subject (default: the export user's).")
    ] = None,
    report: Annotated[Path, typer.Option(help="Where to write the import report.")] = Path(
        "data/v1/import-report.json"
    ),
) -> None:
    """Import a v1 export (progress, revisions, notes, mocks, settings) into v2."""
    from castudy.v1import.importer import ImportCheckError, import_v1
    from castudy.v1import.models import load_export
    from castudy.v1import.verify import verify

    export = load_export(file)
    with _session(get_settings().database_url) as session:
        try:
            summary = import_v1(
                session, export, subject=subject, dry_run=dry_run, report_path=report
            )
        except ImportCheckError as error:
            typer.echo(f"FAILED: {error} (report: {report})", err=True)
            raise typer.Exit(1) from error
        mismatches = [] if dry_run else verify(session, export, subject)
    for name, table in summary.report["tables"].items():
        typer.echo(
            f"{name}: exported {table['exported']}, imported {table['imported']}, "
            f"skipped {sum(table['skipped'].values())}, already {table['already']}"
        )
    typer.echo(f"nodes used, by mapping: {summary.report['nodes_used_by_data']}")
    typer.echo(f"{'dry run, nothing written' if dry_run else 'imported'}; report {report}")
    for line in mismatches:
        typer.echo(f"MISMATCH {line}", err=True)
    if mismatches:
        raise typer.Exit(1)


@content_app.command("export")
def content_export(
    out: Annotated[Path, typer.Option("--out", help="Pack file to write (keep it out of git).")],
) -> None:
    """Write what a target cannot rebuild (manual tags, published sheets) by natural keys."""
    from castudy.content.pack import export_pack

    with _session(get_settings().database_url) as session:
        pack = export_pack(session)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(pack.model_dump_json(indent=1))
    typer.echo(f"Wrote {out}: {len(pack.manual_tags)} manual tags, {len(pack.sheets)} sheets")


@content_app.command("import")
def content_import(
    pack_file: Annotated[Path, typer.Argument(exists=True, dir_okay=False)],
    dry_run: Annotated[
        bool, typer.Option("--dry-run", help="Resolve and report, then roll back.")
    ] = False,
) -> None:
    """Apply a pack in one transaction. Unresolved keys fail it; the target's own picks stay."""
    from datetime import UTC, datetime

    from castudy.content.pack import Pack, import_pack, record_import

    pack = Pack.model_validate_json(pack_file.read_text())
    started = datetime.now(UTC)
    with _session(get_settings().database_url) as session:
        report = import_pack(session, pack)
        out = report.as_json()
        tags, sheets = out["manual_tags"], out["sheets"]
        typer.echo(
            f"manual tags: {tags['applied']} applied, {tags['unchanged']} unchanged,"
            f" {tags['replaced']} replaced,"
            f" {len(tags['kept_target'])} kept (target has its own pick),"
            f" {len(tags['unresolved'])} unresolved"
        )
        typer.echo(
            f"sheets: {sheets['applied']} applied, {sheets['unchanged']} unchanged,"
            f" {sheets['replaced']} replaced ({sheets['flags_dropped']} block flags dropped),"
            f" {len(sheets['unresolved'])} unresolved"
        )
        for line in tags["kept_target"]:
            typer.echo(f"  kept: {line}")
        for line in (*tags["unresolved"], *sheets["unresolved"]):
            typer.echo(f"  unresolved: {line}", err=True)
        if report.failed or dry_run:
            session.rollback()
            if report.failed and not dry_run:
                record_import(session, report, started, status="failed")
                session.commit()
                raise typer.Exit(1)
            typer.echo("Dry run: rolled back" if dry_run else "")
            return
        run = record_import(session, report, started)
        session.commit()
        typer.echo(f"Run {run.id}: committed")
