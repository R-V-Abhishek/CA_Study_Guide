"""Release bundle manifest and verification (no Docker)."""

import hashlib
import importlib.util
import io
import json
import tarfile
from pathlib import Path
from types import ModuleType

import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parents[2] / "scripts" / "release_bundle.py"
    spec = importlib.util.spec_from_file_location("release_bundle", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rb = _load()


def make_bundle(
    tmp_path: Path, *, platform: str = "linux/amd64", version: str = "1.2.3", **overrides: str
) -> Path:
    manifest = rb.make_manifest(
        version=version,
        revision="a" * 40,
        platform=platform,
        image_id="sha256:" + "b" * 64,
        api_version="1.4.0",
        migration_head="0042",
        **overrides,
    )
    image = tmp_path / "image.tar"
    image.write_bytes(b"fake image")
    compose = tmp_path / "compose.yml"
    compose.write_text("name: castudy2\n")
    bundle: Path = rb.package_bundle(
        tmp_path / "out", manifest, image, {"compose.yml": compose, "release_bundle.py": compose}
    )
    return bundle


def test_manifest_content_and_naming(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    assert bundle.name == "castudy2-1.2.3-linux-amd64.tar.gz"
    sidecar = bundle.with_name(bundle.name + ".sha256")
    assert sidecar.read_text() == f"{rb.sha256_file(bundle)}  {bundle.name}\n"
    with tarfile.open(bundle) as archive:
        assert {"image.tar", "manifest.json", "compose.yml", "release_bundle.py"} <= set(
            archive.getnames()
        )
        member = archive.extractfile("manifest.json")
        assert member
        manifest = json.loads(member.read())
    assert set(manifest) == set(rb.MANIFEST_FIELDS)
    assert manifest["format"] == 1
    assert manifest["platform"] == "linux/amd64"
    assert manifest["api_version"] == "1.4.0"
    assert manifest["migration_head"] == "0042"


def test_verify_accepts_a_good_bundle(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    assert rb.verify_bundle(bundle, "linux/amd64")["version"] == "1.2.3"


def test_verify_rejects_a_bad_hash(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    sidecar = bundle.with_name(bundle.name + ".sha256")
    sidecar.write_text(f"{'0' * 64}  {bundle.name}\n")
    with pytest.raises(rb.BundleError, match="sha256 mismatch"):
        rb.verify_bundle(bundle, "linux/amd64")


def test_verify_rejects_a_wrong_platform(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path, platform="linux/arm64")
    with pytest.raises(rb.BundleError, match="platform mismatch"):
        rb.verify_bundle(bundle, "linux/amd64")


def test_verify_rejects_a_missing_sidecar(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    bundle.with_name(bundle.name + ".sha256").unlink()
    with pytest.raises(rb.BundleError, match="missing checksum"):
        rb.verify_bundle(bundle, "linux/amd64")


def test_verify_rejects_a_missing_member(tmp_path: Path) -> None:
    bundle = make_bundle(tmp_path)
    stripped = bundle.parent / "stripped.tar"
    with tarfile.open(bundle) as src, tarfile.open(stripped, "w") as dst:
        for member in src.getmembers():
            if member.name != "image.tar":
                dst.addfile(member, src.extractfile(member))
    with tarfile.open(bundle, "w:gz") as dst, tarfile.open(stripped) as src:
        for member in src.getmembers():
            dst.addfile(member, src.extractfile(member))
    bundle.with_name(bundle.name + ".sha256").write_text(
        f"{rb.sha256_file(bundle)}  {bundle.name}\n"
    )
    with pytest.raises(rb.BundleError, match="missing: image.tar"):
        rb.verify_bundle(bundle, "linux/amd64")


def test_verify_rejects_incomplete_manifest(tmp_path: Path) -> None:
    manifest = rb.make_manifest(
        version="1.2.3",
        revision="",
        platform="linux/amd64",
        image_id="sha256:x",
        api_version="1.4.0",
        migration_head="0042",
    )
    image = tmp_path / "image.tar"
    image.write_bytes(b"x")
    compose = tmp_path / "compose.yml"
    compose.write_text("x")
    bundle = rb.package_bundle(tmp_path / "out2", manifest, image, {"compose.yml": compose})
    with pytest.raises(rb.BundleError, match="missing fields: revision"):
        rb.verify_bundle(bundle, "linux/amd64")


def make_oci_image_tar(tmp_path: Path, config_id: str) -> tuple[Path, str]:
    """An image.tar shaped like `docker save` output: index.json -> manifest blob -> config."""
    manifest_blob = json.dumps({"config": {"digest": config_id}, "layers": []}).encode()
    manifest_digest = "sha256:" + hashlib.sha256(manifest_blob).hexdigest()
    index = json.dumps({"manifests": [{"digest": manifest_digest}]}).encode()
    path = tmp_path / "oci-image.tar"
    with tarfile.open(path, "w") as archive:
        for name, data in (
            ("index.json", index),
            (f"blobs/sha256/{manifest_digest.removeprefix('sha256:')}", manifest_blob),
        ):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return path, manifest_digest


def test_accepted_ids_cover_both_image_stores(tmp_path: Path) -> None:
    config_id = "sha256:" + "c" * 64
    image_tar, manifest_digest = make_oci_image_tar(tmp_path, config_id)
    assert rb.accepted_image_ids(image_tar, config_id) == {config_id, manifest_digest}


def test_accepted_ids_ignore_a_manifest_with_another_config(tmp_path: Path) -> None:
    image_tar, _ = make_oci_image_tar(tmp_path, "sha256:" + "d" * 64)
    config_id = "sha256:" + "c" * 64
    assert rb.accepted_image_ids(image_tar, config_id) == {config_id}


def test_accepted_ids_reject_an_unreadable_image_tar(tmp_path: Path) -> None:
    broken = tmp_path / "image.tar"
    broken.write_bytes(b"not a tar")
    with pytest.raises(rb.BundleError):
        rb.accepted_image_ids(broken, "sha256:" + "c" * 64)
