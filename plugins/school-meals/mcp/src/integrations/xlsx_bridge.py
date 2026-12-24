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
import os
import stat
import tempfile
import xml.etree.ElementTree as ET
import zipfile

NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006/relationships"
MAX_FILE = 16 * 1024 * 1024
MAX_EXPANDED = 64 * 1024 * 1024
MAX_SNAPSHOT = 32 * 1024 * 1024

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
    # Phonetic rPh annotations contain t elements too, but are not cell text.
    return "".join(n.text or "" for child in element
                   for n in ([child] if child.tag == tag("t") else
                             child.findall(tag("t")) if child.tag == tag("r") else []))

def address(a):
    m = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", a or "")
    require(m is not None)
    column = 0
    for ch in m.group(1):
        column = column * 26 + ord(ch) - 64
    row = int(m.group(2))
    require(row <= 10000 and column <= 256)
    return row, column

def cell_range(reference):
    require(isinstance(reference, str))
    parts = reference.split(":")
    require(len(parts) in (1, 2))
    r1, c1 = address(parts[0])
    r2, c2 = address(parts[-1])
    require(r1 <= r2 and c1 <= c2 and (r2-r1+1)*(c2-c1+1) <= 100000)
    return r1, c1, r2, c2

def expand_ranges(ranges):
    cells = {}
    for (r1, c1, r2, c2), metadata in ranges:
        require(len(cells) + (r2-r1+1)*(c2-c1+1) <= 100000)
        for r in range(r1, r2+1):
            for c in range(c1, c2+1):
                require((r, c) not in cells)
                cells[(r, c)] = metadata
    return cells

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

def plain_file(st):
    return (stat.S_ISREG(st.st_mode) and st.st_nlink == 1
            and not getattr(st, "st_file_attributes", 0) & 0x400)

def file_state(st):
    # CPython 3.12 Windows lstat exposes birth time as legacy st_ctime,
    # while fstat exposes the actual metadata change time. Compare the same
    # fields across path/handle; compare change time separately on the handle.
    epoch = getattr(st, "st_birthtime_ns", st.st_ctime_ns) if os.name == "nt" else st.st_ctime_ns
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, epoch)

def read_blob(path):
    # Reject aliases/reparse points, special files and replacement during a
    # read. O_NOFOLLOW/O_NONBLOCK protect the final component where available.
    before = os.lstat(path)
    require(plain_file(before) and before.st_size <= MAX_FILE)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as f:
        opened = os.fstat(f.fileno())
        require(plain_file(opened) and file_state(opened) == file_state(before))
        blob = f.read(MAX_FILE + 1)
        after = os.fstat(f.fileno())
        current = os.lstat(path)
        require(plain_file(after) and plain_file(current)
                and file_state(after) == file_state(opened) == file_state(current)
                and after.st_ctime_ns == opened.st_ctime_ns
                and len(blob) == opened.st_size <= MAX_FILE)
    return blob

