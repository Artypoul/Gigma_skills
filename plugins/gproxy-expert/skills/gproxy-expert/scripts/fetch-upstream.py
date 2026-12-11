#!/usr/bin/env python3
"""Download the pinned upstream docs into a local cache; never execute them."""
import argparse
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from snapshot import BASE, PIN, docs_directory, entries, matches, read_verified, target_path


def fetch_one(name, manifest, directory, timeout):
    sha, size = manifest[name]
    target = target_path(directory, name)
    try:
        read_verified(directory, name, manifest)
        return "cached"
    except (OSError, ValueError):
        pass
    request = Request(BASE + quote(name, safe="/"),
                      headers={"User-Agent": "gproxy-expert-docs/1.1"})
    with urlopen(request, timeout=timeout) as response:
        data = response.read(size + 1)
    if not matches(data, sha, size):
        raise ValueError("Length or Git blob checksum mismatch")
    target.parent.mkdir(parents=True, exist_ok=True)
    # Recheck after creating directories, then replace only a verified file.
    target = target_path(directory, name)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(data)
        temp_name = tmp.name
    try:
        os.replace(temp_name, target)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return "downloaded"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Offline integrity check only")
    parser.add_argument("--directory", help="Local docs cache; also GPROXY_EXPERT_DOCS_DIR")
    parser.add_argument("--timeout", type=float, default=20, help="Per-file HTTP timeout")
    args = parser.parse_args()
    if args.timeout <= 0:
        parser.error("--timeout must be positive")
    directory = docs_directory(args.directory)
    manifest = entries()
    errors = []
    print(f"Snapshot cache: {directory}")
    for name in manifest:
        try:
            if args.check:
                read_verified(directory, name, manifest)
                state = "verified"
            else:
                state = fetch_one(name, manifest, directory, args.timeout)
            print(f"{state}: {name}")
        except (OSError, ValueError) as error:
            print(f"FAILED: {name}: {error}", file=sys.stderr)
            errors.append(name)
    print(f"{len(manifest)-len(errors)}/{len(manifest)} verified; snapshot {PIN}")
    if errors:
        print("Offline facts remain available; retrieve missing/invalid originals separately.",
              file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
