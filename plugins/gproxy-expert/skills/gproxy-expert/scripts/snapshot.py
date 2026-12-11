"""Shared snapshot identity and local verification; standard library only."""
import hashlib
import os
import re
from pathlib import Path, PurePosixPath

REF = Path(__file__).resolve().parents[1] / "references"
PIN = "cc6b9fe3f579d2925433c21e6f680a3704e631b9"
API_VERSION = "4.3.2"
OPENAPI_PATH = "generated/openapi.json"
BASE = f"https://raw.githubusercontent.com/LeenHawk/gproxy-docs/{PIN}/"


def docs_directory(override=None):
    """Use a separate local cache, never populate the tracked skill tree by default."""
    value = override or os.environ.get("GPROXY_EXPERT_DOCS_DIR")
    return (Path(value).expanduser() if value else
            Path.home() / ".cache" / "gigma-skills" / "gproxy-expert" / PIN).resolve()


def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()


def matches(data, sha, size):
    return len(data) == size and blob_sha(data) == sha


def entries():
    result = {}
    for line in (REF / "upstream-manifest.tsv").read_text(encoding="utf-8").splitlines():
        sha, size, name = line.split(" ", 2)
        path = PurePosixPath(name)
        if (not re.fullmatch(r"[0-9a-f]{40}", sha)
                or not re.fullmatch(r"[A-Za-z0-9_./-]+", name)
                or path.is_absolute() or ".." in path.parts or path.as_posix() != name
                or name in result
                or not name.startswith(("ru/", "generated/", "snippets/generated/"))
                or path.suffix not in {".mdx", ".json"} or not 0 < int(size) < 20_000_000):
            raise ValueError(f"Invalid manifest entry: {name}")
        result[name] = (sha, int(size))
    return result


def target_path(directory, name):
    """Reject paths escaping the explicitly selected document cache."""
    directory = directory.resolve()
    target = directory.joinpath(*PurePosixPath(name).parts)
    if not target.resolve().is_relative_to(directory):
        raise ValueError("Unsafe destination path")
    return target


def read_verified(directory, name, manifest=None):
    manifest = entries() if manifest is None else manifest
    if name not in manifest:
        raise ValueError(f"Not in pinned manifest: {name}")
    sha, size = manifest[name]
    target = target_path(directory, name)
    if not target.is_file() or target.stat().st_size != size:
        raise ValueError(f"Missing file or wrong size: {name}")
    with target.open("rb") as file:
        data = file.read(size + 1)
    if not matches(data, sha, size):
        raise ValueError(f"Git blob checksum mismatch: {name}")
    return data