def encode_snapshot(snapshot):
    # Shared strings may be referenced thousands of times. Bound the encoded
    # projection incrementally before building an unbounded JSON string.
    encoder = json.JSONEncoder(ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    output = io.StringIO()
    size = 0
    for part in encoder.iterencode(snapshot):
        size += len(part)  # ensure_ascii means bytes == characters
        require(size < MAX_SNAPSHOT)
        output.write(part)
    return output.getvalue()

def read_book(path):
    blob = read_blob(path)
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
            require(all(len(s.encode("utf-16-le")) <= 65534 for s in shared))
        prop = wb.find(tag("workbookPr"))
        date1904 = prop is not None and prop.get("date1904") in ("1", "true")
        sheets = []
        sheet_parts = set()
        total = 0
        sheet_nodes = wb.find(tag("sheets"))
        require(sheet_nodes is not None and len(sheet_nodes) > 0)
        for sh in sheet_nodes:
            sid, title, rid = sh.get("sheetId"), sh.get("name"), sh.get("{" + REL + "}id")
            require(sid and title and rid in relation)
            target, kind, mode = relation[rid]
            require(kind.endswith("/worksheet") and mode != "External")
            file = target[1:] if target.startswith("/") else posixpath.normpath("xl/" + target)
            require(file.startswith("xl/worksheets/") and file in names and file not in sheet_parts)
            sheet_parts.add(file)
            tree = xml(z, file)
            require(tree.tag == tag("worksheet"))
            rows = {}
            formula_ranges, merged_ranges = [], []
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
                    f = c.find(tag("f"))
                    if f is not None and f.get("t") in ("array", "dataTable"):
                        ref = f.get("ref")
                        bounds = cell_range(ref)
                        require(bounds[:2] == (rr, cc))
                        formula_ranges.append((bounds, {"kind": f.get("t"), "anchor": c.get("r"), "ref": ref}))
                    col_count = max(col_count, cc)
                rows[n] = (rn.get("hidden") in ("1", "true"), rn.attrib, vals)
                row_count = max(row_count, n)
            for merges in tree.findall(tag("mergeCells")):
                for item in merges.findall(tag("mergeCell")):
                    ref = item.get("ref")
                    bounds = cell_range(ref)
                    merged_ranges.append((bounds, {"anchor": ref.split(":")[0], "ref": ref}))
            for bounds, _ in formula_ranges + merged_ranges:
                row_count, col_count = max(row_count, bounds[2]), max(col_count, bounds[3])
            total += row_count * col_count
            require(total <= 100000)
            # Only array/data-table ranges imply formula ownership for cells
            # without a local f. Shared ranges permit explicit literal overrides.
            formulas, merges = expand_ranges(formula_ranges), expand_ranges(merged_ranges)
            grid = []
            for n in range(1, row_count + 1):
                hidden, attrs, vals = rows.get(n, (False, {}, {}))
                grid.append({"index": n, "hidden": hidden, "metadata": attrs, "cells": [
                    {"column": c, **vals.get(c, {"value": None, "type": "blank", "formula": None, "style": None}),
                     **({"formulaRange": formulas[(n, c)]} if (n, c) in formulas else {}),
                     **({"mergedRange": merges[(n, c)]} if (n, c) in merges else {})}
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

def write_copy(path, request):
    """Write a narrow simple-worksheet subset to an explicitly registered copy.
    No formula replacement or recalculation. Keep every other ZIP part byte-for-byte.
    Reject protection, merged target cells, drawings/tables and unknown worksheet
    extension markup rather than silently damage unsupported templates.
    """
    snapshot = read_book(path)
    require(snapshot["version"] == request["expectedVersion"])
    blob = read_blob(path)
    require(hashlib.sha256(blob).hexdigest() == snapshot["version"])
    changes = request["changes"]
    require(isinstance(changes, list) and 0 < len(changes) <= 10000)
    sheets = {s["id"]: s for s in snapshot["sheets"]}
    by_part = {}
    seen = set()
    for change in changes:
        s = sheets.get(change["sheetId"])
        r, c, value = change["row"], change["column"], change["value"]
        require(s is not None and type(r) is int and type(c) is int
                and 1 <= r <= s["rowCount"] and 1 <= c <= s["columnCount"])
        k = (s["id"], r, c)
        cell = s["rows"][r-1]["cells"][c-1]
        require(k not in seen and cell["formula"] is None
                and "formulaRange" not in cell and "mergedRange" not in cell)
        seen.add(k)
        require(value is None or type(value) is str and len(value.encode("utf-16-le")) // 2 <= 32767
                or type(value) in (int, float) and math.isfinite(value))
        by_part.setdefault(s["part"], []).append(change)
    ET.register_namespace("", NS)
    ET.register_namespace("r", REL)
    with zipfile.ZipFile(io.BytesIO(blob)) as zin:
        modified = {}
        for part, edits in by_part.items():
            root = xml(zin, part)
            require(not any(root.find(tag(n)) is not None for n in (
                "sheetProtection", "drawing", "legacyDrawing", "tableParts",
                "pivotTableParts", "extLst")))
            # This writer supports only basic main-namespace worksheet markup.
            require(all(n.tag.startswith("{" + NS + "}") and
                        all(not a.startswith("{") or a.startswith("{" + REL + "}") or
                            a.startswith("{http://www.w3.org/XML/1998/namespace}")
                            for a in n.attrib) for n in root.iter()))
            data = root.find(tag("sheetData"))
            require(data is not None)
            for e in edits:
                r, c, v = e["row"], e["column"], e["value"]
                rn = next((x for x in data.findall(tag("row")) if int(x.get("r")) == r), None)
                if rn is None:
                    rn = ET.Element(tag("row"), {"r": str(r)})
                    idx = next((i for i, x in enumerate(data) if int(x.get("r")) > r), len(data))
                    data.insert(idx, rn)
                cn = next((x for x in rn.findall(tag("c")) if address(x.get("r")) == (r, c)), None)
                if cn is None:
                    n, letters = c, ""
                    while n:
                        n, rem = divmod(n-1, 26)
                        letters = chr(65+rem) + letters
                    cn = ET.Element(tag("c"), {"r": letters + str(r)})
                    idx = next((i for i,x in enumerate(rn) if address(x.get("r"))[1] > c), len(rn))
                    rn.insert(idx, cn)
                require(cn.find(tag("f")) is None)
                require(all(x.tag in (tag("v"), tag("is")) for x in cn))
                for x in list(cn):
                    cn.remove(x)
                cn.attrib.pop("t", None)
                if type(v) is str:
                    cn.set("t", "inlineStr")
                    tn = ET.SubElement(ET.SubElement(cn, tag("is")), tag("t"))
                    tn.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
                    tn.text = v
                elif v is not None:
                    cn.set("t", "n")
                    ET.SubElement(cn, tag("v")).text = str(v)
            modified[part] = ET.tostring(root, encoding="utf-8", xml_declaration=True)
        fd, temp = tempfile.mkstemp(prefix=".school-meals-", suffix=".xlsx", dir=os.path.dirname(path))
        os.close(fd)
        try:
            with zipfile.ZipFile(temp, "w") as zout:
                for info in zin.infolist():
                    zout.writestr(info, modified.get(info.filename, zin.read(info.filename)))
            encode_snapshot(read_book(temp))
            with open(temp, "r+b") as f:
                f.flush()
                os.fsync(f.fileno())
            # Retain exact pre-write bytes in a private, uniquely named recovery
            # artifact. Never overwrite another backup or remove a completed
            # backup after an ambiguous provider outcome.
            require(hashlib.sha256(read_blob(path)).hexdigest() == snapshot["version"])
            backup_fd, backup_path = tempfile.mkstemp(prefix=".school-meals-recovery-", suffix=".bak", dir=os.path.dirname(path))
            try:
                with os.fdopen(backup_fd, "wb") as backup:
                    backup.write(blob)
                    backup.flush()
                    os.fsync(backup.fileno())
            except Exception:
                os.unlink(backup_path)
                raise
            if os.name != "nt":
                dir_fd = os.open(os.path.dirname(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            # Last possible check. This is not a filesystem CAS against
            # uncooperative external editors; the copy must be host-exclusive.
            require(hashlib.sha256(read_blob(path)).hexdigest() == snapshot["version"])
            os.replace(temp, path)
            if os.name != "nt":
                dir_fd = os.open(os.path.dirname(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)

if __name__ == "__main__":
    try:
        if len(sys.argv) == 3 and sys.argv[1] == "digest":
            print(hashlib.sha256(read_blob(sys.argv[2])).hexdigest())
        elif len(sys.argv) == 3 and sys.argv[1] == "write-copy":
            raw = sys.stdin.buffer.read(MAX_FILE + 1)
            require(len(raw) <= MAX_FILE)
            write_copy(sys.argv[2], json.loads(raw.decode("utf-8")))
            print("{}")
        else:
            require(len(sys.argv) == 2)
            print(encode_snapshot(read_book(sys.argv[1])))
    except Exception:
        print("XLSX_READ_FAILED", file=sys.stderr)
        sys.exit(1)
