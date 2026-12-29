"""scripts/pull_backup.sh with stub ssh and scp: verified copies, idempotent, bounded retention."""

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "pull_backup.sh"
STUB_SSH = (
    '#!/bin/sh\n[ -z "$STUB_DOWN" ] || { echo "timed out" >&2; exit 255; }\nls -1 "$STUB_REMOTE"\n'
)
STUB_SCP = """#!/bin/sh
for a in "$@"; do prev=$last; last=$a; done
cp "$STUB_REMOTE/$(basename "$prev")" "$last"
"""


def name(day: int) -> str:
    return f"castudy2-snapshot-202701{day:02d}T000000Z-abc1234.tar.gz.age"


class Mac:
    def __init__(self, root: Path) -> None:
        self.remote, self.dest, self.bin = root / "remote", root / "dest", root / "bin"
        for d in (self.remote, self.dest, self.bin):
            d.mkdir()
        for tool, body in (("ssh", STUB_SSH), ("scp", STUB_SCP)):
            (self.bin / tool).write_text(body)
            (self.bin / tool).chmod(0o755)

    def publish(self, day: int, checksum: str | None = None) -> str:
        n, data = name(day), f"backup {day}".encode()
        (self.remote / n).write_bytes(data)
        digest = checksum or hashlib.sha256(data).hexdigest()
        (self.remote / f"{n}.sha256").write_text(f"{digest}  {n}\n")
        return n

    def run(self, **extra: str) -> subprocess.CompletedProcess[str]:
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "CASTUDY2_PULL_DEST": str(self.dest),
            "CASTUDY2_PULL_QUIET": "1",
            "STUB_REMOTE": str(self.remote),
            **extra,
        }
        return subprocess.run([str(SCRIPT)], env=env, capture_output=True, text=True, check=False)

    def held(self) -> list[str]:
        return sorted(p.name for p in self.dest.iterdir())


@pytest.fixture
def mac(tmp_path: Path) -> Mac:
    return Mac(tmp_path)


def test_copies_the_newest_once(mac: Mac) -> None:
    mac.publish(1)
    newest = mac.publish(2)
    assert "copied and verified" in mac.run().stdout
    assert mac.held() == [newest, f"{newest}.sha256"]
    assert "already have" in mac.run().stdout


def test_ignores_a_backup_still_being_written(mac: Mac) -> None:
    done = mac.publish(1)
    (mac.remote / name(2)).write_text("half")
    assert mac.run().returncode == 0
    assert mac.held() == [done, f"{done}.sha256"]


def test_a_corrupt_copy_is_refused_and_older_copies_stay(mac: Mac) -> None:
    good = mac.publish(1)
    mac.run()
    mac.publish(2, checksum="0" * 64)
    result = mac.run()
    assert result.returncode == 1 and "FAILED" in result.stdout
    assert mac.held() == [good, f"{good}.sha256"]


def test_keeps_the_last_copies_and_leaves_other_files(mac: Mac) -> None:
    (mac.dest / "notes.txt").write_text("mine")
    for day in range(1, 5):
        mac.publish(day)
        assert mac.run(CASTUDY2_PULL_KEEP="2").returncode == 0
    ages = [n for n in mac.held() if n.endswith(".age")]
    assert ages == [name(3), name(4)]
    assert (mac.dest / "notes.txt").exists()


def test_unreachable_server_warns_only_when_stale(mac: Mac) -> None:
    result = mac.run(STUB_DOWN="1")
    assert result.returncode == 0
    assert "cannot reach the server" in result.stdout and "WARNING" in result.stdout
    mac.publish(1)
    mac.run()
    assert "WARNING" not in mac.run(STUB_DOWN="1").stdout
