#!/usr/bin/env python3
"""Fetch pinned upstream documentation for local reference only. Never executes it."""
import argparse
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'references'
PIN = 'cc6b9fe3f579d2925433c21e6f680a3704e631b9'
BASE = f'https://raw.githubusercontent.com/LeenHawk/gproxy-docs/{PIN}/'


def blob_sha(data):
    return hashlib.sha1(f'blob {len(data)}\0'.encode() + data).hexdigest()


def matches(data, sha, size):
    return len(data) == size and blob_sha(data) == sha


def entries():
    seen = set()
    for line in (REF / 'upstream-manifest.tsv').read_text(encoding='utf-8').splitlines():
        sha, size, name = line.split(' ', 2)
        path = PurePosixPath(name)
        if (not re.fullmatch(r'[0-9a-f]{40}', sha) or path.is_absolute()
                or '..' in path.parts or '\\' in name or name in seen
                or not (name.startswith(('ru/', 'generated/', 'snippets/generated/')))
                or path.suffix not in {'.mdx', '.json'} or not 0 < int(size) < 20_000_000):
            raise ValueError(f'Invalid manifest entry: {name}')
        seen.add(name)
        yield sha, int(size), name


def fetch_one(sha, size, name, dest, timeout):
    target = dest.joinpath(*PurePosixPath(name).parts)
    if not target.resolve().is_relative_to(dest.resolve()):
        raise ValueError('Unsafe destination path')
    if target.is_file() and matches(target.read_bytes(), sha, size):
        return 'cached'
    req = Request(BASE + quote(name, safe='/'), headers={'User-Agent': 'gproxy-expert-docs/1.0'})
    with urlopen(req, timeout=timeout) as response:
        data = response.read(size + 1)
    if not matches(data, sha, size):
        raise ValueError('Length or Git blob checksum mismatch')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as tmp:
        tmp.write(data)
        temp_name = tmp.name
    try:
        os.replace(temp_name, target)
    finally:
        Path(temp_name).unlink(missing_ok=True)
    return 'downloaded'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Offline integrity check only')
    parser.add_argument('--timeout', type=float, default=20, help='Per-file HTTP timeout')
    args = parser.parse_args()
    dest = REF / 'upstream'
    items = list(entries())
    errors = []
    for sha, size, name in items:
        try:
            if args.check:
                p = dest / name
                if not p.is_file() or not matches(p.read_bytes(), sha, size):
                    raise ValueError('missing or invalid')
                state = 'verified'
            else:
                state = fetch_one(sha, size, name, dest, args.timeout)
            print(f'{state}: {name}')
        except (OSError, ValueError) as error:
            print(f'FAILED: {name}: {error}', file=sys.stderr)
            errors.append(name)
    print(f'{len(items)-len(errors)}/{len(items)} verified; snapshot {PIN}')
    if errors:
        print('Local summaries remain available. Re-run to retrieve missing files.', file=sys.stderr)
    return int(bool(errors))


if __name__ == '__main__':
    raise SystemExit(main())
