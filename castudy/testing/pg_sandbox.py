"""Disposable PostgreSQL 16 containers for tests (adapted from v1 `caf_common`).

Each sandbox is its own `docker run --rm` container on tmpfs with a random loopback
port and password. It never touches Compose projects or named volumes.
"""

import secrets
import subprocess
import time
from dataclasses import dataclass, field
from types import TracebackType
from uuid import uuid4

import psycopg
from sqlalchemy.engine import URL

IMAGE = "postgres:16"


@dataclass
class PostgresSandbox:
    purpose: str
    name: str = field(init=False)
    password: str = field(default_factory=lambda: secrets.token_hex(24))
    port: int = field(init=False, default=0)
    started: bool = field(init=False, default=False)

    def __post_init__(self) -> None:
        self.name = f"castudy-{self.purpose}-{uuid4().hex[:12]}"

    def url(self, database: str = "postgres") -> URL:
        return URL.create(
            "postgresql+psycopg",
            username="postgres",
            password=self.password,
            host="127.0.0.1",
            port=self.port,
            database=database,
        )

    def __enter__(self) -> "PostgresSandbox":
        try:
            self._start()
            self._wait_ready()
        except BaseException:
            self.close()
            raise
        return self

    def _start(self) -> None:
        subprocess.run(
            [
                "docker", "run", "--detach", "--rm",
                "--name", self.name,
                "--label", "castudy.disposable=true",
                "--tmpfs", "/var/lib/postgresql/data:rw",
                "--publish", "127.0.0.1::5432",
                "--env", f"POSTGRES_PASSWORD={self.password}",
                IMAGE,
            ],
            check=True, capture_output=True, text=True,
        )  # fmt: skip
        self.started = True
        mapping = subprocess.run(
            ["docker", "port", self.name, "5432/tcp"],
            check=True, capture_output=True, text=True,
        ).stdout.strip()  # fmt: skip
        self.port = int(mapping.splitlines()[0].rsplit(":", 1)[1])

    def _wait_ready(self) -> None:
        # The image's init server accepts connections before its final server starts, and
        # the VM's port forward can lag behind it, so probe the same TCP endpoint clients use
        # and require it to answer twice in a row.
        deadline = time.monotonic() + 60
        last_error: Exception | None = None
        successes = 0
        while time.monotonic() < deadline:
            try:
                with psycopg.connect(
                    host="127.0.0.1",
                    port=self.port,
                    dbname="postgres",
                    user="postgres",
                    password=self.password,
                    connect_timeout=1,
                ) as connection:
                    connection.execute("SELECT 1")
                successes += 1
                if successes == 2:
                    return
            except psycopg.OperationalError as exc:
                last_error = exc
                successes = 0
            time.sleep(0.5)
        raise RuntimeError("Sandbox PostgreSQL did not become ready in 60 seconds") from last_error

    def close(self) -> None:
        if self.started:
            subprocess.run(
                ["docker", "stop", "--time", "1", self.name], check=True, capture_output=True
            )
            self.started = False

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
