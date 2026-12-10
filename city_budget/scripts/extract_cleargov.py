"""Extract tables and department sections from a ClearGov-format budget book
(e.g. the 2027-28 Mayor's Recommended Budget), using lines.json from extract_lines.py.

ClearGov pages differ from the 2026 book:
  * every page has a running header "3.27 Police" (section number + name) at the top left;
  * table headers span several lines ("FY 2027 / Recommended / Budget");
  * zero is printed as "-"; wrapped row labels straddle the line holding the values;
  * budget changes are tables: "FY27-28 adjustments | FTE | FY27 amount | FY28 amount | Type";
  * FY27/FY28 breakdowns (by category, division, fund) are two side-by-side lists.

Output JSON: {"tables": [...], "sections": [...]}
"""
import json
import re
import sys

YEAR = re.compile(r"^(19|20)\d\d$")
VALUE = re.compile(r"^-?\$[\d,]+(\.\d+)?$|^-$|^-?[\d,]*\d(\.\d+)?$")
BASIS_WORDS = {"FY", "Actual", "Adopted", "Budget", "Recommended", "Planned", "Budgeted", "Category"}
TYPE_WORDS = {"Ongoing", "One-time", "One-Time", "One", "Onetime"}


def num(tok):
    if tok == "-":
        return 0
    t = tok.replace("$", "").replace(",", "")
    v = float(t)
    return int(v) if v.is_integer() else v


def running_header(lines):
    for l in lines:
        if l["top"] < 20 and l["x0"] < 60 and abs(l["size"] - 9.0) < 0.3:
            m = re.match(r"^([\d.]+)\s+(.*)$", l["text"])
            if m:
                return m.group(1), m.group(2).strip()
    return None, None


def body(lines):
    """Drop the running header and footer."""
    return [l for l in lines if not (l["top"] < 20 and abs(l["size"] - 9.0) < 0.3) and not l["text"].startswith(
        "2027-28 Mayor's Recommended Budget | Minneapolis")]


def is_header_line(l):
    ws = [w["text"] for w in l["words"]]
    return ws and all(w in BASIS_WORDS or YEAR.match(w) for w in ws) and any(w in ("FY", "Budget", "Recommended", "Planned", "Category") for w in ws)


def data_rights(lines, j, size, n):
    """Right edges of the n value columns, measured from the rows under a header (values are right-aligned)."""
    xs, prev = [], lines[j - 1]["top"]
    while j < len(lines) and abs(lines[j]["size"] - size) < 0.4 and lines[j]["top"] - prev <= 30 \
            and not is_header_line(lines[j]):
        xs += [w["x1"] for w in lines[j]["words"] if VALUE.match(w["text"]) and w["x0"] > 150]
        prev = lines[j]["top"]
        j += 1
    clusters = []
    for x in sorted(xs):
        if clusters and x - clusters[-1][-1] <= 3:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    clusters = sorted(sorted(clusters, key=len, reverse=True)[:n], key=lambda c: c[0])
    if len(clusters) == n:
        return [max(c) for c in clusters]
    return None


def header_block(lines, i):
    """If lines[i] starts a header block containing 'Category' and FY years, return (columns, last_index)."""
    if not is_header_line(lines[i]):
        return None
    size = lines[i]["size"]
    block, j = [], i
    while j < len(lines) and is_header_line(lines[j]) and abs(lines[j]["size"] - size) < 0.4 \
            and (not block or lines[j]["top"] - block[-1]["top"] <= 12):
        block.append(lines[j])
        j += 1
    words = [w for l in block for w in l["words"]]
    if not any(w["text"] == "Category" for w in words):
        return None
    years = sorted([w for w in words if YEAR.match(w["text"])], key=lambda w: w["x0"])
    if len(years) < 2:
        return None
    # header cells are right-aligned with their column: split each line into cells at gaps > 6pt
    cells = []
    for l in block:
        cur = []
        for w in sorted(l["words"], key=lambda w: w["x0"]):
            if cur and w["x0"] - cur[-1]["x1"] > 6:
                cells.append(cur)
                cur = []
            cur.append(w)
        if cur:
            cells.append(cur)
    cols = [{"year": int(y["text"]), "right": y["x1"], "words": []} for y in years]
    rights = data_rights(lines, j, size, len(cols))
    if rights:
        for c, r in zip(cols, rights):
            c["right"] = r
    for cell in cells:
        if any(w["text"] == "Category" for w in cell):
            continue
        r = max(w["x1"] for w in cell)
        k = min(range(len(cols)), key=lambda c: abs(cols[c]["right"] - r))
        cols[k]["words"] += [w["text"] for w in cell]
    for c in cols:
        txt = " ".join(c.pop("words"))
        c["label"] = txt.replace("FY ", "")
        c["basis"] = ("actual" if "Actual" in txt else "plan" if "Planned" in txt else "recommended" if "Recommended" in txt
                      else "adopted" if "Adopted" in txt else "budgeted")
    for c in cols:  # "FY 2027 Budgeted" in staffing tables
        if c["basis"] == "budgeted":
            c["basis"] = "adopted" if c["year"] <= 2026 else "recommended" if c["year"] == 2027 else "plan"
    return cols, j - 1


