"""Build and verify the castudy2 release bundle (D1 lane A).

    uv run python scripts/release_bundle.py build --platform linux/amd64 --version 0.1.0 \\
        --out release-output
    python3 scripts/release_bundle.py verify release-output/castudy2-0.1.0-linux-amd64.tar.gz \
        --platform linux/amd64 --load

`verify` runs on caf-home with plain python3 (stdlib only): castudy is imported only inside
`build`. Bundle: castudy2-<version>-<platform>.tar.gz plus a .sha256 sidecar. Inside: image.tar,
manifest.json, compose.yml, compose.env.example and this script.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tarfile
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

FORMAT = 1
MANIFEST_FIELDS = (
    "format",
    "version",
    "revision",
    "platform",
    "image_id",
    "image_ref",
    "api_version",
    "migration_head",
    "created",
)
REQUIRED_MEMBERS = ("image.tar", "manifest.json", "compose.yml")
ROOT = Path(__file__).resolve().parent.parent


class BundleError(Exception):
    """A bundle failed verification or a build step failed."""


def platform_slug(platform: str) -> str:
    return platform.replace("/", "-")


def bundle_name(version: str, platform: str) -> str:
    return f"castudy2-{version}-{platform_slug(platform)}.tar.gz"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def make_manifest(
    *,
    version: str,
    revision: str,
    platform: str,
    image_id: str,
    api_version: str,
    migration_head: str,
    created: str | None = None,
) -> dict[str, Any]:
    return {
        "format": FORMAT,
        "version": version,
        "revision": revision,
        "platform": platform,
        "image_id": image_id,
        "image_ref": f"castudy2:{version}",
        "api_version": api_version,
        "migration_head": migration_head,
        "created": created or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def package_bundle(
    out_dir: Path, manifest: dict[str, Any], image_tar: Path, files: dict[str, Path]
) -> Path:
    """Write the tar.gz and its .sha256 sidecar into out_dir; return the tar.gz path."""
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = out_dir / bundle_name(manifest["version"], manifest["platform"])
    with tempfile.TemporaryDirectory() as tmp:
        manifest_path = Path(tmp) / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
        with tarfile.open(bundle, "w:gz") as archive:
            archive.add(image_tar, arcname="image.tar")
            archive.add(manifest_path, arcname="manifest.json")
            for arcname, source in files.items():
                archive.add(source, arcname=arcname)
    sidecar = bundle.with_name(bundle.name + ".sha256")
    sidecar.write_text(f"{sha256_file(bundle)}  {bundle.name}\n")
    return bundle


def _run(*args: str, capture: bool = False) -> str:
    result = subprocess.run(args, check=False, text=True, capture_output=capture)
    if result.returncode != 0:
        detail = (result.stderr or "").strip()
        raise BundleError(f"{' '.join(args[:3])} failed ({result.returncode}) {detail}")
    return result.stdout.strip() if capture else ""


def build(args: argparse.Namespace) -> int:
    sys.path.insert(0, str(ROOT))
    from castudy.api.app import API_VERSION
    from castudy.api.health import code_migration_head

    revision = args.revision or _run("git", "-C", str(ROOT), "rev-parse", "HEAD", capture=True)
    tag = args.tag or f"castudy2:{args.version}"
    _run(
        "docker",
        "build",
        "--platform",
        args.platform,
        "--build-arg",
        f"VERSION={args.version}",
        "--build-arg",
        f"REVISION={revision}",
        "--build-arg",
        f"API_VERSION={API_VERSION}",
        "-t",
        tag,
        str(ROOT),
    )
    image_id = _run("docker", "image", "inspect", tag, "--format", "{{.Id}}", capture=True)
    manifest = make_manifest(
        version=args.version,
        revision=revision,
        platform=args.platform,
        image_id=image_id,
        api_version=API_VERSION,
        migration_head=code_migration_head(),
    )
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        image_tar = Path(tmp) / "image.tar"
        _run("docker", "save", "-o", str(image_tar), tag)
        bundle = package_bundle(
            out,
            manifest,
            image_tar,
            {
                "compose.yml": ROOT / "deploy" / "compose.yml",
                "compose.env.example": ROOT / "deploy" / "compose.env.example",
                "release_bundle.py": Path(__file__).resolve(),
            },
        )
    print(f"image {tag} {image_id}")
    print(f"bundle {bundle} ({bundle.stat().st_size} bytes)")
    return 0


def verify_bundle(bundle: Path, platform: str) -> dict[str, Any]:
    """Check sidecar hash, members, manifest fields and platform. Returns the manifest."""
    if not bundle.is_file():
        raise BundleError(f"bundle not found: {bundle}")
    sidecar = bundle.with_name(bundle.name + ".sha256")
    if not sidecar.is_file():
        raise BundleError(f"missing checksum file: {sidecar.name}")
    parts = sidecar.read_text().split()
    if not parts:
        raise BundleError(f"empty checksum file: {sidecar.name}")
    expected = parts[0]
    actual = sha256_file(bundle)
    if actual != expected:
        raise BundleError(f"sha256 mismatch: file {actual}, sidecar {expected}")
    try:
        with tarfile.open(bundle, "r:gz") as archive:
            names = set(archive.getnames())
            missing = [name for name in REQUIRED_MEMBERS if name not in names]
            if missing:
                raise BundleError(f"bundle is missing: {', '.join(missing)}")
            member = archive.extractfile("manifest.json")
            assert member is not None
            manifest = json.loads(member.read())
    except (tarfile.TarError, json.JSONDecodeError) as error:
        raise BundleError(f"unreadable bundle: {error}") from error
    absent = [field for field in MANIFEST_FIELDS if not manifest.get(field)]
    if absent:
        raise BundleError(f"manifest is missing fields: {', '.join(absent)}")
    if manifest["format"] != FORMAT:
        raise BundleError(f"unsupported manifest format {manifest['format']}")
    if manifest["platform"] != platform:
        raise BundleError(f"platform mismatch: bundle {manifest['platform']}, expected {platform}")
    if bundle.name != bundle_name(manifest["version"], manifest["platform"]):
        raise BundleError(f"file name {bundle.name} does not match its manifest")
    return manifest  # type: ignore[no-any-return]


def accepted_image_ids(image_tar: Path, config_id: str) -> set[str]:
    """IDs `docker image inspect` may report for the image whose config digest is `config_id`.

    The classic image store reports the config digest; the containerd image store (Docker 29's
    default on caf-home) reports the OCI manifest digest. A manifest digest counts only if
    `image.tar`'s index lists it and that manifest's config is `config_id`.
    """
    accepted = {config_id}
    try:
        with tarfile.open(image_tar) as archive:

            def read_json(name: str) -> Any:
                member = archive.extractfile(name)
                if member is None:
                    raise BundleError(f"image.tar member is not a file: {name}")
                return json.loads(member.read())

            if "index.json" not in archive.getnames():
                return accepted
            for entry in read_json("index.json").get("manifests", []):
                digest = entry.get("digest", "")
                algorithm, _, hexdigest = digest.partition(":")
                if algorithm != "sha256" or not hexdigest:
                    continue
                manifest = read_json(f"blobs/sha256/{hexdigest}")
                if manifest.get("config", {}).get("digest") == config_id:
                    accepted.add(digest)
    except (KeyError, tarfile.TarError, json.JSONDecodeError) as error:
        raise BundleError(f"unreadable image.tar: {error}") from error
    return accepted


def verify(args: argparse.Namespace) -> int:
    bundle = Path(args.bundle)
    manifest = verify_bundle(bundle, args.platform)
    print(f"ok: {bundle.name} version {manifest['version']} revision {manifest['revision'][:12]}")
    if args.load:
        with tempfile.TemporaryDirectory() as tmp:
            with tarfile.open(bundle, "r:gz") as archive:
                member = archive.getmember("image.tar")
                member.name = "image.tar"
                archive.extract(member, tmp, filter="data")
            accepted = accepted_image_ids(Path(tmp) / "image.tar", manifest["image_id"])
            _run("docker", "load", "-i", str(Path(tmp) / "image.tar"))
        tag = f"castudy2:{manifest['version']}"
        loaded = _run("docker", "image", "inspect", tag, "--format", "{{.Id}}", capture=True)
        if loaded not in accepted:
            raise BundleError(
                f"image ID mismatch: loaded {loaded}, manifest {manifest['image_id']}"
            )
        print(f"loaded {tag} {loaded}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="build the image and write the bundle")
    b.add_argument("--platform", default="linux/amd64")
    b.add_argument("--version", required=True)
    b.add_argument("--revision", help="git commit (default: HEAD)")
    b.add_argument("--tag", help="image tag (default: castudy2:<version>)")
    b.add_argument("--out", default="release-output")
    b.set_defaults(func=build)
    v = sub.add_parser("verify", help="check a bundle (stdlib only)")
    v.add_argument("bundle")
    v.add_argument("--platform", default="linux/amd64")
    v.add_argument("--load", action="store_true", help="docker load and compare the image ID")
    v.set_defaults(func=verify)
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except BundleError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
