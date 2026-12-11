#!/usr/bin/env python3
"""Offline endpoint lookup; use exact templated paths, not real IDs."""
import argparse
import csv
import json
from pathlib import Path

REF = Path(__file__).resolve().parents[1] / 'references'


def table(filename):
    with (REF / filename).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def get_references(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == '$ref' and isinstance(v, str) and v.startswith('#/'):
                yield v
            else:
                yield from get_references(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from get_references(item)


def deref(spec, ref):
    x = spec
    for part in ref[2:].split('/'):
        x = x[part.replace('~1','/').replace('~0','~')]
    return x


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('method')
    p.add_argument('path')
    p.add_argument('--max-refs', type=int, default=100, help='Maximum referenced schemas to print')
    a = p.parse_args()
    method = a.method.upper()
    schema_file = REF / 'upstream/generated/openapi.json'
    if schema_file.is_file():
        spec = json.loads(schema_file.read_text(encoding='utf-8'))
        path_item = spec['paths'].get(a.path, {})
        op = path_item.get(method.lower())
        if op is not None:
            block = {'info': spec['info'], 'method': method, 'path': a.path, 'pathParameters':path_item.get('parameters',[]), 'operation': op, 'references': {}}
            pending = list(get_references(block))
            seen = set()
            while pending and len(seen) < a.max_refs:
                key = pending.pop(0)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    value = deref(spec, key)
                except (KeyError, TypeError):
                    value = {'unresolved': True}
                block['references'][key] = value
                pending.extend(r for r in get_references(value) if r not in seen)
            block['reference_limit_reached'] = bool(set(pending) - seen)
            print(json.dumps(block, ensure_ascii=False, indent=2))
            return 0
    rows = table('api-index.tsv')
    found = any(x['method'] == method and x['path'] == a.path for x in rows)
    if not found:
        print('Not in offline OpenAPI 4.3.2 index. Check installed version and templated path.')
        print('Similar paths:', ', '.join(sorted({x['path'] for x in rows if a.path.rsplit('/',1)[0] in x['path']})[:15]))
        return 1
    field = next((x for x in table('api-fields.tsv') if x['method']==method and x['path']==a.path), None)
    print(f'{method} {a.path}: present in pinned OpenAPI 4.3.2 index.')
    if field:
        print('Required:', field['required'] or '(none specified in JSON schema)')
        print('Other fields:', field['other_fields'] or '(none)')
    print('Full schema not loaded. Do not infer field types or allowed enum values. See references/10-api.md; optional scripts/fetch-upstream.py.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