def split(line, cols):
    vals, label = {}, []
    first_left = cols[0]["right"] - 75
    for w in line["words"]:
        if VALUE.match(w["text"]) and w["x1"] > first_left:
            k = min(range(len(cols)), key=lambda c: abs(cols[c]["right"] - w["x1"]))
            if abs(cols[k]["right"] - w["x1"]) <= 6:
                vals[k] = num(w["text"])
                continue
        label.append(w["text"])
    return " ".join(label), vals


def find_title(lines, i):
    out = []
    for l in reversed(lines[:i]):
        if lines[i]["top"] - l["top"] > 45:
            break
        if 9.5 <= l["size"] <= 12.5:
            out.insert(0, l["text"])
            break
    return " ".join(out)


def extract_tables(pages):
    tables, open_t = [], None
    for pg in pages:
        lines = body(pg["lines"])
        sec_no, sec = running_header(pg["lines"])
        i = 0
        while i < len(lines):
            hb = header_block(lines, i)
            if not hb:
                i += 1
                continue
            cols, last = hb
            title = find_title(lines, i)
            cont = open_t is not None and not title and lines[i]["top"] < 80 and \
                [(c["year"], c["basis"]) for c in cols] == [(c["year"], c["basis"]) for c in open_t["columns"]]
            if cont:
                t = open_t
                t["page_end"] = pg["page"]
            else:
                t = {"page_start": pg["page"], "page_end": pg["page"], "section_no": sec_no, "section": sec,
                     "title": title, "columns": [{k: c[k] for k in ("year", "basis", "label")} for c in cols],
                     "rows": [], "_group": None}
                tables.append(t)
            size = lines[i]["size"]
            j, rows, prev_top = last + 1, [], lines[last]["top"]
            while j < len(lines):
                l = lines[j]
                if abs(l["size"] - size) > 0.4 or l["top"] - prev_top > 30 or is_header_line(l):
                    break
                rows.append(l)
                prev_top = l["top"]
                j += 1
            parsed = [dict(line=l, **dict(zip(("label", "vals"), split(l, cols)))) for l in rows]
            numeric = [p for p in parsed if p["vals"]]
            for p in numeric:
                p["parts"] = [(p["line"]["top"], p["label"])] if p["label"] else []
                p["lx"] = p["line"]["x0"] if p["label"] else None
            for p in parsed:
                if p["vals"] or not p["label"]:
                    continue
                near = min(numeric, key=lambda n: abs(n["line"]["top"] - p["line"]["top"]), default=None)
                if near and abs(near["line"]["top"] - p["line"]["top"]) <= 9 and abs(near["line"]["x0"] - p["line"]["x0"]) < 3 \
                        or near and abs(near["line"]["top"] - p["line"]["top"]) <= 9 and not near["label"]:
                    near["parts"].append((p["line"]["top"], p["label"]))
                    near["lx"] = p["line"]["x0"] if near["lx"] is None else min(near["lx"], p["line"]["x0"])
                    p["used"] = True
            ended = False
            live = [p for p in parsed if not p.get("used") and p["vals"]]
            for a, b in zip(live, live[1:]):
                if a["lx"] is not None and b["lx"] is not None and b["lx"] - a["lx"] > 5:
                    a["is_group"] = True
            for p in parsed:
                if p.get("used"):
                    continue
                if not p["vals"]:
                    t["_group"] = p["label"] or t["_group"]
                    continue
                label = " ".join(s for _, s in sorted(p["parts"])).strip()
                low = label.lower()
                kind = "row"
                if low.startswith("total") or low.endswith(" total"):
                    kind = "total" if re.match(r"total (expenditures|revenues|authorized)", low) else "subtotal"
                elif p.get("is_group"):
                    kind = "group_total"
                    t["_group"] = label
                t["rows"].append({"label": label, "group": t["_group"], "kind": kind,
                                  "values": [p["vals"].get(k) for k in range(len(cols))],
                                  "page": pg["page"], "top": round(p["line"]["top"])})
                if kind == "subtotal":
                    t["_group"] = None
                if kind == "total":
                    ended = True
            open_t = None if ended else t
            i = j
        if open_t and open_t["page_end"] != pg["page"]:
            open_t = None
    for n, t in enumerate(tables, 1):
        t.pop("_group", None)
        t["id"] = f"t{n:03d}"
    return tables


