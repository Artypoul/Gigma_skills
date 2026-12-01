#!/usr/bin/env python3
"""Read-only package integrity checks; these do not establish backend readiness."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit


EXPECTED_SOURCES = {
    "fastapi/fastapi": "MIT",
    "georgekhananaev/claude-skills-vault": "MIT",
    "Jeffallan/claude-skills": "MIT",
    "iktakahiro/python-fastapi-ddd-skill": "Apache-2.0",
    "wshobson/agents": "MIT",
}
ARCHIVE_ROOT = "references/upstream"


def digest(kind: str, data: bytes) -> str:
    return hashlib.sha1(kind.encode() + b" " + str(len(data)).encode() + b"\0" + data).hexdigest()


def hash_value(value: object, size: int) -> bool:
    return isinstance(value, str) and re.fullmatch(rf"[0-9a-f]{{{size}}}", value) is not None


def relative_name(value: object) -> bool:
    if not isinstance(value, str) or not value or "\\" in value or "\0" in value:
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and not re.match(r"^[A-Za-z]:", value) and all(
        part not in {"", ".", ".."} for part in value.split("/")
    ) and path.as_posix() == value


def unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def checked_file(root: Path, name: object, errors: list[str], prefix: str | None = None) -> Path | None:
    if not relative_name(name) or (prefix and not str(name).startswith(prefix + "/")):
        errors.append(f"invalid or escaping destination: {name!r}")
        return None
    path = root / str(name)
    if not path.resolve().is_relative_to(root.resolve()):
        errors.append(f"destination escapes skill root: {name}")
        return None
    cursor = root
    for part in PurePosixPath(str(name)).parts:
        cursor /= part
        if cursor.is_symlink():
            errors.append(f"symlink is not allowed: {name}")
            return None
    if not path.is_file():
        errors.append(f"missing file: {name}")
        return None
    return path


def git_tree_hash(files: list[dict], scope: str) -> str:
    """Rebuild an original Git subtree, including mode and directory ordering."""
    tree: dict = {}
    for record in files:
        relative = record["path"][len(scope) + 1:]
        parts = relative.split("/")
        node = tree
        for part in parts[:-1]:
            entry = node.setdefault(part, {})
            if not isinstance(entry, dict):
                raise ValueError("file/directory path collision")
            node = entry
        if parts[-1] in node:
            raise ValueError("duplicate tree path")
        node[parts[-1]] = (record["mode"], record["blob_sha"])

    def encode(node: dict) -> str:
        rows = []
        for name, entry in sorted(node.items(), key=lambda item: (
            item[0] + ("/" if isinstance(item[1], dict) else "")
        ).encode("utf-8")):
            mode, sha = ("40000", encode(entry)) if isinstance(entry, dict) else entry
            rows.append(mode.encode() + b" " + name.encode("utf-8") + b"\0" + bytes.fromhex(sha))
        return digest("tree", b"".join(rows))

    return encode(tree)


def tree_listing_hash(files: list[dict]) -> str:
    listing = "".join(f"{row['mode']} blob {row['blob_sha']}\t{row['path']}\n"
                      for row in sorted(files, key=lambda row: row["path"]))
    return hashlib.sha256(listing.encode("utf-8")).hexdigest()


def validate_archive(skill_root: Path) -> list[str]:
    """Check locked bytes and selected Git trees without network or execution."""
    root = Path(skill_root)
    errors: list[str] = []
    if root.is_symlink():
        return ["skill root must not be a symlink"]
    manifest_path = checked_file(root, "sources.json", errors)
    if manifest_path is None:
        return errors
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"), object_pairs_hook=unique_object)
    except (OSError, ValueError) as exc:
        return [f"invalid sources.json: {exc}"]
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        return ["sources.json must be a schema_version 1 object"]
    if manifest.get("archive_root") != ARCHIVE_ROOT:
        errors.append(f"archive_root must be {ARCHIVE_ROOT!r}")
    if manifest.get("archive_layout") != "scope-roots-v1":
        errors.append("archive_layout must be 'scope-roots-v1'")
    sources = manifest.get("sources")
    if not isinstance(sources, list) or not all(isinstance(item, dict) for item in sources):
        return errors + ["sources must be an array of source objects"]
    repositories = [source.get("repository") for source in sources]
    if sorted(str(value) for value in repositories) != sorted(EXPECTED_SOURCES):
        errors.append("source repositories must contain each of the five declared donors exactly once")
    destinations: set[str] = set()
    identifiers: set[str] = set()
    source_files = 0
    skill_files = 0
    source_bytes = 0
    skill_directories = 0
    supplemental_needed: set[str] = set()

    for source in sources:
        label = str(source.get("id", "<missing-id>"))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", label) or label in identifiers:
            errors.append(f"invalid or duplicate source id: {label}")
        identifiers.add(label)
        expected_license = EXPECTED_SOURCES.get(source.get("repository")) if isinstance(source.get("repository"), str) else None
        if source.get("license") != expected_license or expected_license is None:
            errors.append(f"{label}: incorrect license declaration")
        for key in ("commit", "tree_root_sha"):
            if not hash_value(source.get(key), 40):
                errors.append(f"{label}: {key} must be a pinned full Git SHA")
        records = source.get("files")
        inventory = source.get("scope_inventory")
        scopes = source.get("scope")
        if not isinstance(records, list) or not all(isinstance(row, dict) for row in records):
            errors.append(f"{label}: files must be an array of objects")
            continue
        if not isinstance(inventory, list) or not all(isinstance(row, dict) for row in inventory):
            errors.append(f"{label}: scope_inventory must be an array of objects")
            continue
        if not isinstance(scopes, list) or not all(relative_name(value) for value in scopes):
            errors.append(f"{label}: invalid selected scopes")
            continue
        if len(set(scopes)) != len(scopes) or sorted(scopes) != sorted(str(row.get("path")) for row in inventory):
            errors.append(f"{label}: scope inventory does not match selected scopes")
        scope_locations: list[dict] = []
        seen_scope_destinations: set[str] = set()
        source_prefix = f"{ARCHIVE_ROOT}/{label}/"
        for scope in inventory:
            prefix, kind, destination = scope.get("path"), scope.get("kind"), scope.get("destination")
            if not relative_name(prefix) or not isinstance(kind, str) or kind not in {"tree", "blob"}:
                continue  # The scope inventory check below reports malformed source entries.
            if not relative_name(destination) or not destination.startswith(source_prefix):
                errors.append(f"{label}: invalid scope destination: {destination!r}")
                continue
            alias = destination[len(source_prefix):]
            alias_ok = re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", alias) if kind == "tree" else alias == PurePosixPath(prefix).name
            if not alias_ok or destination in seen_scope_destinations:
                errors.append(f"{label}: invalid or duplicate scope destination: {destination!r}")
                continue
            seen_scope_destinations.add(destination)
            scope_locations.append(scope)
        paths: dict[str, dict] = {}
        valid_records: list[dict] = []
        for row in records:
            original = row.get("path")
            dest = row.get("destination")
            if not relative_name(original):
                errors.append(f"{label}: invalid original path {original!r}")
                continue
            if original in paths:
                errors.append(f"{label}: duplicate original path {original}")
            paths[original] = row
            owners = [scope for scope in scope_locations if
                      (scope["kind"] == "blob" and original == scope["path"]) or
                      (scope["kind"] == "tree" and original.startswith(scope["path"] + "/"))]
            expected_dest = None
            if len(owners) != 1:
                errors.append(f"{label}: file requires exactly one valid scope destination: {original}")
            else:
                owner = owners[0]
                expected_dest = owner["destination"]
                if owner["kind"] == "tree":
                    source_path = PurePosixPath(original[len(owner["path"]) + 1:])
                    if source_path.name == "SKILL.md":
                        source_path = source_path.with_name("UPSTREAM-SKILL.md")
                    expected_dest += "/" + source_path.as_posix()
            if dest != expected_dest:
                errors.append(f"{label}: destination does not match scope mapping: {dest!r}")
            if isinstance(dest, str):
                if dest in destinations:
                    errors.append(f"duplicate destination: {dest}")
                destinations.add(dest)
            path = checked_file(root, dest, errors, ARCHIVE_ROOT)
            metadata_ok = hash_value(row.get("blob_sha"), 40) and hash_value(row.get("sha256"), 64)
            metadata_ok = metadata_ok and isinstance(row.get("mode"), str) and row["mode"] in {"100644", "100755"}
            metadata_ok = metadata_ok and type(row.get("size")) is int and row["size"] >= 0
            if not metadata_ok:
                errors.append(f"{label}: invalid file metadata for {original}")
                continue
            valid_records.append(row)
            if path is not None:
                try:
                    raw = path.read_bytes()
                except OSError as exc:
                    errors.append(f"cannot read {dest}: {exc}")
                    continue
                if len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"] or digest("blob", raw) != row["blob_sha"]:
                    errors.append(f"checksum/size mismatch: {dest}")
            source_bytes += row["size"]
        covered: set[str] = set()
        local_skill_files = 0
        for scope in inventory:
            prefix = scope.get("path")
            kind = scope.get("kind")
            if not relative_name(prefix) or not isinstance(kind, str) or kind not in {"tree", "blob"} or not hash_value(scope.get("object_sha"), 40):
                errors.append(f"{label}: invalid scope inventory entry")
                continue
            members = [row for row in valid_records if row["path"] == prefix] if kind == "blob" else [
                row for row in valid_records if row["path"].startswith(prefix + "/")
            ]
            member_paths = {row["path"] for row in members}
            if covered & member_paths:
                errors.append(f"{label}: overlapping scopes at {prefix}")
            covered.update(member_paths)
            if type(scope.get("file_count")) is not int or scope["file_count"] != len(members) or not members:
                errors.append(f"{label}: scope file count mismatch: {prefix}")
            try:
                actual_sha = git_tree_hash(members, prefix) if kind == "tree" else (members[0]["blob_sha"] if len(members) == 1 else None)
                if actual_sha != scope["object_sha"]:
                    errors.append(f"{label}: scope {kind} hash mismatch: {prefix}")
            except ValueError as exc:
                errors.append(f"{label}: invalid scope tree {prefix}: {exc}")
            if kind == "tree":
                skill_directories += 1
                local_skill_files += len(members)
                if prefix + "/SKILL.md" not in member_paths:
                    errors.append(f"{label}: selected skill tree lacks SKILL.md: {prefix}")
        if covered != set(paths):
            errors.append(f"{label}: files are not exactly covered by selected scopes")
        if source.get("tree_file_count") != len(records) or source.get("skill_file_count") != local_skill_files:
            errors.append(f"{label}: source file counts do not match inventory")
        if len(valid_records) == len(records) and tree_listing_hash(valid_records) != source.get("tree_listing_sha256"):
            errors.append(f"{label}: tree listing checksum mismatch")
        source_files += len(records)
        skill_files += local_skill_files
        basis = source.get("license_basis")
        if not isinstance(basis, dict):
            errors.append(f"{label}: missing license basis")
            continue
        license_path = "README.md" if expected_license == "Apache-2.0" else "LICENSE"
        license_kind = "readme-and-skill-frontmatter-declaration" if expected_license == "Apache-2.0" else "license-file"
        record = paths.get(license_path)
        if basis.get("path") != license_path or basis.get("kind") != license_kind or not record or basis.get("destination") != record.get("destination"):
            errors.append(f"{label}: missing or invalid required license evidence")
        if expected_license == "Apache-2.0":
            if not basis.get("declaration") or basis.get("supplemental_license") != "licenses/APACHE-2.0.txt":
                errors.append(f"{label}: Apache declaration requires the supplemental license")
            supplemental_needed.add("licenses/APACHE-2.0.txt")

    archive = root / ARCHIVE_ROOT
    actual_files = {path.relative_to(root).as_posix() for path in archive.rglob("*") if path.is_file()}
    for path in archive.rglob("*"):
        if path.is_symlink():
            errors.append(f"symlink is not allowed: {path.relative_to(root)}")
    for name in sorted(actual_files - destinations):
        errors.append(f"extra archive file: {name}")
    for name in sorted(destinations - actual_files):
        errors.append(f"archive inventory file missing: {name}")
    supplements = manifest.get("supplemental_licenses")
    if not isinstance(supplements, list) or not all(isinstance(row, dict) for row in supplements):
        return errors + ["supplemental_licenses must be an array of objects"]
    seen_supplements: set[str] = set()
    for row in supplements:
        dest = row.get("destination")
        if isinstance(dest, str):
            if dest in seen_supplements:
                errors.append(f"duplicate supplemental license: {dest}")
            seen_supplements.add(dest)
        path = checked_file(root, dest, errors, "licenses")
        if row.get("spdx") != "Apache-2.0" or row.get("url") != "https://www.apache.org/licenses/LICENSE-2.0.txt" or not row.get("provenance"):
            errors.append("supplemental Apache license provenance is invalid")
        if path is not None:
            raw = path.read_bytes()
            if len(raw) != row.get("size") or hashlib.sha256(raw).hexdigest() != row.get("sha256"):
                errors.append(f"supplemental license checksum/size mismatch: {dest}")
    if seen_supplements != supplemental_needed:
        errors.append("supplemental licenses do not match declared license requirements")
    expected_totals = {
        "source_count": len(sources), "skill_directories": skill_directories,
        "skill_files": skill_files, "archive_files": source_files,
        "archive_bytes": source_bytes, "supplemental_license_files": len(supplements),
    }
    if manifest.get("totals") != expected_totals:
        errors.append("totals do not match archive inventory")
    return errors


def validate_local_links(root: Path) -> list[str]:
    errors: list[str] = []
    documents = [root / "SKILL.md", root / "UPSTREAM.md", *sorted((root / "references").glob("*.md")), *sorted((root / "assets").glob("*.md"))]
    for document in documents:
        if not document.is_file():
            errors.append(f"missing local guide: {document.relative_to(root)}")
            continue
        text = re.sub(r"```.*?```", "", document.read_text(encoding="utf-8"), flags=re.S)
        for target in re.findall(r"\]\(([^)]+)\)", text):
            target = target.split(maxsplit=1)[0].strip("<>")
            parsed = urlsplit(target)
            if parsed.scheme or parsed.netloc or not parsed.path:
                continue
            path = document.parent / unquote(parsed.path)
            if not path.resolve().is_relative_to(root.resolve()) or not path.is_file() or path.is_symlink():
                errors.append(f"broken or escaping local link: {document.relative_to(root)} -> {target}")
    return errors


def verify_package(skill_root: Path) -> list[str]:
    root = Path(skill_root)
    errors = validate_archive(root)
    active = {path.relative_to(root).as_posix() for path in root.rglob("SKILL.md")}
    if active != {"SKILL.md"}:
        errors.append(f"only the package entrypoint may be named SKILL.md: {sorted(active)}")
    checked_file(root, "LICENSE", errors)
    for path in root.rglob("*"):
        if path.is_symlink():
            errors.append(f"symlink is not allowed: {path.relative_to(root)}")
    errors.extend(validate_local_links(root))
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args(argv)
    errors = verify_package(args.skill_root)
    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        print("Package integrity FAILED; backend correctness and readiness were not evaluated.")
        return 1
    print("Package integrity OK: exact archive bytes, Git scope trees, licenses and local links.")
    print("Read-only/offline verification; no upstream code executed. Backend readiness was not evaluated.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
