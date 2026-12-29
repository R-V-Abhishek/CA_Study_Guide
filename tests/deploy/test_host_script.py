# ruff: noqa: E501
"""Drive deploy/castudy2-host against a fake root and stub executables (docker, tailscale, ...).

Nothing here touches a real host: every path is redirected with CASTUDY2_* variables and every external
tool is a stub on PATH that logs its argv.
"""

import json
import os
import re
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "deploy" / "castudy2-host"
UNITS = REPO / "deploy" / "systemd"

NEW = "castudy2-snapshot-20261212T000000Z-abc1234"
V1_PATH = re.compile(r"/(srv|opt|etc)/caf(/|\s|$)")

SERVE_V1 = {
    "Web": {
        "caf-home.tailf901d2.ts.net:443": {"Handlers": {"/": {"Proxy": "http://127.0.0.1:8788"}}}
    }
}

STUB = r"""#!/bin/sh
name=$(basename "$0")
echo "$name $*" >> "$STUB_LOG"
case "$name" in
  tailscale)
    case "$*" in
      "serve status --json") cat "$STUB_TS_STATUS" ;;
      "status --json") echo '{"Self":{"DNSName":"caf-home.tailf901d2.ts.net."}}' ;;
    esac ;;
  curl) echo '{"status":"ok","api_version":"1.4.0","migration":"head"}' ;;
  systemctl) exit 0 ;;
  flock|chown) exit 0 ;;
  sha256sum) exec shasum -a 256 "$@" ;;
  age)
    while [ $# -gt 0 ]; do
      if [ "$1" = -o ]; then out=$2; fi
      shift
    done
    cat > /dev/null
    echo encrypted > "$out" ;;
  docker)
    case "$*" in
      *"--restore-into"*) [ -n "$STUB_FAIL_VERIFY" ] && exit 3 ;;
      *"snapshot create"*) mkdir -p "$STUB_BACKUPS/$STUB_NEW_SNAPSHOT" && echo x > "$STUB_BACKUPS/$STUB_NEW_SNAPSHOT/db.dump" ;;
      "image inspect"*) echo "$STUB_IMAGE_ID" ;;
      *" exec "*) echo "$STUB_ACCOUNTS" ;;
    esac ;;
esac
exit 0
"""


class Host:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.root = tmp / "srv-castudy2"
        self.opt = tmp / "opt-castudy2"
        self.etc = tmp / "etc-castudy2"
        self.v1 = tmp / "v1-srv"
        self.bin = tmp / "bin"
        self.log = tmp / "stub.log"
        self.ts_status = tmp / "ts-status.json"
        for path in (self.root, self.opt / "releases", self.etc, self.v1 / "backups", self.bin):
            path.mkdir(parents=True)
        (self.root / "backups").mkdir()
        (self.etc / "compose.env").write_text("CASTUDY2_IMAGE=castudy2:test\n")
        self.ts_status.write_text(json.dumps(SERVE_V1))
        self.log.write_text("")
        for name in (
            "docker",
            "tailscale",
            "systemctl",
            "curl",
            "flock",
            "chown",
            "age",
            "sha256sum",
        ):
            stub = self.bin / name
            stub.write_text(STUB)
            stub.chmod(0o755)

    @property
    def receipt_path(self) -> Path:
        return self.root / "installation.json"

    def receipt(self) -> dict[str, object]:
        data: dict[str, object] = json.loads(self.receipt_path.read_text())
        return data

    def write_receipt(self, data: dict[str, object]) -> None:
        self.receipt_path.write_text(json.dumps(data))

    def logged(self) -> str:
        return self.log.read_text()

    def run(self, *args: str, euid: int = 1000, **extra: str) -> subprocess.CompletedProcess[str]:
        env = {
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "HOME": str(self.tmp),
            "CASTUDY2_ROOT": str(self.root),
            "CASTUDY2_OPT": str(self.opt),
            "CASTUDY2_ETC": str(self.etc),
            "CASTUDY2_V1_SRV": str(self.v1),
            "CASTUDY2_SYSTEMD_DIR": str(self.tmp / "systemd"),
            "CASTUDY2_EUID": str(euid),
            "CASTUDY2_MIN_FREE_KB": "1",
            "CASTUDY2_MIN_LOAD_KB": "1",
            "CASTUDY2_DNS_NAME": "caf-home.tailf901d2.ts.net",
            "CASTUDY2_USER": os.environ.get("USER", "nobody"),
            "STUB_LOG": str(self.log),
            "STUB_TS_STATUS": str(self.ts_status),
            "STUB_BACKUPS": str(self.root / "backups"),
            "STUB_NEW_SNAPSHOT": "castudy2-snapshot-20261212T000000Z-abc1234",
            "STUB_IMAGE_ID": "sha256:feed",
            "STUB_ACCOUNTS": "0",
        }
        env.update(extra)
        return subprocess.run(
            [str(SCRIPT), *args], env=env, capture_output=True, text=True, check=False
        )


