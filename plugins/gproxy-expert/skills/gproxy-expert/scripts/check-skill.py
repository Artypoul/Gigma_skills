#!/usr/bin/env python3
"""Validate the offline knowledge package, without network or GPROXY access."""
import csv
import json
import re
from pathlib import Path

from snapshot import API_VERSION, PIN, REF, entries

ROOT = Path(__file__).resolve().parents[1]


def table(name):
    with (REF / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file, delimiter="\t"))


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def data(name):
    value = json.loads((REF / name).read_text(encoding="utf-8"))
    require(value.get("sourceCommit") == PIN, f"{name}: wrong pin")
    return value


def refs(obj):
    if isinstance(obj, dict):
        for key, value in obj.items():
            if key == "$ref" and isinstance(value, str) and value.startswith("#/components/schemas/"):
                yield value.rsplit("/", 1)[-1]
            else:
                yield from refs(value)
    elif isinstance(obj, list):
        for value in obj:
            yield from refs(value)


def main():
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    require(skill.startswith("---\nname: gproxy-expert\n"), "bad frontmatter name")
    require("\ndescription:" in skill, "missing description")
    modules = sorted(REF.glob("[0-9][0-9]-*.md"))
    require(len(modules) == 18, "expected 18 modules")
    # Validate local Markdown references in each knowledge module and the entry point.
    for file in [ROOT / "SKILL.md", ROOT / "README.md", *modules, REF / "SOURCES.md"]:
        for link in re.findall(r"\]\(([^)]+)\)", file.read_text(encoding="utf-8")):
            if "://" in link or link.startswith("#"):
                continue
            relative = link.split("#", 1)[0].strip()
            require((file.parent / relative).is_file(), f"{file.name}: broken link {link}")
    for module in modules:
        require(f"references/{module.name}" in skill, f"unreachable from SKILL.md: {module.name}")

    index = table("api-index.tsv")
    ops = {f"{r['method']} {r['path']}" for r in index}
    require(len(index) == len(ops) == 349, "duplicate/missing index operations")
    require(len({r["path"] for r in index}) == 241, "unexpected path count")
    fields = table("api-fields.tsv")
    require(len(fields) == 19, "legacy field-map count")
    contracts = data("api-contracts.json")
    management = data("management-schema-facts.json")
    require(contracts["version"] == management["version"] == API_VERSION, "API version mismatch")
    require(contracts["openapiBlob"] == management["openapiBlob"], "API blob mismatch")
    require(set(contracts["operations"]) == ops, "contracts != method/path index")
    schemas = management["schemas"]
    require(len(schemas) == 346, "management schema count")
    for row in fields:
        key = f"{row['method']} {row['path']}"
        require(key in ops, f"unknown legacy map: {key}")
        body = contracts["operations"][key]["request"]["content"]["application/json"]
        schema = schemas[body["$ref"].rsplit("/", 1)[-1]] if "$ref" in body else body
        required = set(filter(None, row["required"].split(",")))
        other = set(filter(None, row["other_fields"].split(",")))
        require(required == set(schema.get("required", [])), f"required mismatch: {key}")
        require(not (required & other), f"duplicate field: {key}")
        require(required | other == set(schema.get("properties", {})), f"field mismatch: {key}")
    require(set(refs(schemas)) <= set(schemas), "unresolved nested management schema")
    for key, contract in contracts["operations"].items():
        path = key.split(" ", 1)[1]
        if path.startswith(("/admin/", "/portal/")) or "/oauth/" in path:
            require(set(refs(contract)) <= set(schemas), f"unresolved management contract: {key}")
        require(isinstance(contract["parameters"], list) and bool(contract["responses"]),
                f"missing query or status facts: {key}")

    catalog = data("channel-index.json")
    require(catalog["version"] == API_VERSION, "channel version mismatch")
    ids = {x["id"] for x in catalog["channels"]}
    require(len(ids) == len(catalog["channels"]) == 41, "channel catalog count")
    require({"codex", "claudecode", "custom", "kiro", "glmcode"} <= ids, "missing channel")
    config = data("config-facts.json")
    require(set(config["bootSchema"]["properties"]) == set(config["defaults"]),
            "config keys/defaults mismatch")
    require("Input_InstanceSettingsPatch" in config["runtimeSchemas"], "missing runtime facts")

    manifest = entries()
    require(len(manifest) == 39, "snapshot file count")
    require(manifest["generated/openapi.json"][0] == contracts["openapiBlob"], "manifest API pin mismatch")
    require(manifest["generated/channels.json"][0] == catalog["sourceBlob"], "manifest channels pin mismatch")
    require(manifest["generated/configuration.schema.json"][0] == config["schemaBlob"],
            "manifest config schema pin mismatch")
    require(manifest["generated/configuration.defaults.json"][0] == config["defaultsBlob"],
            "manifest config defaults pin mismatch")
    coverage = table("coverage.tsv")
    require(len(coverage) == 39, "coverage count")
    require({r["source"] for r in coverage} == set(manifest), "unmapped documentation source")
    for row in coverage:
        require(row["depth"] in {"summary", "contract-facts", "orientation"}, "invalid coverage depth")
        for module in row["local_files"].split(","):
            require((REF / module).is_file(), f"coverage target missing: {module}")
    print(f"OK: {len(modules)} modules, {len(ops)} method/path pairs, {len(fields)} legacy field maps, "
          f"{len(schemas)} management schemas, {len(ids)} channels, {len(manifest)} covered sources; "
          "local references and snapshot facts resolve.")


if __name__ == "__main__":
    main()
