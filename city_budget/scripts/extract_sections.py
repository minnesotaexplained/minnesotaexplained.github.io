"""Step 3: department sections -- program totals and itemized budget changes.

Department sections run from page 102 to 399; each starts with a 22.8pt title.
Inside a section:
  * program charts: a bold 7pt title above a bold 12.3pt "$x" figure captioned
    "Expenses in 2026" (two programs can share a page, one per column);
  * the "2026 budget changes" narrative: 14.6pt category headings, 11.4pt item
    titles, 9.8pt body text with amounts in parentheses.
"""
import json
import re
import sys

FIRST_DEPT_PAGE, LAST_DEPT_PAGE = 102, 399
NOISE = {"Return to Table of Contents"}
MONEY = re.compile(r"^\$[\d,]+(\.\d+)?$")


def clean(lines):
    return [l for l in lines if l["text"] not in NOISE and not (l["font"] == "Helvetica" and l["size"] == 8.0)]


def sections(pages):
    out = []
    for pg in pages:
        n = pg["page"]
        if not FIRST_DEPT_PAGE <= n <= LAST_DEPT_PAGE:
            continue
        titles = [l for l in pg["lines"] if l["size"] >= 21 and l["top"] < 120]
        if titles:
            out.append({"title": " ".join(l["text"] for l in titles), "pages": []})
        out[-1]["pages"].append(pg)
    return out


def num(s):
    v = float(s.replace("$", "").replace(",", ""))
    return v


def column_words(line, col):
    """Words of a line in one half of the page; col=None means the whole line."""
    if col is None:
        return line["words"]
    return [w for w in line["words"] if (w["x0"] < 306) == (col == 0)]


def programs(section):
    found = []
    unit = None
    for pg in section["pages"]:
        lines = clean(pg["lines"])
        for i, l in enumerate(lines):
            if "Bold" in l["font"] and abs(l["size"] - 7.0) < 0.4:
                m = re.match(r"(.+?) expenses by fun", l["text"])
                if m:
                    unit = m.group(1)
            if not ("Bold" in l["font"] and abs(l["size"] - 12.3) < 0.4):
                continue
            caption = next((c for c in lines[i + 1:i + 3] if "in 2026" in c["text"]), None)
            if not caption:
                continue
            amounts = [w for w in l["words"] if MONEY.match(w["text"])]
            for w in amounts:
                # one chart per page: title and figure need not share a column
                col = None if len(amounts) == 1 else (0 if w["x0"] < 306 else 1)
                cap_words = column_words(caption, col if col is not None else (0 if w["x0"] < 306 else 1))
                cap = " ".join(x["text"] for x in cap_words)
                kind = "expenses" if cap.startswith("Expenses") else "revenues" if cap.startswith("Revenues") else cap
                # title: bold 7pt lines above, same column, contiguous
                title_parts, last_top = [], l["top"]
                for t in reversed(lines[:i]):
                    if not ("Bold" in t["font"] and abs(t["size"] - 7.0) < 0.4):
                        continue
                    ws = column_words(t, col)
                    if not ws:
                        continue
                    if title_parts and last_top - t["top"] > 12:
                        break
                    title_parts.insert(0, " ".join(x["text"] for x in ws))
                    last_top = t["top"]
                title = re.sub(r"\s+", " ", " ".join(title_parts)).strip()
                is_dept_level = bool(re.search(r"(expenses|revenues)( by|$)", title)) or "by type" in title
                found.append({
                    "section": section["title"], "unit": unit, "title": title, "kind": kind,
                    "amount": num(w["text"]), "dept_level": is_dept_level,
                    "page": pg["page"],
                })
    return found


ITEM_NUM = re.compile(r"^(\d+)\.\s*(.*)$")
AMT = re.compile(r"([+-]?)\s?(?:\$|(?<=[+-]))([\d,]+(?:\.\d+)?)(?:\s*million)?\s*(ongoing|one[- ]\s?time)?\s*((?:General|Special Revenue|Enterprise|Internal Service|Capital)(?: Fund)?)?", re.I)


def parse_amounts(desc):
    """Return (raw parenthetical, [components]) from the last '(... $x ...)' in a description."""
    parens = re.findall(r"\(([^()]*\$[\d,][^()]*)\)", desc)
    if not parens:
        return None, []
    raw = parens[-1]
    comps = []
    head = raw.split(" including ")[0]  # "-$x ongoing including ..." -> keep the headline amount
    for m in AMT.finditer(head):
        sign, amt, dur, fund = m.groups()
        v = num(amt)
        if v.is_integer():
            v = int(v)
        if sign == "-":
            v = -v
        dur = None if not dur else ("ongoing" if dur.lower().startswith("ongoing") else "one-time")
        comps.append({"amount": v, "duration": dur, "fund": fund})
    # carry a fund named once onto earlier components ("-$x ongoing and +$y one-time General Fund")
    funds = [c["fund"] for c in comps if c["fund"]]
    if len(set(funds)) == 1:
        for c in comps:
            c["fund"] = c["fund"] or funds[0]
    return raw, comps


