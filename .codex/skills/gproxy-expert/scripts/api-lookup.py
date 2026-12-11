#!/usr/bin/env python3
"""Offline lookup of exact method + templated path. --full uses verified local OpenAPI."""
import argparse
import json
import sys
from collections import deque

from snapshot import API_VERSION, OPENAPI_PATH, PIN, REF, docs_directory, read_verified


def load_facts(name):
    result = json.loads((REF / name).read_text(encoding="utf-8"))
    if result.get("sourceCommit") != PIN or result.get("version") != API_VERSION:
        raise ValueError(f"Unexpected snapshot identity: {name}")
    return result


def get_references(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "$ref" and isinstance(v, str) and v.startswith("#/"):
                yield v
            else:
                yield from get_references(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from get_references(item)


def deref(spec, ref):
    x = spec
    for part in ref[2:].split("/"):
        x = x[part.replace("~1", "/").replace("~0", "~")]
    return x


def resolve(block, spec, max_refs):
    pending = deque(dict.fromkeys(get_references(block)))
    seen = set()
    missing = []
    refs = {}
    while pending and len(seen) < max_refs:
        key = pending.popleft()
        if key in seen:
            continue
        seen.add(key)
        try:
            value = deref(spec, key)
        except (KeyError, TypeError):
            missing.append(key)
            continue
        refs[key] = value
        pending.extend(r for r in get_references(value) if r not in seen)
    block["references"] = refs
    block["unresolved_references"] = sorted(set(missing))
    block["reference_limit_reached"] = any(r not in seen for r in pending)
    return block


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("method")
    p.add_argument("path")
    p.add_argument("--full", action="store_true", help="Use verified original OpenAPI, never downloads")
    p.add_argument("--directory", help="Local docs cache; also GPROXY_EXPERT_DOCS_DIR")
    p.add_argument("--max-refs", type=int, default=40, help="Bound number of expanded schema references")
    a = p.parse_args()
    if not 1 <= a.max_refs <= 3004:
        p.error("--max-refs must be between 1 and 3004")
    method = a.method.upper()
    key = f"{method} {a.path}"
    try:
        index = load_facts("api-contracts.json")
        management = load_facts("management-schema-facts.json")
        if management.get("openapiBlob") != index.get("openapiBlob"):
            raise ValueError("Offline contract snapshots disagree")
        ops = index["operations"]
        if key not in ops:
            print("Not in offline OpenAPI 4.3.2 index. Check installed version and templated path.")
            prefix = a.path.rsplit("/", 1)[0]
            print("Similar:", ", ".join(k for k in ops if prefix in k)[:1200])
            return 1
        if a.full:
            directory = docs_directory(a.directory)
            original = json.loads(read_verified(directory, OPENAPI_PATH))
            if original["info"]["version"] != API_VERSION:
                raise ValueError("Unexpected original OpenAPI version")
            item = original["paths"][a.path]
            block = {"mode": "verified-original", "sourceCommit": PIN, "version": API_VERSION,
                     "method": method, "path": a.path, "pathParameters": item.get("parameters", []),
                     "operation": item[method.lower()]}
            resolve(block, original, a.max_refs)
        else:
            block = {"mode": "offline-facts", "sourceCommit": PIN, "version": API_VERSION,
                     "method": method, "path": a.path, "contract": ops[key],
                     "limits": "Factual schema subset; admin/portal/OAuth references included. "
                               "Missing inference schemas and role/semantic rules require original "
                               "or runtime verification. Security schemes are not authorization."}
            resolve(block, {"components": {"schemas": management["schemas"]}}, a.max_refs)
        print(json.dumps(block, ensure_ascii=False, indent=2))
        return 0
    except (OSError, ValueError, KeyError) as error:
        print(f"Cannot use requested snapshot: {error}. "
              "Use offline-facts without --full or verify the local cache with fetch-upstream.py --check.",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
