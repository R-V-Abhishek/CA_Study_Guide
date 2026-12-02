"""Test helpers for B1: trimmed ICAI fixtures and a fake clock for `PoliteClient`."""

import re
from dataclasses import dataclass, field
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "icai"
_SOURCE = re.compile(r"<!-- fixture source: (\S+) -->")


def load_fixture(name: str) -> tuple[str, str]:
    """(source URL, html) of `tests/fixtures/icai/<name>.html`."""
    html = (FIXTURES / f"{name}.html").read_text(encoding="utf-8")
    match = _SOURCE.search(html)
    if match is None:
        raise ValueError(f"fixture {name} has no source URL comment")
    return match.group(1), html


@dataclass
class FakeClock:
    """Monotonic time that only moves when something sleeps."""

    now: float = 1000.0
    sleeps: list[float] = field(default_factory=list)

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds
