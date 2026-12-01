"""Resolve references by ORIGINAL path without modifying archived donor bytes."""
import argparse
import json
import posixpath
import re
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LOCAL = {"LOCAL", "LOCAL_DIRECTORY", "LOCAL_ANCHOR"}


def markdown_lines(data):
    """Exclude fenced examples; preserve original line numbering."""
    fence = None
    for line in data.splitlines():
        match = re.match(r"^\s{0,3}([~]{3,}|[\x60]{3,})", line)
        if match:
            marker = match.group(1)
            if fence is None:
                fence = marker
            elif marker[0] == fence[0] and len(marker) >= len(fence):
                fence = None
            yield ""
        else:
            yield "" if fence else line


def slug(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"<[^>]+>", "", text).strip().lower()
    return "".join("-" if c.isspace() else c for c in text
                   if c.isspace() or c in "-_" or unicodedata.category(c)[0] in "LMN")


def anchors(data):
    """Approximate GitHub Markdown heading IDs, duplicate suffixes and HTML anchors."""
    result = set()
    seen = Counter()
    previous = ""
    for line in markdown_lines(data):
        result.update(re.findall(r'<(?:a|span)\b[^>]*\b(?:id|name)=["\x27]([^"\x27]+)["\x27]', line))
        match = re.match(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$", line)
        heading = match.group(1) if match else previous if previous.strip() and re.fullmatch(r"\s{0,3}(?:=+|-+)\s*", line) else None
        if heading:
            base = slug(heading)
            candidate = base if seen[base] == 0 else f"{base}-{seen[base]}"
            while candidate in result:
                seen[base] += 1
                candidate = f"{base}-{seen[base]}"
            seen[base] += 1
            if candidate:
                result.add(candidate)
        previous = line
    return result


class Resolver:
    def __init__(self, root=ROOT):
        self.root = root
        catalogue = json.loads((root / "sources.json").read_text(encoding="utf-8"))
        self.sources = {s["id"]: s for s in catalogue["sources"]}
        self.files = {}
        for source in self.sources.values():
            manifest = root / source["inventory"]
            inventory = json.loads(manifest.read_text(encoding="utf-8"))
            self.files[source["id"]] = {
                f["path"]: (Path(source["inventory"]).parent / f["destination"]).as_posix()
                for f in inventory["files"]
            }
        self.lock = json.loads((root / "references/dependency-lock.json").read_text(encoding="utf-8"))

    def local(self, source, target, fragment):
        files = self.files[source]
        if target in files:
            dest = files[target]
            path = self.root / dest
            if not path.is_file():
                return {"status": "MISSING_ARCHIVE_FILE", "path": dest}
            if not fragment:
                return {"status": "LOCAL", "path": dest}
            suffix = "#" + fragment
            if path.suffix.lower() not in {".md", ".markdown"} and not re.fullmatch(r"L\d+(?:-L\d+)?", fragment):
                return {"status": "LOCAL_ANCHOR_UNVERIFIED", "path": dest + suffix}
            try:
                data = path.read_text(encoding="utf-8")
            except UnicodeError:
                return {"status": "LOCAL_ANCHOR_UNVERIFIED", "path": dest + suffix}
            line = re.fullmatch(r"L(\d+)(?:-L(\d+))?", fragment)
            found = (1 <= int(line.group(1)) <= int(line.group(2) or line.group(1)) <= len(data.splitlines())
                     if line else fragment in anchors(data))
            return {"status": "LOCAL_ANCHOR" if found else "LOCAL_ANCHOR_UNRESOLVED", "path": dest + suffix}
        if any(key.startswith(target.rstrip("/") + "/") for key in files):
            return {"status": "LOCAL_DIRECTORY", "original": target}
        return None

    def pinned(self, source_id, target, fragment):
        source = self.sources[source_id]
        suffix = "#" + quote(fragment, safe="-_:") if fragment else ""
        for dep in self.lock["dependencies"]:
            if (dep["repository"], dep["commit"]) != (source["repository"], source["commit"]):
                continue
            if any(x["path"] == target for x in dep.get("metadata", [])):
                return {"status": "EXTERNAL_PINNED_FILE", "href": "https://github.com/" + source["repository"] + "/blob/" + source["commit"] + "/" + quote(target, safe="/") + suffix}
            for item in dep.get("source_roots", []):
                if target == item["path"] or target.startswith(item["path"] + "/"):
                    kind = "tree" if target == item["path"] else "blob"
                    return {"status": "EXTERNAL_PINNED_TREE" if kind == "tree" else "EXTERNAL_PINNED_TREE_PATH_UNVERIFIED",
                            "href": "https://github.com/" + source["repository"] + "/" + kind + "/" + source["commit"] + "/" + quote(target, safe="/") + suffix}
        return {"status": "UNRESOLVED_PINNED", "href": "https://github.com/" + source["repository"] + "/blob/" + source["commit"] + "/" + quote(target, safe="/") + suffix}

    def resolve(self, source_id, origin, href):
        if source_id not in self.sources or origin not in self.files[source_id]:
            raise ValueError("Unknown source or original path")
        try:
            url = urlsplit(href)
        except ValueError:
            return {"status": "MALFORMED_LINK", "href": href}
        fragment = unquote(url.fragment)
        if url.scheme or url.netloc:
            # Only exact pinned GitHub URLs can resolve to archived files.
            if url.scheme == "https" and url.netloc == "github.com" and not url.query:
                parts = unquote(url.path).strip("/").split("/")
                if len(parts) >= 5 and parts[2] in {"blob", "tree"}:
                    for key, source in self.sources.items():
                        if ("/".join(parts[:2]), parts[3]) == (source["repository"], source["commit"]):
                            target = "/".join(parts[4:])
                            return self.local(key, target, fragment) or self.pinned(key, target, fragment)
            return {"status": "EXTERNAL_UNVERIFIED", "href": href}
        if url.query:
            return {"status": "QUERY_LINK_UNVERIFIED", "href": href}
        target = unquote(url.path)
        if "\\" in target or "\0" in target:
            return {"status": "MALFORMED_LINK", "href": href}
        target = (posixpath.normpath(target.lstrip("/")) if target.startswith("/") else
                  posixpath.normpath(posixpath.join(posixpath.dirname(origin), target)) if target else origin)
        if target == ".." or target.startswith("../"):
            return {"status": "UNRESOLVED_OUTSIDE_REPO", "href": href}
        result = self.local(source_id, target, fragment)
        if result:
            return result
        source = self.sources[source_id]
        for key, other in self.sources.items():
            if key != source_id and (other["repository"], other["commit"]) == (source["repository"], source["commit"]):
                result = self.local(key, target, fragment)
                if result:
                    return result
        return self.pinned(source_id, target, fragment)

    def scan(self):
        results = []
        # Inline and reference-definition Markdown links; fenced examples ignored.
        # This is not a full CommonMark parser; unresolved anchors/paths stay explicit.
        for source, files in self.files.items():
            for origin, destination in files.items():
                if not origin.lower().endswith((".md", ".markdown")):
                    continue
                path = self.root / destination
                if not path.is_file():
                    results.append({"source": source, "origin": origin, "status": "MISSING_ARCHIVE_FILE", "path": destination})
                    continue
                for line in markdown_lines(path.read_text(encoding="utf-8")):
                    links = re.findall(r"\]\((?:<([^>]+)>|([^)\s]+))(?:\s+[^)]*)?\)", line)
                    hrefs = [a or b for a, b in links]
                    match = re.match(r"^\s{0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))", line)
                    if match:
                        hrefs.append(match.group(1) or match.group(2))
                    for href in hrefs:
                        result = self.resolve(source, origin, href)
                        if result["status"] not in LOCAL:
                            results.append({"source": source, "origin": origin, "link": href, **result})
        return results

    def required(self):
        return [{**link, **self.resolve(link["source"], link["origin"], link["href"])} for link in self.lock["required_links"]]


def resolve(source_id, origin, href, root=ROOT):
    return Resolver(root).resolve(source_id, origin, href)


def scan(root=ROOT):
    return Resolver(root).scan()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?")
    parser.add_argument("origin", nargs="?")
    parser.add_argument("href", nargs="?")
    parser.add_argument("--scan", action="store_true")
    parser.add_argument("--required", action="store_true")
    args = parser.parse_args()
    resolver = Resolver()
    if args.required:
        result = resolver.required()
    elif args.scan:
        result = resolver.scan()
    elif all((args.source, args.origin, args.href)):
        result = resolver.resolve(args.source, args.origin, args.href)
    else:
        parser.error("Provide source origin href, or --scan/--required")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.required and any(item["status"] not in LOCAL for item in result):
        raise SystemExit(2)