@pytest.fixture
def host(tmp_path: Path) -> Host:
    return Host(tmp_path)


def ready_receipt(host: Host) -> None:
    host.write_receipt(
        {
            "version": "0.4.0",
            "restore": {"snapshot": "castudy2-snapshot-A", "at": "2026-12-12T10:00:00Z"},
            "recovery": {
                "passed": True,
                "snapshot": "castudy2-snapshot-B",
                "at": "2026-12-12T11:00:00Z",
            },
        }
    )


def fresh_v1_backup(host: Host) -> Path:
    backup = host.v1 / "backups" / "caf_20261212_1_2_abc"
    backup.mkdir()
    return backup


# --- shape of the tool ---


def test_script_is_executable_strict_bash() -> None:
    text = SCRIPT.read_text()
    assert os.access(SCRIPT, os.X_OK)
    assert text.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in text


def test_v1_paths_appear_only_in_activate(host: Host) -> None:
    """V1_SRV (v1's tree) is read in `activate` only (to validate the v1 backup); nothing writes to it."""
    lines = SCRIPT.read_text().splitlines()
    inside = False
    for number, line in enumerate(lines, 1):
        if line.startswith("cmd_activate()"):
            inside = True
        elif inside and line.startswith("}"):
            inside = False
        if ("V1_SRV" in line or V1_PATH.search(line)) and not inside:
            assert "V1_SRV=${CASTUDY2_V1_SRV" in line or line.lstrip().startswith("#"), (
                number,
                line,
            )


def test_unit_files() -> None:
    service = (UNITS / "castudy2.service").read_text()
    assert (
        "-p castudy2 --env-file /etc/castudy2/compose.env -f /opt/castudy2/current/compose.yml"
        in service
    )
    assert "up -d --wait" in service and "db app" in service and "User=cafdeploy" in service
    assert "RemainAfterExit=yes" in service and "Type=oneshot" in service
    backup = (UNITS / "castudy2-backup.service").read_text()
    assert "ExecStart=/opt/castudy2/current/castudy2-host backup" in backup
    timer = (UNITS / "castudy2-backup.timer").read_text()
    assert "Persistent=true" in timer and "OnCalendar=*-*-* 04:15:00" in timer
    for unit in UNITS.iterdir():
        assert not V1_PATH.search(unit.read_text()), unit.name


# --- prepare ---


def test_prepare_refuses_when_not_root(host: Host) -> None:
    result = host.run("prepare")
    assert result.returncode != 0
    assert "must run as root" in result.stderr
    assert host.logged() == ""


