"""Content-addressed local store for immutable source files (adapted from v1 `caf_common`).

Files are addressed by their lowercase SHA-256 hex digest and laid out as
`<root>/<aa>/<bb>/<sha256>.pdf`. Writes are atomic: data lands in a temporary file in
the store and is renamed into place, so a reader never sees a partial file.
"""

import hashlib
import re
import tempfile
from pathlib import Path
from typing import BinaryIO

_SHA256 = re.compile(r"[0-9a-f]{64}")
_CHUNK = 1 << 16


class BlobIntegrityError(Exception):
    """A stored file's bytes no longer match its address."""


class BlobStore:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self._tmp = self.root / "tmp"
        self._tmp.mkdir(exist_ok=True)

    def path_for(self, sha256: str) -> Path:
        if not _SHA256.fullmatch(sha256):
            raise ValueError("Blob identifier must be a lowercase SHA-256 hex digest")
        return self.root / sha256[:2] / sha256[2:4] / f"{sha256}.pdf"

    def put(self, data: bytes) -> str:
        """Store bytes and return their SHA-256. Storing existing content is a no-op."""
        sha = hashlib.sha256(data).hexdigest()
        dest = self.path_for(sha)
        if not dest.exists():
            with tempfile.NamedTemporaryFile(dir=self._tmp, delete=False) as handle:
                handle.write(data)
            self._place(Path(handle.name), dest)
        return sha

    def put_stream(self, stream: BinaryIO) -> tuple[str, int]:
        """Hash while copying a stream into the store; return (sha256, byte count)."""
        hasher = hashlib.sha256()
        size = 0
        with tempfile.NamedTemporaryFile(dir=self._tmp, delete=False) as handle:
            while chunk := stream.read(_CHUNK):
                hasher.update(chunk)
                handle.write(chunk)
                size += len(chunk)
        temp = Path(handle.name)
        sha = hasher.hexdigest()
        dest = self.path_for(sha)
        if dest.exists():
            temp.unlink()
        else:
            self._place(temp, dest)
        return sha, size

    def exists(self, sha256: str) -> bool:
        return self.path_for(sha256).exists()

    def read(self, sha256: str) -> bytes:
        """Return the stored bytes, failing if they no longer match their address."""
        data = self.path_for(sha256).read_bytes()
        if hashlib.sha256(data).hexdigest() != sha256:
            raise BlobIntegrityError(f"Stored file {sha256} does not match its hash")
        return data

    def _place(self, temp: Path, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        temp.replace(dest)
