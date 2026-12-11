#!/usr/bin/env python3
"""Validate skill package, no network or access to GPROXY."""
import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / 'references'


def table(name):
    with (REF / name).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


s = (ROOT / 'SKILL.md').read_text(encoding='utf-8')
assert s.startswith('---\nname: gproxy-expert\n')
assert '\ndescription:' in s
for link in re.findall(r'\]\((references/[^)]+)\)', s):
    assert (ROOT / link).is_file(), link
modules = sorted(REF.glob('[0-9][0-9]-*.md'))
assert len(modules) == 12
ops = [(r['method'], r['path']) for r in table('api-index.tsv')]
assert len(ops) == len(set(ops)) == 349
assert len({p for m,p in ops}) == 241
fields = table('api-fields.tsv')
for row in fields:
    assert (row['method'],row['path']) in ops
    assert set(row['required'].split(',')) & set(row['other_fields'].split(',')) <= {''}
manifest = (REF / 'upstream-manifest.tsv').read_text(encoding='utf-8').splitlines()
assert len(manifest) == 39
paths = []
for row in manifest:
    h, size, path = row.split(' ',2)
    assert re.fullmatch('[0-9a-f]{40}',h) and int(size)>0
    assert '..' not in Path(path).parts and not Path(path).is_absolute()
    paths.append(path)
assert len(set(paths)) == len(paths)
print(f'OK: {len(modules)} modules, {len(ops)} method/path pairs, {len(fields)} field maps, {len(manifest)} pinned files; local references resolve.')
