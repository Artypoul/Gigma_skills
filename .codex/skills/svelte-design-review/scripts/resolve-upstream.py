"""Resolve references by ORIGINAL path without modifying archived donor bytes."""
import argparse
import json
import posixpath
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def resolve(source_id, origin, href, root=ROOT):
    catalog = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    source = next((s for s in catalog["sources"] if s["id"] == source_id), None)
    if source is None:
        raise ValueError("Unknown source")
    inventory = json.loads((root / source["inventory"]).read_text(encoding="utf-8"))
    files = {f["path"]: f for f in inventory["files"]}
    if origin not in files:
        raise ValueError("Unknown origin path")
    url = urlsplit(href)
    if url.scheme or url.netloc:
        return {"status": "EXTERNAL_UNVERIFIED", "href": href}
    target = unquote(url.path)
    if target.startswith("/"):
        target = posixpath.normpath(target.lstrip("/"))
    else:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(origin), target)) if target else origin
    if target == ".." or target.startswith("../"):
        return {"status": "UNRESOLVED_OUTSIDE_REPO", "href": href}
    suffix = ("#" + url.fragment) if url.fragment else ""
    if target in files:
        dest = (Path(source["inventory"]).parent / files[target]["destination"]).as_posix()
        if not (root / dest).is_file():
            return {"status": "MISSING_ARCHIVE_FILE", "path": dest}
        return {"status": "LOCAL_ANCHOR_UNVERIFIED" if suffix else "LOCAL", "path": dest + suffix}
    if any(key.startswith(target.rstrip("/") + "/") for key in files):
        return {"status": "LOCAL_DIRECTORY", "original": target}
    return {"status": "UNRESOLVED_PINNED", "href": "https://github.com/" + source["repository"] + "/blob/" + source["commit"] + "/" + quote(target, safe="/") + suffix}


def scan(root=ROOT):
    catalogue = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    results = []
    # Inline Markdown link candidates only; fenced examples/reference-style links
    # are not a complete parser. Anchors remain explicit unverified candidates.
    for source in catalogue["sources"]:
        manifest = root / source["inventory"]
        for item in json.loads(manifest.read_text(encoding="utf-8"))["files"]:
            if not item["path"].lower().endswith(".md"):
                continue
            data = (manifest.parent / item["destination"]).read_text(encoding="utf-8")
            for href in re.findall(r"\]\(([^)\s]+)\)", data):
                result = resolve(source["id"], item["path"], href, root)
                if result["status"] not in ("LOCAL", "LOCAL_DIRECTORY"):
                    results.append({"source": source["id"], "origin": item["path"], "link": href, **result})
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?")
    parser.add_argument("origin", nargs="?")
    parser.add_argument("href", nargs="?")
    parser.add_argument("--scan", action="store_true")
    args = parser.parse_args()
    if args.scan:
        result = scan()
    elif all((args.source, args.origin, args.href)):
        result = resolve(args.source, args.origin, args.href)
    else:
        parser.error("Provide source origin href, or --scan")
    print(json.dumps(result, ensure_ascii=False, indent=2))
