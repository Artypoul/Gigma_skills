"""Constrained, read-only OOXML reader using Python standard library.
No macro execution, formula evaluation, external links, or workbook writes.
The trusted Node host selects the path and synthetic file allowlist.
"""
import hashlib
import io
import json
import math
import posixpath
import re
import sys
import xml.etree.ElementTree as ET
import zipfile

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
MAX_FILE = 16 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024

def tag(n):
    return "{" + NS + "}" + n

def require(condition):
    if not condition:
        raise ValueError("UNSUPPORTED_OR_INCOMPLETE_XLSX")

def xml(z, name):
    b = z.read(name)
    require(len(b) <= MAX_FILE)
    text = b.decode("utf-8-sig")
    require("<!DOCTYPE" not in text.upper() and "<!ENTITY" not in text.upper())
    return ET.fromstring(text)

def text_runs(element):
    if element is None:
        return ""
    return "".join(n.text or "" for n in element.iter(tag("t")))

def address(a):
    m = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", a or "")
    require(m is not None)
    column = 0
    for ch in m.group(1):
        column = column * 26 + ord(ch) - 64
    row = int(m.group(2))
    require(row <= 10000 and column <= 256)
    return row, column

def parse_cell(c, shared):
    t = c.get("t", "n")
    v = c.find(tag("v"))
    f = c.find(tag("f"))
    raw = None if v is None else v.text
    value = None
    kind = "blank"
    if t == "s" and raw is not None:
        i = int(raw)
        require(0 <= i < len(shared))
        value, kind = shared[i], "string"
    elif t == "inlineStr":
        value, kind = text_runs(c.find(tag("is"))), "string"
    elif t in ("str", "d") and raw is not None:
        value, kind = raw, "string"
    elif t == "b" and raw is not None:
        require(raw in ("0", "1"))
        value, kind = raw == "1", "boolean"
    elif t == "e":
        kind = "error"
    elif t == "n" and raw is not None:
        value = float(raw)
        require(math.isfinite(value))
        if value.is_integer() and abs(value) <= 9007199254740991:
            value = int(value)
        kind = "number"
    else:
        require(raw is None and t in ("n", "s", "str", "d", "b"))
    return {"value": value, "type": kind, "formula": None if f is None else "=" + (f.text or ""),
            "formulaAttributes": None if f is None else f.attrib, "style": c.get("s"),
            "raw": raw, "rawType": t}

def read_book(path):
    with open(path, "rb") as f:
        blob = f.read(MAX_FILE + 1)
    require(len(blob) <= MAX_FILE)
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        info = z.infolist()
        require(len(info) <= 2048 and sum(x.file_size for x in info) <= MAX_EXPANDED)
        names = {x.filename for x in info}
        require(len(names) == len(info))
        for x in info:
            name = x.filename
            require(not name.startswith("/") and "\\" not in name and ".." not in name.split("/")
                    and not x.flag_bits & 1 and x.file_size <= MAX_FILE
                    and x.file_size <= max(100000, x.compress_size * 1000))
        require("xl/workbook.xml" in names and "xl/_rels/workbook.xml.rels" in names
                and "[Content_Types].xml" in names)
        require(not any("vbaproject" in n.lower() or n.startswith("xl/externalLinks/") for n in names))
        wb = xml(z, "xl/workbook.xml")
        require(wb.tag == tag("workbook"))
        rels = xml(z, "xl/_rels/workbook.xml.rels")
        relation = {}
        for r in rels:
            if r.tag == "{" + PKG + "}Relationship":
                rid, target = r.get("Id"), r.get("Target")
                require(rid and target and rid not in relation)
                relation[rid] = (target, r.get("Type", ""), r.get("TargetMode"))
        shared = []
        if "xl/sharedStrings.xml" in names:
            shared = [text_runs(si) for si in xml(z, "xl/sharedStrings.xml").findall(tag("si"))]
        prop = wb.find(tag("workbookPr"))
        date1904 = prop is not None and prop.get("date1904") in ("1", "true")
        sheets = []
        total = 0
        sheet_nodes = wb.find(tag("sheets"))
        require(sheet_nodes is not None and len(sheet_nodes) > 0)
        for sh in sheet_nodes:
            sid, title, rid = sh.get("sheetId"), sh.get("name"), sh.get("{" + REL + "}id")
            require(sid and title and rid in relation)
            target, kind, mode = relation[rid]
            require(kind.endswith("/worksheet") and mode != "External")
            file = target[1:] if target.startswith("/") else posixpath.normpath("xl/" + target)
            require(file.startswith("xl/worksheets/") and file in names)
            tree = xml(z, file)
            require(tree.tag == tag("worksheet"))
            rows = {}
            row_count, col_count = 1, 1
            dimension = tree.find(tag("dimension"))
            if dimension is not None:
                dim = dimension.get("ref", "").split(":")
                require(len(dim) in (1, 2))
                r, c = address(dim[-1])
                row_count, col_count = max(row_count, r), max(col_count, c)
            data = tree.find(tag("sheetData"))
            require(data is not None)
            for rn in data.findall(tag("row")):
                n = int(rn.get("r", "0"))
                require(1 <= n <= 10000 and n not in rows)
                vals = {}
                for c in rn.findall(tag("c")):
                    rr, cc = address(c.get("r"))
                    require(rr == n and cc not in vals)
                    vals[cc] = parse_cell(c, shared)
                    col_count = max(col_count, cc)
                rows[n] = (rn.get("hidden") in ("1", "true"), rn.attrib, vals)
                row_count = max(row_count, n)
            total += row_count * col_count
            require(total <= 100000)
            grid = []
            for n in range(1, row_count + 1):
                hidden, attrs, vals = rows.get(n, (False, {}, {}))
                grid.append({"index": n, "hidden": hidden, "metadata": attrs, "cells": [
                    {"column": c, **vals.get(c, {"value": None, "type": "blank", "formula": None, "style": None})}
                    for c in range(1, col_count + 1)]})
            structures = {}
            for name in ("mergeCells", "sheetProtection", "cols", "conditionalFormatting", "dataValidations", "autoFilter", "sheetFormatPr"):
                structures[name] = [ET.tostring(x, encoding="unicode") for x in tree.findall(tag(name))]
            sheets.append({"id": sid, "title": title, "rowCount": row_count, "columnCount": col_count,
                           "hidden": sh.get("state", "visible") != "visible", "date1904": date1904,
                           "rows": grid, "structure": structures, "part": file})
        require(len({s["id"] for s in sheets}) == len(sheets))
        return {"provider": "xlsx", "version": hashlib.sha256(blob).hexdigest(),
                "sheets": sheets, "parts": sorted(names)}

if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2)
        print(json.dumps(read_book(sys.argv[1]), ensure_ascii=True, separators=(",", ":"), allow_nan=False))
    except Exception:
        print("XLSX_READ_FAILED", file=sys.stderr)
        sys.exit(1)