DUR = re.compile(r"\s*(ongoing|one[- ]\s?time)", re.I)
FUND = re.compile(r"(General Fund|Special Revenue Fund|Internal Service Fund|Enterprise Fund)")


def first_amount(text):
    m = re.search(r"\$([\d,]+(?:\.\d+)?)", text)
    if not m:
        return None, []
    tail = text[m.end():m.end() + 40]
    d = DUR.match(tail)
    f = FUND.search(tail)
    v = num(m.group(1))
    v = int(v) if v.is_integer() else v
    dur = None if not d else ("ongoing" if d.group(1).lower().startswith("ongoing") else "one-time")
    return text[m.start():m.end() + 40].strip(), [{"amount": v, "duration": dur, "fund": f.group(1) if f else None}]


def transfer_fields(it, desc, section_name):
    """'transferred to the X Department ... from Y' = money in; 'transferred from the X ... to Y' = money out."""
    raw, comps = first_amount(desc)
    m_out = re.search(r"transferred from the (.+?) (?:Department )?in the 2026", desc)
    if m_out:
        direction = "out"
        other = re.search(r"\bto (?:the )?([A-Z][^.]+?)(?: Department)?\.?$", desc)
    else:
        direction = "in"
        other = re.search(r"\bfrom (?:the )?([A-Z][^.]+?)(?: Department)?\.?$", desc)
    purpose = re.search(r"(?:ongoing|one-time)(?: funding)? for (?:the )?(.+?)(?:,? transferred| from| to|\.|$)", desc)
    for c in comps:
        c["amount"] = -abs(c["amount"]) if direction == "out" else abs(c["amount"])
    it["title"] = ("Transfer out: " if direction == "out" else "Transfer in: ") + (purpose.group(1).strip() if purpose else "")
    it["transfer_direction"] = direction
    it["transfer_counterparty"] = other.group(1).strip() if other else None
    it["amount_source"] = "text"
    it["_raw"], it["_comps"] = raw, comps


def budget_changes(section):
    items, summary, cat = [], [], None
    inside, in_summary = False, False
    cur = None
    for pg in section["pages"]:
        for l in clean(pg["lines"]):
            t = l["text"]
            if t == "2026 budget changes":
                inside = True
                continue
            if not inside:
                continue
            if t == "Staffing information" or l["size"] >= 19:
                inside = False
                break
            if abs(l["size"] - 14.6) < 0.3:
                in_summary = t == "Summary"
                cat = None if in_summary else t.strip()
                cur = None
                continue
            if in_summary:
                summary.append(t)
                continue
            if abs(l["size"] - 11.4) < 0.3:
                m = ITEM_NUM.match(t)
                if cur and not m and cur["_title_open"]:
                    cur["title"] += " " + t
                    continue
                cur = {"category": cat, "number": int(m.group(1)) if m else None,
                       "title": (m.group(2) if m else t).strip(), "body": [], "page": pg["page"],
                       "_title_open": True}
                items.append(cur)
                continue
            if cat == "Transfers" and t.startswith("The following amount"):
                cur = {"category": cat, "number": None, "title": None, "body": [], "page": pg["page"],
                       "_title_open": False}
                items.append(cur)
            if cur is not None:
                cur["_title_open"] = False
                cur["body"].append(t)
    section_name = section["title"]
    out = []
    for it in items:
        body = " ".join(it.pop("body"))
        it.pop("_title_open")
        parts = re.split(r"(Equity and service impact:|Equity impact:|Service impact:|Performance impact:)", body)
        desc, fields = parts[0].strip(), {}
        for k in range(1, len(parts), 2):
            key = "performance_impact" if parts[k].startswith("Performance") else "equity_service_impact"
            fields[key] = (fields.get(key, "") + " " + parts[k + 1].strip()).strip()
        raw, comps = parse_amounts(desc)
        it["amount_source"] = "parenthetical" if comps else None
        it["needs_review"] = []
        if it["category"] == "Transfers":
            transfer_fields(it, desc, section_name)
            raw, comps = it.pop("_raw"), it.pop("_comps")
        elif not comps:
            raw, comps = first_amount(desc)
            if comps:
                it["amount_source"] = "text"
                it["needs_review"].append("amount taken from running text, not a parenthetical")
        if raw and re.search(r"\$\d{1,3}(,\d{3})*,\d{1,2}(?!\d)", raw):
            it["needs_review"].append("malformed amount in source: " + raw)
        if not comps:
            it["needs_review"].append("no amount found")
        it.update({"description": desc, "amount_text": raw, "components": comps, **fields})
        out.append(it)
    return " ".join(summary).strip(), out


def main(lines_path, out_path):
    pages = json.load(open(lines_path))
    result = []
    for s in sections(pages):
        summary, changes = budget_changes(s)
        result.append({
            "section": s["title"],
            "page_start": s["pages"][0]["page"],
            "page_end": s["pages"][-1]["page"],
            "programs": programs(s),
            "changes_summary": summary,
            "changes": changes,
        })
    json.dump(result, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
