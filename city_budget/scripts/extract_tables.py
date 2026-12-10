"""Step 2: find every year-columned table in the positioned lines.

A table is anchored on a header line such as
    "2023 Actual  2024 Actual  2025 Adopted Budget  2026 Adopted Budget"
Rows are the lines below it, in the same font size, whose numeric tokens sit
under the header's column right edges.  Labels that wrap onto a second line are
re-attached to the nearest numeric row; label-only lines further away become
group headings ("Governmental", "Revenues" ...).  A table continues onto the
next page when the next page opens with the same header.

Output: list of {id, page_start, page_end, title, columns, rows}
  row: {label, group, values: [..], kind: row|subtotal|total, page, top}
"""
import json
import re
import sys

YEAR = re.compile(r"^(FY)?(19|20)\d\d$")
MONEY = re.compile(r"^-?\$-?[\d,]+(\.\d+)?$|^\$\([\d,]+(\.\d+)?\)$|^-?[\d,]*\d(\.\d+)?$")
NOISE = {"Return to Table of Contents"}


def parse_num(tok):
    t = tok.replace("$", "").replace(",", "")
    neg = t.startswith("-") or t.startswith("(")
    t = t.strip("-()")
    if not t:
        return None
    v = float(t)
    v = -v if neg else v
    return int(v) if v.is_integer() else v


def header_columns(line):
    """Return [(label, right_edge)] if this line is a year header, else None."""
    words = line["words"]
    starts = [i for i, w in enumerate(words) if YEAR.match(w["text"])]
    if len(starts) < 2 or starts[0] > 4:
        return None
    # every word from the first year on must be a year or a basis word
    basis = {"Actual", "Adopted", "Budget", "Plan", "Recommended", "Actual*", "Target", "Projected", "Revised"}
    if not all(YEAR.match(w["text"]) or w["text"] in basis for w in words[starts[0]:]):
        return None
    if not any(w["text"] in basis or w["text"].startswith("FY") for w in words[starts[0]:]):
        return None
    cols = []
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(words)
        cols.append((" ".join(w["text"] for w in words[s:e]), words[e - 1]["x1"], words[s]["x0"]))
    return cols


def split_row(line, cols):
    """Split a line into (label, {col_index: value}) using column right edges."""
    vals, label_words = {}, []
    left_bound = cols[0][2] - 45  # values never start far left of the first column
    for w in line["words"]:
        if MONEY.match(w["text"]) and w["x1"] > left_bound:
            j = min(range(len(cols)), key=lambda c: abs(cols[c][1] - w["x1"]))
            if abs(cols[j][1] - w["x1"]) <= 8:
                vals[j] = parse_num(w["text"])
                continue
        label_words.append(w["text"])
    return " ".join(label_words), vals


def is_bold(line):
    return "Bold" in line["font"]


def find_title(lines, idx, header):
    """Bold 7pt lines just above the header (same column) form the title."""
    out = []
    top = header["top"]
    for l in reversed(lines[:idx]):
        gap = top - l["top"]
        if gap > 100:
            break
        if ("Lato" in l["font"] and 14 <= l["size"] <= 20) or (gap <= 45 and is_bold(l) and abs(l["size"] - 7.0) < 0.4):
            out.insert(0, l["text"])
            top = l["top"]
        elif l["size"] < 6.5:
            continue  # chart axis text
        else:
            break
    return " ".join(out)


def extract(pages):
    tables = []
    open_table = None  # table that may continue on the next page
    for pg in pages:
        lines = [l for l in pg["lines"] if l["text"] not in NOISE and not (l["font"] == "Helvetica" and l["size"] == 8.0)]
        i = 0
        while i < len(lines):
            cols = header_columns(lines[i])
            if not cols:
                i += 1
                continue
            header = lines[i]
            title = find_title(lines, i, header)
            continuing = (open_table is not None and not title and header["top"] < 60
                          and [c[0] for c in cols] == open_table["columns"])
            if continuing:
                t = open_table
                t["page_end"] = pg["page"]
            else:
                t = {"page_start": pg["page"], "page_end": pg["page"], "title": title,
                     "columns": [c[0] for c in cols], "rows": [], "_group": None}
                tables.append(t)
            # collect candidate body lines
            body, last_top = [], header["top"]
            j = i + 1
            while j < len(lines):
                l = lines[j]
                if header_columns(l):
                    break
                if abs(l["size"] - header["size"]) > 0.4 or l["top"] - last_top > 26:
                    break
                body.append(l)
                last_top = l["top"]
                j += 1
            # numeric rows, then attach label-only lines
            parsed = []
            for l in body:
                label, vals = split_row(l, cols)
                parsed.append({"line": l, "label": label, "vals": vals})
            numeric = [p for p in parsed if p["vals"]]
            for p in parsed:
                if p["vals"]:
                    p["parts"] = [(p["line"]["top"], p["label"])] if p["label"] else []
            for p in parsed:
                if p["vals"] or not p["label"]:
                    continue
                near = min(numeric, key=lambda n: abs(n["line"]["top"] - p["line"]["top"]), default=None)
                if near and abs(near["line"]["top"] - p["line"]["top"]) <= 9:
                    near["parts"].append((p["line"]["top"], p["label"]))
                    p["attached"] = True
            for p in parsed:
                if p.get("attached"):
                    continue
                if not p["vals"]:
                    if p["label"]:
                        t["_group"] = p["label"]
                    continue
                label = " ".join(s for _, s in sorted(p["parts"])).strip()
                up = label.upper()
                kind = "total" if up == "TOTAL" else "subtotal" if up.endswith(" TOTAL") else "row"
                values = [p["vals"].get(k) for k in range(len(cols))]
                t["rows"].append({"label": label, "group": t["_group"], "values": values, "kind": kind,
                                  "page": pg["page"], "top": round(p["line"]["top"])})
                if kind == "subtotal":
                    t["_group"] = None  # a subtotal closes its group
            last_kind = t["rows"][-1]["kind"] if t["rows"] else None
            open_table = None if last_kind == "total" else t
            i = j
        # a table only continues if the very next page starts with its header
        if open_table and open_table["page_end"] != pg["page"]:
            open_table = None
    for n, t in enumerate(tables, 1):
        t.pop("_group", None)
        t["id"] = f"t{n:03d}"
    return tables


if __name__ == "__main__":
    pages = json.load(open(sys.argv[1]))
    tables = extract(pages)
    json.dump(tables, open(sys.argv[2], "w"), indent=1)
    print(f"{len(tables)} tables", file=sys.stderr)
