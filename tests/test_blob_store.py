import hashlib
import io
from pathlib import Path

import pytest

from castudy.store.blob_store import BlobIntegrityError, BlobStore


def test_put_read_roundtrip_and_layout(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    data = b"%PDF-1.7 sample"
    sha = store.put(data)

    assert sha == hashlib.sha256(data).hexdigest()
    assert store.path_for(sha) == tmp_path.resolve() / sha[:2] / sha[2:4] / f"{sha}.pdf"
    assert store.read(sha) == data


def test_put_is_idempotent_and_leaves_no_temp_files(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    assert store.put(b"same") == store.put(b"same")
    sha, size = store.put_stream(io.BytesIO(b"same"))
    assert (sha, size) == (store.put(b"same"), 4)
    assert list((tmp_path / "tmp").iterdir()) == []


def test_stream_matches_bytes(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    data = bytes(range(256)) * 1000
    sha, size = store.put_stream(io.BytesIO(data))
    assert sha == hashlib.sha256(data).hexdigest()
    assert size == len(data)
    assert store.read(sha) == data


def test_read_detects_tampering(tmp_path: Path) -> None:
    store = BlobStore(tmp_path)
    sha = store.put(b"original")
    store.path_for(sha).write_bytes(b"changed")
    with pytest.raises(BlobIntegrityError):
        store.read(sha)


@pytest.mark.parametrize("bad", ["ABC", "../" + "a" * 61, "g" * 64, "A" * 64])
def test_rejects_non_digest_identifiers(tmp_path: Path, bad: str) -> None:
    with pytest.raises(ValueError):
        BlobStore(tmp_path).path_for(bad)