# --------------------------------------------------------------------------- department sections

def money_words(line):
    return [w for w in line["words"] if re.match(r"^-?\$[\d,]+$", w["text"])]


def extract_sections(pages, first=110, last=307):
    sections = {}
    order = []
    for pg in pages:
        if not first <= pg["page"] <= last:
            continue
        sec_no, sec = running_header(pg["lines"])
        if not sec:
            continue
        s = sections.get(sec_no)
        if not s:
            s = sections[sec_no] = {"section_no": sec_no, "section": sec, "page_start": pg["page"], "pages": [],
                                    "lists": [], "changes": [], "change_headings": [],
                                    "_title": None, "_heading": None, "_cur": None, "_in_changes": False}
            order.append(sec_no)
        s["pages"].append(pg["page"])
        lines = body(pg["lines"])
        k = 0
        while k < len(lines):
            l = lines[k]
            t = l["text"]
            if abs(l["size"] - 10.6) < 0.3:
                s["_title"] = t
            if abs(l["size"] - 16.2) < 0.4 or abs(l["size"] - 14.1) < 0.4 or abs(l["size"] - 14.0) < 0.4:
                if re.search(r"budget changes", t, re.I):
                    s["_in_changes"] = True
                elif s["_in_changes"] and abs(l["size"] - 14.1) < 0.4:
                    s["_heading"] = t
                    s["change_headings"].append({"heading": t, "summary": "", "page": pg["page"]})
                elif abs(l["size"] - 16.2) < 0.4 and not re.search(r"budget changes", t, re.I):
                    if s["_in_changes"] and t.startswith("Budgeted positions"):
                        s["_in_changes"] = False
            # summary sentence under a change heading
            if s["_in_changes"] and s["change_headings"] and abs(l["size"] - 8.4) < 0.3 and l["x0"] < 50 \
                    and not s["_cur"] and not t.startswith("FY27-28 adjustments"):
                s["change_headings"][-1]["summary"] = (s["change_headings"][-1]["summary"] + " " + t).strip()
            if t.startswith("Budgeted positions") or t.startswith("Position summary"):
                s["_in_changes"] = False
                s["_cur"] = None
            # FY27 / FY28 side-by-side lists
            if abs(l["size"] - 12.7) < 0.4 and t.startswith("FY27"):
                kind = s["_title"] or ""
                fy28 = [w for w in l["words"] if w["text"].startswith("FY28")]
                split_x = 310 if fy28 else 1e9  # left column ends ~295, right labels start ~334
                window, m = [], k + 1
                while m < len(lines) and lines[m]["top"] - l["top"] < 400:
                    a = lines[m]
                    if abs(a["size"] - 25.3) < 0.6 or abs(a["size"] - 12.7) < 0.4:
                        m += 1
                        continue
                    if abs(a["size"] - 7.7) < 0.3 or (abs(a["size"] - 8.4) < 0.3 and a["x0"] > 55):
                        if window and a["top"] - window[-1]["top"] > 40:
                            break
                        window.append(a)
                        m += 1
                        continue
                    break
                sides = {}
                for side, keep in (("fy27", lambda w: w["x0"] < split_x), ("fy28", lambda w: w["x0"] >= split_x)):
                    vals = [(ln["top"], w) for ln in window if abs(ln["size"] - 7.7) < 0.3
                            for w in ln["words"] if keep(w) and w["text"].startswith("$")]
                    labels = [(ln["top"], w) for ln in window if abs(ln["size"] - 8.4) < 0.3
                              for w in ln["words"] if keep(w)]
                    items = []
                    for top, w in vals:
                        items.append({"top": top, "label": [x["text"] for tt, x in labels if abs(tt - top) < 1.5],
                                      "amount": num(w["text"])})
                    for tt, x in labels:
                        if any(abs(tt - it["top"]) < 1.5 for it in items):
                            continue
                        prev = [it for it in items if 0 < tt - it["top"] < 16]
                        if prev:
                            prev[-1]["label"].append(x["text"])
                    sides[side] = [{"label": " ".join(it["label"]), "amount": it["amount"]} for it in items]
                if sides["fy27"]:
                    s["lists"].append({"title": kind, "header": t, "page": pg["page"],
                                       "fy27": sides["fy27"], "fy28": sides["fy28"]})
                k = m
                continue
            # transfer rows: description | from | to | FY27 amount | type
            if s["_in_changes"] and abs(l["size"] - 8.4) < 0.3 and l["x0"] < 60 and money_words(l) \
                    and l["words"][-1]["text"] in TYPE_WORDS and s["_heading"] == "Transfers":
                cells, cur = [], []
                for w in l["words"]:
                    if cur and w["x0"] - cur[-1]["x1"] > 8:
                        cells.append(" ".join(x["text"] for x in cur))
                        cur = []
                    cur.append(w)
                cells.append(" ".join(x["text"] for x in cur))
                if len(cells) >= 5:
                    s["changes"].append({"heading": "Transfers", "title": [cells[0]], "description": [], "page": pg["page"],
                                         "fte": None, "fy27": num(cells[-2]), "fy28": None, "type": cells[-1],
                                         "transfer_from": cells[1], "transfer_to": cells[2]})
                    s["_cur"] = None
                    k += 1
                    continue
            # budget-change rows
            if s["_in_changes"] and abs(l["size"] - 8.4) < 0.3:
                ws = l["words"]
                if t.startswith("FY27-28 adjustments"):
                    hx = {w["text"]: w["x0"] for w in ws}
                    s["_cols"] = [hx.get("FTE", 160) - 4, hx.get("FY27", 298) - 4, hx.get("FY28", 397) - 4,
                                  hx.get("Type", 496) - 4]
                    k += 1
                    continue
                c_fte, c27, c28, c_typ = s.get("_cols") or [150, 290, 390, 490]
                amt_w = [w for w in ws if c27 <= w["x0"] < c_typ and VALUE.match(w["text"])]
                typ_w = [w for w in ws if w["x0"] >= c_typ]
                is_type = typ_w and re.match(r"^(Ongoing|One|One-|One-time|One-Time|Onetime)", typ_w[0]["text"])
                prev = lines[k - 1] if k else None
                if amt_w and not typ_w and prev and l["top"] - prev["top"] < 10 and prev["x0"] >= c_typ \
                        and re.match(r"^(Ongoing|One)", prev["text"]):
                    typ_w, is_type = prev["words"], True  # type cell wraps around the value line
                    if s["_cur"] is not None and s["_cur"]["type"].endswith(prev["text"]) is False:
                        pass
                if amt_w and is_type:
                    fte_w = [w for w in ws if c_fte <= w["x0"] < c27]
                    title_w = [w for w in ws if w["x0"] < c_fte]
                    fte = fte_w[0]["text"] if fte_w else None
                    cur = {"heading": s["_heading"], "title": [" ".join(w["text"] for w in title_w)] if title_w else [],
                           "description": [], "page": pg["page"],
                           "fte": None if fte in (None, "-") else num(fte),
                           "fy27": next((num(w["text"]) for w in amt_w if w["x0"] < c28), None),
                           "fy28": next((num(w["text"]) for w in amt_w if w["x0"] >= c28), None),
                           "type": " ".join(w["text"] for w in typ_w)}
                    s["changes"].append(cur)
                    s["_cur"] = cur
                elif s["_cur"] is not None and l["x0"] >= (s.get("_cols") or [0, 0, 0, 490])[3] and re.match(r"^(time|Ongoing)", t):
                    s["_cur"]["type"] = (s["_cur"]["type"] + t).replace("--", "-")
                elif s["_cur"] is not None and l["x0"] < 50:
                    s["_cur"] = None
                elif s["_cur"] is not None and not t.startswith("FY27-28 adjustments"):
                    if l["x0"] < (s.get("_cols") or [150])[0]:
                        s["_cur"]["title"].append(t)
                    else:
                        s["_cur"]["description"].append(t)
            elif s["_cur"] is not None and abs(l["size"] - 14.1) < 0.4:
                s["_cur"] = None
            k += 1
    out = []
    for no in order:
        s = sections[no]
        for c in s["changes"]:
            c["title"] = " ".join(c["title"]).strip()
            c["description"] = " ".join(c["description"]).strip()
        out.append({k: v for k, v in s.items() if not k.startswith("_")})
    return out


if __name__ == "__main__":
    pages = json.load(open(sys.argv[1]))
    tables = extract_tables(pages)
    sections = extract_sections(pages)
    json.dump({"tables": tables, "sections": sections}, open(sys.argv[2], "w"), indent=1)
    print(f"{len(tables)} tables, {len(sections)} sections, "
          f"{sum(len(s['changes']) for s in sections)} budget changes", file=sys.stderr)