def test_prepare_dry_run_touches_only_v2_paths(host: Host) -> None:
    result = subprocess.run(
        [str(SCRIPT), "--dry-run", "prepare"],
        env={
            "PATH": f"{host.bin}:{os.environ['PATH']}",
            "CASTUDY2_EUID": "0",
            "CASTUDY2_USER": os.environ.get("USER", "nobody"),
            "STUB_LOG": str(host.log),
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "+ install -d -m 0750" in out and "/srv/castudy2/postgres" in out
    assert "systemctl enable castudy2-backup.timer" in out
    assert "/etc/systemd/system/castudy2.service" in out
    assert not V1_PATH.search(out)
    assert host.logged() == ""


# --- activate / rollback ---


def test_activate_refuses_without_receipt(host: Host) -> None:
    result = host.run("activate", "--v1-backup", str(fresh_v1_backup(host)), euid=0)
    assert result.returncode != 0
    assert "no restore" in result.stderr


def test_activate_refuses_without_passing_verify_recovery(host: Host) -> None:
    ready_receipt(host)
    receipt = host.receipt()
    del receipt["recovery"]
    host.write_receipt(receipt)
    result = host.run("activate", "--v1-backup", str(fresh_v1_backup(host)), euid=0)
    assert result.returncode != 0
    assert "no passing verify-recovery" in result.stderr
    assert "serve" not in host.logged()


def test_activate_refuses_failed_or_stale_recovery(host: Host) -> None:
    ready_receipt(host)
    backup = str(fresh_v1_backup(host))
    receipt = host.receipt()
    receipt["recovery"] = {"passed": False, "snapshot": "x", "at": "2026-12-12T11:00:00Z"}
    host.write_receipt(receipt)
    assert host.run("activate", "--v1-backup", backup, euid=0).returncode != 0
    receipt["recovery"] = {"passed": True, "snapshot": "x", "at": "2026-12-12T09:00:00Z"}
    host.write_receipt(receipt)
    result = host.run("activate", "--v1-backup", backup, euid=0)
    assert result.returncode != 0 and "not newer than the last restore" in result.stderr
    assert "serve" not in host.logged() and "systemctl" not in host.logged()


def test_activate_refuses_without_a_valid_v1_backup(host: Host) -> None:
    ready_receipt(host)
    result = host.run("activate", euid=0)
    assert result.returncode != 0 and "--v1-backup" in result.stderr
    outside = host.tmp / "elsewhere"
    outside.mkdir()
    result = host.run("activate", "--v1-backup", str(outside), euid=0)
    assert result.returncode != 0 and "must be under" in result.stderr
    stale = fresh_v1_backup(host)
    old = time.time() - 3 * 86400
    os.utime(stale, (old, old))
    result = host.run("activate", "--v1-backup", str(stale), euid=0)
    assert result.returncode != 0 and "older than" in result.stderr
    assert "serve" not in host.logged() and "systemctl" not in host.logged()


def test_activate_refuses_when_not_root(host: Host) -> None:
    ready_receipt(host)
    result = host.run("activate", "--v1-backup", str(fresh_v1_backup(host)))
    assert result.returncode != 0 and "must run as root" in result.stderr


def test_activate_dry_run_prints_the_switch_and_changes_nothing(host: Host) -> None:
    ready_receipt(host)
    before = host.receipt_path.read_text()
    backup = fresh_v1_backup(host)
    result = host.run("--dry-run", "activate", "--v1-backup", str(backup), euid=0)
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "+ tailscale serve --bg --https=443 http://127.0.0.1:8800" in out
    assert "+ systemctl stop caf.service" in out
    assert "+ systemctl disable --now caf-watch.timer caf-backup.timer" in out
    assert "+ systemctl enable --now castudy2.service" in out
    mutating = [
        line
        for line in host.logged().splitlines()
        if not line.startswith(("curl", "tailscale serve status"))
    ]
    assert not [m for m in mutating if m.startswith("systemctl") and "is-enabled" not in m]
    assert host.receipt_path.read_text() == before


def test_activate_then_rollback_restores_the_recorded_serve_root(host: Host) -> None:
    ready_receipt(host)
    backup = fresh_v1_backup(host)
    result = host.run("activate", "--v1-backup", str(backup), euid=0)
    assert result.returncode == 0, result.stderr
    activation = host.receipt()["activation"]
    assert isinstance(activation, dict)
    assert activation["previous_serve_root"] == "http://127.0.0.1:8788"
    assert activation["v1_timers_enabled"] == ["caf-watch.timer", "caf-backup.timer"]
    assert "tailscale serve --bg --https=443 http://127.0.0.1:8800" in host.logged()

    host.log.write_text("")
    result = host.run("rollback", euid=0)
    assert result.returncode == 0, result.stderr
    log = host.logged()
    assert "tailscale serve --bg --https=443 http://127.0.0.1:8788" in log
    assert "systemctl start caf.service" in log
    assert "systemctl enable --now caf-watch.timer" in log
    assert "systemctl enable --now caf-backup.timer" in log
    assert "systemctl disable --now castudy2.service" in log
    receipt = host.receipt()
    assert "recovery" not in receipt  # a fresh verify-recovery is needed before the next activation
    assert receipt["activation"]["rolled_back_at"]  # type: ignore[index]
    assert "restore" in receipt  # data and history are kept


def test_rollback_refuses_without_an_activation_record(host: Host) -> None:
    host.write_receipt({"version": "0.4.0"})
    result = host.run("rollback", euid=0)
    assert result.returncode != 0 and "nothing to roll back" in result.stderr
    assert "serve" not in host.logged()


def test_stage_only_sets_the_8443_listener(host: Host) -> None:
    result = host.run("stage", euid=0)
    assert result.returncode == 0, result.stderr
    assert "tailscale serve --bg --https=8443 http://127.0.0.1:8800" in host.logged()
    assert "--https=443" not in host.logged()
    assert "https://caf-home.tailf901d2.ts.net:8443" in result.stdout


# --- restore ---


def make_snapshot(host: Host, name: str = "castudy2-snapshot-20261212T000000Z-abc1234") -> Path:
    snap = host.root / "backups" / name
    snap.mkdir()
    (snap / "manifest.json").write_text("{}")
    return snap


def test_restore_runs_restore_then_upgrade_and_records_it(host: Host) -> None:
    (host.opt / "current").symlink_to("releases/x")
    snap = make_snapshot(host)
    result = host.run("restore", str(snap))
    assert result.returncode == 0, result.stderr
    log = host.logged()
    assert log.index("snapshot restore") < log.index("db upgrade")
    assert f"/srv/castudy2/backups/{snap.name} " in log
    assert host.receipt()["restore"]["snapshot"] == snap.name  # type: ignore[index]
    assert host.receipt()["restore"]["sessions_cleared"] is True  # type: ignore[index]
    assert log.index("db upgrade") < log.index("DELETE FROM castudy.auth_session")
    assert "DELETE FROM castudy.login_transaction" in log


def test_restore_dry_run_prints_the_session_clearing(host: Host) -> None:
    (host.opt / "current").symlink_to("releases/x")
    result = host.run("--dry-run", "restore", str(make_snapshot(host)))
    assert result.returncode == 0, result.stderr
    assert "castudy.auth_session" in result.stdout and "castudy.login_transaction" in result.stdout
    assert not host.receipt_path.exists()


def test_restore_refuses_a_second_restore(host: Host) -> None:
    (host.opt / "current").symlink_to("releases/x")
    snap = make_snapshot(host)
    ready_receipt(host)
    result = host.run("restore", str(snap))
    assert result.returncode != 0 and "already happened" in result.stderr
    assert "snapshot restore" not in host.logged()


def test_forced_restore_refuses_when_accounts_exist(host: Host) -> None:
    (host.opt / "current").symlink_to("releases/x")
    snap = make_snapshot(host)
    ready_receipt(host)
    result = host.run("restore", "--force-empty-db-only", str(snap), STUB_ACCOUNTS="1")
    assert result.returncode != 0 and "1 account" in result.stderr
    assert "snapshot restore" not in host.logged()
    result = host.run("restore", "--force-empty-db-only", str(snap), STUB_ACCOUNTS="0")
    assert result.returncode == 0, result.stderr


def test_restore_refuses_a_snapshot_outside_backups(host: Host) -> None:
    (host.opt / "current").symlink_to("releases/x")
    outside = host.tmp / "snap"
    outside.mkdir()
    (outside / "manifest.json").write_text("{}")
    result = host.run("restore", str(outside))
    assert result.returncode != 0 and "move the snapshot into" in result.stderr


# --- backup ---


def age_dir(path: Path, days: int) -> None:
    stamp = time.time() - days * 86400
    os.utime(path, (stamp, stamp))


def test_backup_retention_never_prunes_protected_snapshots(host: Host) -> None:
    backups = host.root / "backups"
    old_free = backups / "castudy2-snapshot-20261101T000000Z-aaa"
    restored = backups / "castudy2-snapshot-20261102T000000Z-bbb"
    recovery = backups / "castudy2-snapshot-20261103T000000Z-ccc"
    recent = backups / "castudy2-snapshot-20261211T000000Z-ddd"
    for snap in (old_free, restored, recovery, recent):
        snap.mkdir()
    for snap in (old_free, restored, recovery):
        age_dir(snap, 40)
    host.write_receipt(
        {
            "image_ref": "castudy2:test",
            "restore": {"snapshot": restored.name, "at": "2026-11-02T00:00:00Z"},
            "recovery": {"passed": True, "snapshot": recovery.name, "at": "2026-11-03T00:00:00Z"},
        }
    )
    result = host.run("backup")
    assert result.returncode == 0, result.stderr
    removals = [line for line in host.logged().splitlines() if " rm " in line]
    assert any(old_free.name in line for line in removals), removals
    assert not any(restored.name in line or recovery.name in line for line in removals)
    assert not any("20261211T000000Z-ddd" in line or "abc1234" in line for line in removals)
    last = host.receipt()["backups"]["last"]  # type: ignore[index]
    assert last["name"] == "castudy2-snapshot-20261212T000000Z-abc1234"
    assert last["encrypted"] is False
    assert (
        "snapshot verify /srv/castudy2/backups/castudy2-snapshot-20261212T000000Z-abc1234"
        in host.logged()
    )


def test_backup_encrypts_when_a_recipient_exists(host: Host) -> None:
    (host.etc / "backup-recipient.txt").write_text("age1examplepublickey\n")
    result = host.run("backup")
    assert result.returncode == 0, result.stderr
    encrypted = host.root / "backups" / "encrypted"
    name = "castudy2-snapshot-20261212T000000Z-abc1234"
    assert (encrypted / f"{name}.tar.gz.age").is_file()
    assert (encrypted / f"{name}.tar.gz.age.sha256").is_file()
    assert host.receipt()["backups"]["last"]["encrypted"] is True  # type: ignore[index]


def test_backup_refuses_on_low_disk(host: Host) -> None:
    result = host.run("backup", CASTUDY2_MIN_FREE_KB=str(10**15))
    assert result.returncode != 0 and "not enough free space" in result.stderr
    assert "snapshot create" not in host.logged()


# --- load / start ---


def make_bundle(tmp: Path, version: str = "0.4.0", verify_exit: int = 0) -> Path:
    src = tmp / "bundle-src"
    src.mkdir()
    manifest = {
        "format": 1,
        "version": version,
        "revision": "abc1234",
        "platform": "linux/amd64",
        "image_id": "sha256:feed",
        "api_version": "1.4.0",
        "migration_head": "0007",
        "created": "2026-12-12T00:00:00Z",
    }
    (src / "manifest.json").write_text(json.dumps(manifest))
    (src / "image.tar").write_text("image")
    (src / "compose.yml").write_text("services: {}\n")
    (src / "compose.env.example").write_text("CASTUDY2_IMAGE=\n")
    (src / "release_bundle.py").write_text(
        f"import sys\nprint('verified', sys.argv[1:])\nsys.exit({verify_exit})\n"
    )
    out = tmp / f"castudy2-{version}-linux-amd64.tar.gz"
    with tarfile.open(out, "w:gz") as tar:
        for item in src.iterdir():
            tar.add(item, arcname=item.name)
    digest = subprocess.run(
        ["shasum", "-a", "256", out.name], cwd=tmp, capture_output=True, text=True, check=True
    ).stdout
    (tmp / f"{out.name}.sha256").write_text(digest)
    return out


def test_load_unpacks_points_current_and_records_the_receipt(host: Host) -> None:
    bundle = make_bundle(host.tmp)
    result = host.run("load", str(bundle))
    assert result.returncode == 0, result.stderr
    release = host.opt / "releases" / "0.4.0"
    assert (release / "manifest.json").is_file() and (release / "castudy2-host").is_file()
    assert (release / "systemd" / "castudy2.service").is_file()
    assert (host.opt / "current").resolve() == release.resolve()
    receipt = host.receipt()
    assert receipt["version"] == "0.4.0" and receipt["image_id"] == "sha256:feed"
    assert not list((host.opt / "releases").glob(".incoming-*"))


def test_load_records_the_id_the_host_reports(host: Host) -> None:
    # containerd image store: the host reports the manifest digest, not the manifest's config digest
    bundle = make_bundle(host.tmp)
    result = host.run("load", str(bundle), STUB_IMAGE_ID="sha256:manifestdigest")
    assert result.returncode == 0, result.stderr
    assert host.receipt()["image_id"] == "sha256:manifestdigest"


def test_load_refuses_a_failed_verify_or_checksum(host: Host) -> None:
    bundle = make_bundle(host.tmp, verify_exit=1)
    result = host.run("load", str(bundle))
    assert result.returncode != 0
    assert not (host.opt / "current").exists() and not host.receipt_path.exists()
    bundle.unlink()
    Path(f"{bundle}.sha256").unlink()
    shutil.rmtree(host.tmp / "bundle-src")
    bundle = make_bundle(host.tmp)
    Path(f"{bundle}.sha256").write_text("0" * 64 + f"  {bundle.name}\n")
    result = host.run("load", str(bundle))
    assert result.returncode != 0 and "does not match" in result.stderr


def test_load_dry_run_changes_nothing(host: Host) -> None:
    bundle = make_bundle(host.tmp)
    result = host.run("--dry-run", "load", str(bundle))
    assert result.returncode == 0, result.stderr
    assert not (host.opt / "current").exists()
    assert not host.receipt_path.exists()
    assert not list((host.opt / "releases").iterdir())


def test_start_checks_the_api_version_against_the_manifest(host: Host) -> None:
    release = host.opt / "releases" / "0.4.0"
    release.mkdir()
    (release / "manifest.json").write_text(json.dumps({"api_version": "1.4.0"}))
    (host.opt / "current").symlink_to("releases/0.4.0")
    host.write_receipt({"image_id": "sha256:feed"})
    ok = host.run("start", CASTUDY2_READY_TRIES="1")
    assert ok.returncode == 0, ok.stderr
    (release / "manifest.json").write_text(json.dumps({"api_version": "1.3.0"}))
    bad = host.run("start", CASTUDY2_READY_TRIES="1")
    assert bad.returncode != 0 and "API 1.4.0" in bad.stderr


# --- verify-recovery --------------------------------------------------------------------------------


def test_verify_recovery_records_a_pass_and_cleans_up(host: Host) -> None:
    host.write_receipt(
        {"image_ref": "castudy2:test", "restore": {"snapshot": "x", "at": "2026-12-12T01:00:00Z"}}
    )
    result = host.run("verify-recovery")
    assert result.returncode == 0, result.stderr
    log = host.logged()
    assert "network create --internal castudy2-verify-" in log
    assert "snapshot verify /srv/castudy2/backups/" + NEW + " --restore-into" in log
    assert "docker rm -f castudy2-verify-db-" in log and "docker network rm castudy2-verify-" in log
    recovery = host.receipt()["recovery"]
    assert recovery["passed"] is True and recovery["at"] > "2026-12-12T01:00:00Z"  # type: ignore[index]


def test_scratch_readiness_is_checked_over_tcp() -> None:
    # The Postgres entrypoint first runs a socket-only server and then restarts it, so a socket
    # check can pass just before the database goes away again.
    checks = [line for line in SCRIPT.read_text().splitlines() if "pg_isready" in line]
    assert checks
    assert all("pg_isready -h 127.0.0.1" in line for line in checks)


def test_verify_recovery_needs_a_restore_first(host: Host) -> None:
    host.write_receipt({"version": "0.4.0"})
    result = host.run("verify-recovery")
    assert result.returncode != 0 and "nothing has been restored" in result.stderr


def test_verify_recovery_failure_is_recorded_and_cleans_up(host: Host) -> None:
    host.write_receipt(
        {"image_ref": "castudy2:test", "restore": {"snapshot": "x", "at": "2026-12-12T01:00:00Z"}}
    )
    result = host.run("verify-recovery", STUB_FAIL_VERIFY="1")
    assert result.returncode != 0 and "FAILED" in result.stderr
    assert host.receipt()["recovery"]["passed"] is False  # type: ignore[index]
    assert "docker rm -f castudy2-verify-db-" in host.logged()


def test_status_is_read_only(host: Host) -> None:
    ready_receipt(host)
    result = host.run("status")
    assert result.returncode == 0, result.stderr
    assert "castudy2-snapshot-A" in result.stdout
    assert not [
        x for x in host.logged().splitlines() if x.startswith(("systemctl start", "systemctl stop"))
    ]


def test_dry_run_env_var_is_honoured(host: Host) -> None:
    result = host.run("stage", euid=0, CASTUDY2_DRY_RUN="1")
    assert result.returncode == 0
    assert "+ tailscale serve --bg --https=8443" in result.stdout
    assert "serve --bg" not in host.logged()


def test_shellcheck_if_available() -> None:
    if shutil.which("shellcheck") is None:
        pytest.skip("shellcheck not installed (run it through Docker: koalaman/shellcheck)")
    result = subprocess.run(
        ["shellcheck", "-x", str(SCRIPT)], capture_output=True, text=True, check=False
    )
    assert result.returncode == 0, result.stdout


# --- upgrade / analyse / content-import ------------------------------------------------------------


def loaded_release(host: Host, api: str = "1.4.0") -> None:
    release = host.opt / "releases" / "0.4.0"
    release.mkdir()
    (release / "manifest.json").write_text(json.dumps({"api_version": api}))
    (host.opt / "current").symlink_to("releases/0.4.0")
    host.write_receipt(
        {"version": "0.4.0", "image_id": "sha256:feed", "restore": {"at": "2026-12-12T10:00:00Z"}}
    )


def test_upgrade_backs_up_then_migrates_then_starts(host: Host) -> None:
    loaded_release(host)
    result = host.run("upgrade", CASTUDY2_READY_TRIES="1")
    assert result.returncode == 0, result.stderr
    log = host.logged()
    create, upgrade, up = (
        log.index("snapshot create"),
        log.index("admin db upgrade"),
        log.index("up -d --wait db app"),
    )
    assert create < upgrade < up
    upgrades = host.receipt()["upgrades"]
    assert upgrades == [{"version": "0.4.0", "backup": NEW, "at": upgrades[0]["at"]}]  # type: ignore[index]


def test_upgrade_refuses_an_unselected_image(host: Host) -> None:
    loaded_release(host)
    result = host.run("upgrade", STUB_IMAGE_ID="sha256:other")
    assert result.returncode != 0 and "set CASTUDY2_IMAGE first" in result.stderr
    assert "snapshot create" not in host.logged()


def test_upgrade_refuses_before_the_first_install(host: Host) -> None:
    loaded_release(host)
    host.write_receipt({"image_id": "sha256:feed"})
    result = host.run("upgrade")
    assert result.returncode != 0 and "first install uses restore" in result.stderr


def test_analyse_runs_the_admin_tool(host: Host) -> None:
    result = host.run("analyse")
    assert result.returncode == 0, result.stderr
    assert "run --rm -T admin analyse" in host.logged()


def test_content_import_maps_the_pack_into_the_container(host: Host) -> None:
    packs = host.root / "backups" / "packs"
    packs.mkdir()
    (packs / "a1.json").write_text("{}")
    result = host.run("content-import", str(packs / "a1.json"), "--check")
    assert result.returncode == 0, result.stderr
    assert "admin content import /srv/castudy2/backups/packs/a1.json --dry-run" in host.logged()


def test_content_import_refuses_a_pack_outside_packs(host: Host) -> None:
    stray = host.tmp / "a1.json"
    stray.write_text("{}")
    result = host.run("content-import", str(stray))
    assert result.returncode != 0 and "move the pack" in result.stderr


def test_downgrade_stops_the_app_then_migrates_down(host: Host) -> None:
    result = host.run("downgrade", "0005_study_api")
    assert result.returncode == 0, result.stderr
    log = host.logged()
    assert log.index("stop app") < log.index("admin db downgrade 0005_study_api")
    assert host.run("downgrade", "head; rm -rf /").returncode != 0
