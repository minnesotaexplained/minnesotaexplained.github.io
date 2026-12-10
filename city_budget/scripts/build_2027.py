"""Build the 2027-28 Mayor's Recommended Budget dataset from the ClearGov book.

Inputs : <work>/cleargov.json (extract_cleargov.py), data/budget_2026_adopted.json (for the levy comparison)
Outputs: data/budget_2027_recommended.json, data/csv_2027/*.csv, data/VALIDATION_2027.md,
         data/property_tax_2026_2027.json and data/PROPERTY_TAX.md (property tax allocation analysis)

Same schema as the 2026 dataset: every row has doc, year, basis; dimensions are shared, with the extra departments
and aliases the 2027 book needs. Years in this book: 2024-2025 actual, 2026 adopted (as restated in this book),
2027 recommended, 2028 plan (2027-2032 for the levy).
"""
import json
import os
import re
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(__file__))
import build_dataset as B  # noqa: E402  shared dimensions and writers

DOC = "2027_recommended"
DOC26 = "2026_adopted"

# Departments the 2027 book adds, and 2027 spellings of existing ones.
EXTRA_DEPARTMENTS = [
    ("capital_improvements", "Capital Improvements", B.G_CAP, None, [],
     "2027 book reports capital as one line; the 2026 book split it by owner (capital.*)."),
    ("hud_projects", "HUD Projects - Non-Departmental", B.G_NON, None, [], None),
    ("interfund_transfers", "Interfund transfers", B.G_NON, None, ["Transfers"],
     "Schedule 3 in the 2027 book shows transfers to other funds as their own line."),
    ("communications_ncr", "Communications and Neighborhood & Community Relations", B.G_OPS, None, [],
     "Proposed merger of Communications and NCR. Department pages only; the schedules keep the two departments."),
]
EXTRA_ALIASES = {
    "non_departmental_debt_service": ["Debt Service"],
    "medical_dental": ["Self-Insurance"],
    "general_liability": ["General Liability Self-Insurance"],
    "workers_compensation": ["Workers' Compensation Self-Insurance", "Workers Compensation Self-Insurance"],
    "convention_center_downtown_assets": ["Convention Center/Downtown Assets", "Convention Center & Downtown Assets"],
}
DEPARTMENTS = [(d[0], d[1], d[2], d[3], d[4] + EXTRA_ALIASES.get(d[0], [])) for d in B.DEPARTMENTS] + \
              [e[:5] for e in EXTRA_DEPARTMENTS]
DEPT_NOTES = {e[0]: e[5] for e in EXTRA_DEPARTMENTS if e[5]}
dept_id = B.Lookup(DEPARTMENTS)
FUND_LABELS = {  # fund names on department revenue tables -> fund type
    "General Fund": "general", "Grants - Federal": "special_revenue", "Grants - Other": "special_revenue",
    "Grants - State": "special_revenue", "Nrp": "special_revenue", "Nrp Non Ti": "special_revenue",
    "Ncr Special Revenue": "special_revenue",
}


CORRECTIONS = [
    {"where": "budget_changes: Regulatory Services, Overtime and On-call, FY28 amount (p. 306)",
     "printed": "$278,00", "used": 278000,
     "evidence": "Malformed number; the item is 'Ongoing' and its FY27 amount is $278,000."},
]


def fund_of(label):
    return FUND_LABELS.get(label) or B.fund_id(label)


# --------------------------------------------------------------------------- property tax levy (images in both books)
LEVY_COMPONENTS = [
    ("general_fund", "General Fund", "city"),
    ("park_board", "Park Board (MPRB)", "independent_board"),
    ("bond_redemption", "Bond Redemption (debt service)", "city"),
    ("permanent_improvement", "Permanent Improvement (capital)", "city"),
    ("pensions", "Pensions (closed funds: MPRA, MFRA, MERF)", "city"),
    ("tra", "Teachers Retirement Association", "city"),
    ("mbc", "Municipal Building Commission", "independent_board"),
    ("bet", "Board of Estimate and Taxation", "independent_board"),
    ("mpha", "Minneapolis Public Housing Authority", "independent_board"),
]
# 2027 book p.90, image "City of Minneapolis levy projections, 2027-2032"; 2026 = adopted, 2027 = recommended, later = plan
LEVY_2027_BOOK = {
    "general_fund": [361100552, 413016683, 443163457, 459919304, 480267545, 494403778, 521447696],
    "park_board": [94956722, 97330640, 100737212, 104263015, 107912220, 111689148, 115598268],
    "bond_redemption": [59240000, 63088000, 66065000, 69170055, 72421048, 80387363, 85210605],
    "permanent_improvement": [5571000, 11850000, 10800000, 10537633, 10643009, 10749439, 10856934],
    "pensions": [11942323, 9942000, 11942323, 11942323, 11942323, 11942323, 11942323],
    "tra": [1632323] * 7,
    "mbc": [5000000, 3875000, 5151125, 5228392, 5306818, 5386420, 5467216],
    "bet": [102136, 102136, 185888, 234218, 243976, 243976, 243976],
    "mpha": [5000000] * 7,
}
LEVY_2027_TOTALS = [544545056.00, 605836781.66, 644677328.57, 667927262.63, 695369262.86, 721434769.95, 757399341.33]
LEVY_2027_YEARS = list(range(2026, 2033))
# 2026 book p.75, image "City of Minneapolis levy projections, 2026-2031"; 2025 = adopted, 2026 = adopted, later = plan.
# None = cell blacked out in the PDF; derived below from the printed total.
LEVY_2026_BOOK = {
    "general_fund": [332397585, 361100552, 378309258, 398449728, 409039735, 426957333, 437393666],
    "park_board": [None, None, 97181645, 100583002, 104103407, 107747027, 111518173],
    "bond_redemption": [57536000, 59240000, 63088000, 66065000, 69170055, 72421048, 75824840],
    "permanent_improvement": [1339125, 5571000, None, 10433300, 10537633, 10643009, 10749439],
    "pensions": [11942323] * 7,
    "tra": [1632323] * 7,
    "mbc": [4575000, None, 5075000, 5151125, 5228392, 5306818, 5386420],
    "bet": [100000, 102136, 102136, 102136, 102136, 102136, 102136],
    "mpha": [5000000] * 7,
}
LEVY_2026_TOTALS = [504010788, 544545056, 574180685, 599358938, 616756005, 641752017, 659549320]
LEVY_2026_YEARS = list(range(2025, 2032))


def levy_basis(doc, year):
    if doc == DOC:
        return "adopted" if year <= 2026 else "recommended" if year == 2027 else "plan"
    return "adopted" if year <= 2026 else "plan"


class Builder27:
    def __init__(self, cg, ds26):
        self.tables = cg["tables"]
        self.sections = cg["sections"]
        self.ds26 = ds26
        self.out = {}
        self.checks = []
        self.unmapped = defaultdict(set)
        self.published = []
        self.programs_dim = {}

    # helpers ---------------------------------------------------------------
    def check(self, name, expected, actual, tol=5, detail=None):
        ok = expected is not None and actual is not None and abs(expected - actual) <= tol
        self.checks.append({"check": name, "expected": expected, "actual": actual,
                            "diff": None if expected is None or actual is None else round(actual - expected, 2),
                            "ok": ok, "detail": detail})
        return ok

    def flag(self, kind, fn, name):
        v = fn(name)
        if v is None:
            self.unmapped[kind].add(name)
        return v

    def table(self, title, section_no=None):
        hits = [t for t in self.tables if t["title"] == title and (section_no is None or t["section_no"] == section_no)]
        assert len(hits) == 1, (title, section_no, len(hits))
        return hits[0]

    def long(self, t, kinds=("row",)):
        for r in t["rows"]:
            if r["kind"] not in kinds:
                continue
            for c, v in zip(t["columns"], r["values"]):
                if v is None:
                    continue
                yield r, c["year"], c["basis"], v

    def total(self, t):
        tots = [r for r in t["rows"] if r["kind"] == "total"]
        return tots[-1] if tots else None

    def section_dept(self, s):
        name = s["section"]
        return {"Communications and Neighborhood & Community Relations": "communications_ncr"}.get(name) \
            or self.flag("department", dept_id, name)

    # schedule 2 ------------------------------------------------------------
    def revenue_by_fund_type(self):
        rows = []
        per_fund = [t for t in self.tables if t["section_no"].startswith("7.2.")]
        for t in per_fund:
            f = self.flag("fund_type", B.fund_id, t["title"].replace(" revenues by type", ""))
            for r, y, b, v in self.long(t):
                rows.append({"doc": DOC, "fund_type": f, "revenue_type": self.flag("revenue_type", B.rev_id, r["label"]),
                             "year": y, "basis": b, "amount": v, "page": r["page"]})
            tot = self.total(t)
            for c, v in zip(t["columns"], tot["values"]):
                got = sum(x["amount"] for x in rows if x["fund_type"] == f and x["year"] == c["year"])
                self.check(f"Schedule 2 {f}: rows add up to total {c['year']}", v, got)
        allf = self.table("Revenues by type, all funds")
        for r in allf["rows"]:
            if r["kind"] != "row":
                continue
            rt = B.rev_id(r["label"])
            for c, v in zip(allf["columns"], r["values"]):
                got = sum(x["amount"] for x in rows if x["year"] == c["year"] and x["revenue_type"] == rt)
                if abs(v - got) > 5:
                    rows.append({"doc": DOC, "fund_type": "unallocated", "revenue_type": rt, "year": c["year"],
                                 "basis": c["basis"], "amount": v - got, "page": r["page"], "derived": True,
                                 "derivation": "all-funds table minus the fund-type tables (Schedule 2)"})
        for c, v in zip(allf["columns"], self.total(allf)["values"]):
            self.check(f"Schedule 2: fund tables + residual = all-funds total {c['year']}", v,
                       sum(x["amount"] for x in rows if x["year"] == c["year"]))
            self.published.append({"what": "revenues, all funds incl. transfers (Schedule 2)", "year": c["year"],
                                   "basis": c["basis"], "amount": v, "page": allf["page_start"]})
        self.out["revenue_by_fund_type"] = {"grain": ["fund_type", "revenue_type", "year"],
                                            "source": "Schedule 2: Revenues by fund and type (pp. 668-675)", "rows": rows}

    # schedule 3 ------------------------------------------------------------
    def expense_by_fund_dept(self):
        rows = []
        for t in [t for t in self.tables if t["section_no"].startswith("7.3.")]:
            f = self.flag("fund_type", B.fund_id, t["title"].replace(" expenditures by department", ""))
            for r, y, b, v in self.long(t):
                rows.append({"doc": DOC, "fund_type": f, "department": self.flag("department", dept_id, r["label"]),
                             "year": y, "basis": b, "amount": v, "page": r["page"]})
            for c, v in zip(t["columns"], self.total(t)["values"]):
                got = sum(x["amount"] for x in rows if x["fund_type"] == f and x["year"] == c["year"])
                self.check(f"Schedule 3 {f}: rows add up to total {c['year']}", v, got)
                self.published.append({"what": f"expenditures, {f} funds (Schedule 3)", "year": c["year"],
                                       "basis": c["basis"], "amount": v, "page": t["page_start"]})
        allf = self.table("Expenditures by department, all funds")
        for r in allf["rows"]:
            if r["kind"] != "row":
                continue
            d = self.flag("department", dept_id, r["label"])
            for c, v in zip(allf["columns"], r["values"]):
                got = sum(x["amount"] for x in rows if x["year"] == c["year"] and x["department"] == d)
                if abs(v - got) > 5:
                    rows.append({"doc": DOC, "fund_type": "unallocated", "department": d, "year": c["year"],
                                 "basis": c["basis"], "amount": v - got, "page": r["page"], "derived": True,
                                 "derivation": "all-funds table minus the fund-type tables (Schedule 3)"})
                self.check(f"Schedule 3: fund tables = all-funds '{r['label']}' {c['year']}", v,
                           sum(x["amount"] for x in rows if x["year"] == c["year"] and x["department"] == d))
        for c, v in zip(allf["columns"], self.total(allf)["values"]):
            self.check(f"Schedule 3: all rows = all-funds total {c['year']}", v,
                       sum(x["amount"] for x in rows if x["year"] == c["year"]))
            self.published.append({"what": "expenditures, all funds incl. transfers (Schedule 3)", "year": c["year"],
                                   "basis": c["basis"], "amount": v, "page": allf["page_start"]})
        self.out["expense_by_fund_dept"] = {
            "grain": ["fund_type", "department", "year"],
            "source": "Schedule 3: Expenditures by fund and department (pp. 676-684)",
            "note": "Per the book, this schedule does NOT reflect the proposed organizational changes (e.g. the "
                    "Communications + NCR merger, REIB into HR, PMI into OPS Admin). Its 2026 column is the 2026 "
                    "Adopted Budget as restated in this book, which differs in places from the 2026 book's Schedule 3.",
            "rows": rows}

    # department pages ------------------------------------------------------
    def dept_pages(self):
        exp, rev, fte = [], [], []
        for t in self.tables:
            if not t["section_no"].startswith("3."):
                continue
            s = next(s for s in self.sections if s["section_no"] == t["section_no"])
            d = self.section_dept(s)
            if t["title"] in ("Expenditures by fund", "Revenues by fund"):
                target = exp if t["title"].startswith("Exp") else rev
                for r, y, b, v in self.long(t):
                    target.append({"doc": DOC, "department": d,
                                   "fund_type": self.flag("fund_type", fund_of, r["label"]),
                                   "fund_label": r["label"], "year": y, "basis": b, "amount": v, "page": r["page"]})
                tot = self.total(t)
                flow = "expenditures" if target is exp else "revenues"
                for c, v in zip(t["columns"], tot["values"]):
                    got = sum(x["amount"] for x in target if x["department"] == d and x["year"] == c["year"])
                    self.check(f"Dept page {s['section']} {flow} by fund = total {c['year']}", v, got)
                    self.published.append({"what": f"department page total {flow}: {d}", "year": c["year"],
                                           "basis": c["basis"], "amount": v, "page": tot["page"]})
            elif t["title"] == "Position summary":
                unit, unit_rows = None, 0
                for r in t["rows"]:
                    if r["kind"] == "group_total" or (r["kind"] == "row" and fund_of(r["label"]) is None
                                                       and dept_id(r["label"])):
                        unit, unit_rows = r["label"], 0  # (a unit row split from its funds by a page break)
                        continue
                    if r["kind"] == "subtotal" and unit and unit_rows == 0 and r["label"].startswith("Total "):
                        r = {**r, "label": r["label"][6:]}  # unit lists only "Total <fund>" rows
                    elif r["kind"] != "row":
                        continue
                    unit_rows += 1
                    for c, v in zip(t["columns"], r["values"]):
                        fte.append({"doc": DOC, "department": d,
                                    "unit": unit if unit and B.norm(unit) != B.norm(s["section"]) else None,
                                    "unit_department": dept_id(unit) if unit else d,
                                    "fund_type": self.flag("fund_type", fund_of, r["label"]),
                                    "year": c["year"], "basis": c["basis"], "fte": v, "page": r["page"]})
                tot = self.total(t)
                for c, v in zip(t["columns"], tot["values"]):
                    got = sum(x["fte"] for x in fte if x["department"] == d and x["year"] == c["year"])
                    self.check(f"Dept page {s['section']} FTE by fund = total {c['year']}", v, got, tol=0.15,
                               detail="FTEs are printed to one decimal")
        self.out["dept_expense_by_fund"] = {
            "grain": ["department", "fund_type", "year"], "source": "Department pages: 'Expenditures by fund'",
            "note": "Department-page view; follows the proposed organization (e.g. communications_ncr).", "rows": exp}
        self.out["dept_revenue_by_fund"] = {
            "grain": ["department", "fund_label", "year"], "source": "Department pages: 'Revenues by fund'",
            "note": "Some departments list fund names (Grants - Federal, NRP) instead of fund types; fund_label keeps "
                    "the printed name and fund_type maps it.", "rows": rev}
        self.out["fte_by_dept_fund"] = {
            "grain": ["department", "unit", "fund_type", "year"], "source": "Department pages: 'Position summary'",
            "note": "unit is set where a department page lists sub-units (e.g. Communications and NCR).", "rows": fte}

    def lists(self):
        """FY27/FY28 side-by-side breakdowns on department pages: by category, by division, revenues by fund."""
        by_type, by_prog = [], []
        for s in self.sections:
            d = self.section_dept(s)
            for L in s["lists"]:
                kind = L["title"]
                vals = [(2027, "recommended", it["label"], it["amount"]) for it in L["fy27"]] + \
                       [(2028, "plan", it["label"], it["amount"]) for it in L["fy28"]]
                if True:
                    for y, b, label, v in vals:
                        base = {"doc": DOC, "department": d, "year": y, "basis": b, "amount": v, "page": L["page"]}
                        if kind == "Expenditures by category":
                            by_type.append({**base, "expense_type": self.flag("expense_type", self.exp_type, label)})
                        elif kind == "Expenditures by division":
                            pid = f"{d}.{re.sub(r'[^a-z0-9]+', '_', label.lower()).strip('_')}"
                            self.programs_dim.setdefault(pid, {"id": pid, "department": d, "name": label})
                            by_prog.append({**base, "program": pid, "program_name": label})
        for name, rows, col in (("dept_expense_by_type", by_type, "expense_type"), ("expense_by_program", by_prog, "program")):
            self.out[name] = {
                "grain": ["department", col, "year"],
                "source": "Department pages: FY27/FY28 'Expenditures by " + ("category" if col == "expense_type" else
                                                                             "division") + "' charts",
                "note": "2027 and 2028 only (the book prints these breakdowns for the recommended years).", "rows": rows}
        # cross-check: each breakdown sums to the department-page expenditure total
        tot = defaultdict(float)
        for r in self.out["dept_expense_by_fund"]["rows"]:
            tot[(r["department"], r["year"])] += r["amount"]
        for name in ("dept_expense_by_type", "expense_by_program"):
            sums = defaultdict(float)
            for r in self.out[name]["rows"]:
                sums[(r["department"], r["year"])] += r["amount"]
            for k, v in sorted(sums.items()):
                self.check(f"{name}: {k[0]} {k[1]} = department-page total", tot.get(k), v, tol=5)

    @staticmethod
    def exp_type(label):
        return B.exp_id(label) or {"Internal Service Charges": "internal_service_charges"}.get(label)

    # schedule 5, 6, overview tables -----------------------------------------
    def fte(self):
        t = self.table("Budgeted FTE count by department")
        rows = [{"doc": DOC, "department": self.flag("department", dept_id, r["label"]), "year": y, "basis": b,
                 "fte": v, "page": r["page"]} for r, y, b, v in self.long(t)]
        for c, v in zip(t["columns"], self.total(t)["values"]):
            self.check(f"Schedule 5: departments add up to total FTE {c['year']}", v,
                       sum(x["fte"] for x in rows if x["year"] == c["year"]), tol=0.05)
        self.out["fte_by_department"] = {"grain": ["department", "year"], "source": "Schedule 5 (p. 687)",
                                         "note": "Budgeted FTEs; 2025-2026 adopted, 2027 recommended, 2028 plan.",
                                         "rows": rows}
        t = self.table("Budgeted FTE count by fund")
        rows = [{"doc": DOC, "fund_type": self.flag("fund_type", B.fund_id, r["label"]), "year": y, "basis": b,
                 "fte": v, "page": r["page"]} for r, y, b, v in self.long(t)]
        self.out["fte_by_fund"] = {"grain": ["fund_type", "year"], "source": "Schedule 5 (p. 688)", "rows": rows}

    def expense_by_type(self):
        rows = []
        for title, scope in (("Expenditures by expense category", "all_funds"),
                             ("General Fund expenditures by expense category", "general")):
            t = self.table(title)
            for r, y, b, v in self.long(t):
                rows.append({"doc": DOC, "fund_scope": scope, "expense_type": self.flag("expense_type", self.exp_type, r["label"]),
                             "year": y, "basis": b, "amount": v, "page": r["page"]})
            for c, v in zip(t["columns"], self.total(t)["values"]):
                self.check(f"{title} adds up {c['year']}", v,
                           sum(x["amount"] for x in rows if x["fund_scope"] == scope and x["year"] == c["year"]))
        self.out["expense_by_type"] = {
            "grain": ["fund_scope", "expense_type", "year"],
            "source": "City spending (p. 93) and General Fund spending (p. 95)",
            "note": "all_funds excludes independent boards and transfers (the $2.15B headline). general excludes "
                    "General Fund transfers out, so it is lower than the Schedule 3 General Fund total.",
            "rows": rows}

    def transfers(self):
        t = self.table("All interfund transfer expenses by fund")
        self.out["transfers_out_by_fund"] = {
            "grain": ["fund_type", "year"], "source": "Schedule 6 (p. 689)",
            "rows": [{"doc": DOC, "fund_type": self.flag("fund_type", B.fund_id, r["label"]), "year": y, "basis": b,
                      "amount": v, "page": r["page"]} for r, y, b, v in self.long(t)]}

    def tax_detail(self):
        rows = []
        for title, src in (("Revenues by Local Option Sales Tax type", "local_option_sales_tax"),):
            t = self.table(title)
            rows += [{"doc": DOC, "source": src, "item": r["label"], "year": y, "basis": b, "amount": v,
                      "page": r["page"]} for r, y, b, v in self.long(t)]
        t = self.table("Revenues by fund", "2.7.2")
        rows += [{"doc": DOC, "source": "local_government_aid", "item": r["label"], "year": y, "basis": b, "amount": v,
                  "page": r["page"]} for r, y, b, v in self.long(t)]
        self.out["tax_and_aid_detail"] = {"grain": ["source", "item", "year"],
                                          "source": "Local Option Sales Tax (p. 102), Local Government Aid (p. 103)",
                                          "rows": rows}

    # budget changes ---------------------------------------------------------
    def budget_changes(self):
        rows = []
        for s in self.sections:
            d = self.section_dept(s)
            for n, c in enumerate(s["changes"], 1):
                head = c["heading"] or ""
                fund = ("general" if head.startswith("General Fund") else "special_revenue" if head.startswith("Special")
                        else "internal_service" if head.startswith("Internal") else None)
                typ = c["type"].lower().replace(" ", "")
                row = {"doc": DOC, "id": f"{DOC}.{d}.{n:02d}", "department": d, "category": head, "title": c["title"],
                       "fund_type": fund, "fte": c["fte"], "amount_2027": c["fy27"], "amount_2028": c["fy28"],
                       "duration": "ongoing" if typ == "ongoing" else "one-time" if typ == "one-time" else typ,
                       "description": c["description"], "page": c["page"]}
                if d == "regulatory_services" and c["title"] == "Overtime and On-call" and c["fy28"] == 27800:
                    row["amount_2028"] = 278000
                    row["note"] = "FY28 printed as '$278,00'; see corrections"
                if c.get("transfer_from"):
                    row["transfer_from"] = self.flag("department", self.short_dept, c["transfer_from"])
                    row["transfer_to"] = self.flag("department", self.short_dept, c["transfer_to"])
                rows.append(row)
        self.out["budget_changes"] = {
            "grain": ["id"], "source": "Department pages: '2027-28 budget changes' tables",
            "note": "Itemized changes from the 2026 Adopted Budget; inflationary growth to keep the current service "
                    "level is not itemized, so they do not add up to the year-over-year change. Transfers rows "
                    "move budget between departments (transfer_from -> transfer_to).", "rows": rows}
        self.change_summaries = [{"department": self.section_dept(s), "heading": h["heading"], "summary": h["summary"],
                                  "page": h["page"]} for s in self.sections for h in s["change_headings"]]

    @staticmethod
    def short_dept(name):
        return {"REIB": "reib", "PMI": "pmi", "OPS Admin": "ops_admin"}.get(name) or dept_id(name)

    # property tax levy ------------------------------------------------------
    def levy(self):
        rows = []
        for doc, data, totals, years, page in ((DOC, LEVY_2027_BOOK, LEVY_2027_TOTALS, LEVY_2027_YEARS, 90),
                                               (DOC26, LEVY_2026_BOOK, LEVY_2026_TOTALS, LEVY_2026_YEARS, 75)):
            for k, y in enumerate(years):
                fill = {}
                missing = [c for c, v in data.items() if v[k] is None]
                if len(missing) > 1 and doc == DOC26 and y == 2026 and "mbc" in missing:
                    # two blacked-out cells in one column: take MBC from the 2027 book (matches the printed +9.3%)
                    fill["mbc"] = LEVY_2027_BOOK["mbc"][0]
                    missing.remove("mbc")
                known = sum(v[k] for v in data.values() if v[k] is not None) + sum(fill.values())
                for cid, _, _ in LEVY_COMPONENTS:
                    v = data[cid][k]
                    row = {"doc": doc, "component": cid, "year": y, "basis": levy_basis(doc, y), "amount": v,
                           "page": page, "source": "image table, transcribed"}
                    if cid in fill:
                        row.update(amount=fill[cid], derived=True,
                                   derivation="cell blacked out in the PDF; value from the 2027 book's 2026 column "
                                              "(consistent with the printed +9.3%)")
                    elif v is None:
                        assert len(missing) == 1, (doc, y, missing)
                        row["amount"] = round(totals[k] - known)
                        row["derived"] = True
                        row["derivation"] = "cell blacked out in the PDF; printed total minus the other components"
                    rows.append(row)
                self.check(f"Levy {doc} {y}: components add up to printed total", totals[k],
                           sum(r["amount"] for r in rows if r["doc"] == doc and r["year"] == y), tol=1)
        # derived 2026-book cells must agree with the 2027 book where both exist
        for cid in ("park_board",):
            a = next(r["amount"] for r in rows if r["doc"] == DOC26 and r["component"] == cid and r["year"] == 2026)
            b = next(r["amount"] for r in rows if r["doc"] == DOC and r["component"] == cid and r["year"] == 2026)
            self.check(f"Levy 2026 {cid}: derived (2026 book) = printed (2027 book)", b, a, tol=1)
        self.out["property_tax_levy"] = {
            "grain": ["doc", "component", "year"],
            "source": "'City of Minneapolis levy projections' tables: 2027 book p.90 (2026-2032), 2026 book p.75 "
                      "(2025-2031). Both are images; values transcribed and checked against the printed totals.",
            "note": "Gross certified levy. Budgeted property-tax revenue is lower (the plan assumes ~96% collection). "
                    "Park Board, MBC, BET and MPHA levies are set for independent boards and are not City "
                    "department spending.",
            "rows": rows}

    # cross checks -----------------------------------------------------------
    def cross_checks(self):
        sched = defaultdict(float)
        for r in self.out["expense_by_fund_dept"]["rows"]:
            sched[(r["department"], r["year"])] += r["amount"]
        page = defaultdict(float)
        for r in self.out["dept_expense_by_fund"]["rows"]:
            page[(r["department"], r["year"])] += r["amount"]
        for (d, y), v in sorted(page.items()):
            self.check(f"Department pages vs Schedule 3: {d} {y}", sched.get((d, y)), v,
                       detail="informational: department pages follow the proposed organization")
        e = sum(r["amount"] for r in self.out["expense_by_fund_dept"]["rows"] if r["year"] == 2027)
        tr = sum(r["amount"] for r in self.out["expense_by_fund_dept"]["rows"]
                 if r["year"] == 2027 and r["department"] == "interfund_transfers")
        self.check("Headline 2027 spending ($2.153B excl. boards and transfers, p.79/93) = Schedule 3 - Transfers line",
                   2153208435, e - tr)
        rv = sum(r["amount"] for r in self.out["revenue_by_fund_type"]["rows"] if r["year"] == 2027)
        rt = sum(r["amount"] for r in self.out["revenue_by_fund_type"]["rows"]
                 if r["year"] == 2027 and r["revenue_type"] == "transfers")
        self.check("Headline 2027 revenue ($2.16B, p.96) = Schedule 2 - transfers", 2160068445, rv - rt)
        gf = sum(r["amount"] for r in self.out["expense_by_fund_dept"]["rows"]
                 if r["year"] == 2027 and r["fund_type"] == "general")
        self.check("General Fund 2027 = $753,093,703 (p.90)", 753093703, gf)
        self.published += [
            {"what": "headline spending excluding independent boards and transfers", "year": 2027,
             "basis": "recommended", "amount": 2153208435, "page": 93},
            {"what": "headline revenue excluding independent boards and transfers", "year": 2027,
             "basis": "recommended", "amount": 2160068445, "page": 96},
            {"what": "General Fund tax levy", "year": 2027, "basis": "recommended", "amount": 413016683, "page": 90},
            {"what": "total property tax levy", "year": 2027, "basis": "recommended", "amount": 605836782, "page": 90,
             "note": "'$606M / 11.3%' in the text"},
            {"what": "median single-family homeowner tax increase", "year": 2027, "basis": "recommended",
             "amount": 409, "page": 97, "note": "about $34/month; $131 of it would occur at a 0% levy increase"},
        ]

    def build(self):
        self.revenue_by_fund_type()
        self.expense_by_fund_dept()
        self.dept_pages()
        self.lists()
        self.fte()
        self.expense_by_type()
        self.transfers()
        self.tax_detail()
        self.budget_changes()
        self.levy()
        self.cross_checks()
        exp_types = [{"id": e[0], "name": e[1], "category": e[2]} for e in B.EXPENSE_TYPES] + \
                    [{"id": "internal_service_charges", "name": "Internal Service Charges", "category": "non_personnel"}]
        failed = [c for c in self.checks if not c["ok"] and not (c["detail"] or "").startswith("informational")]
        return {
            "meta": {
                "title": "City of Minneapolis 2027-28 Mayor's Recommended Budget",
                "documents": [{"id": DOC, "title": "2027-28 Mayor's Recommended Budget", "stage": "recommended",
                               "date": "2026-08-12", "file": "2027 mayors budget proposal.pdf", "pages": 719,
                               "format": "ClearGov web book"},
                              {"id": DOC26, "title": "2026 Adopted Budget", "stage": "adopted", "date": "2025-12-09",
                               "file": "2026 Adopted Budget.pdf", "note": "used only for the property_tax_levy table"}],
                "units": "USD (whole dollars); FTE for staffing tables",
                "basis_values": ["actual", "adopted", "recommended", "plan"],
                "notes": [
                    "Years: 2024-2025 actual, 2026 adopted (as restated in this book), 2027 recommended, 2028 plan.",
                    "For 2026 vs 2027 comparisons use this book's own 2026 column: it is restated on the same basis. "
                    "It differs from the 2026 book in places (e.g. IT, Arts, capital, self-insurance).",
                    "Schedules keep the current department structure; department pages follow the proposed one.",
                    "Headline $2.153B spending excludes the Schedule 3 'Transfers' line; Schedule 2/3 totals include it.",
                ],
                "department_notes": DEPT_NOTES,
                "corrections": CORRECTIONS,
                "unmapped_names": {k: sorted(v) for k, v in self.unmapped.items()},
                "validation": {"checks_run": len(self.checks), "failed": len(failed)},
            },
            "dimensions": {
                "fund_types": [{"id": f[0], "name": f[1], "class": f[2]} for f in B.FUND_TYPES],
                "revenue_types": [{"id": r[0], "name": r[1], "category": r[2]} for r in B.REVENUE_TYPES],
                "expense_types": exp_types,
                "departments": [{"id": d[0], "name": d[1], "group": d[2], "parent": d[3], "aliases": d[4]}
                                for d in DEPARTMENTS],
                "programs": sorted(self.programs_dim.values(), key=lambda p: p["id"]),
                "levy_components": [{"id": c[0], "name": c[1], "kind": c[2]} for c in LEVY_COMPONENTS],
            },
            "tables": self.out,
            "budget_change_summaries": self.change_summaries,
            "published_totals": self.published,
            "checks": self.checks,
        }


# --------------------------------------------------------------------------- property tax analysis

def property_tax_analysis(ds):
    T = ds["tables"]
    names = {d["id"]: d["name"] for d in ds["dimensions"]["departments"]}
    comp_names = {c["id"]: c["name"] for c in ds["dimensions"]["levy_components"]}
    lev = {(r["doc"], r["component"], r["year"]): r["amount"] for r in T["property_tax_levy"]["rows"]}

    def levy(doc, y):
        return {c: lev[(doc, c, y)] for c, _, _ in LEVY_COMPONENTS}

    l26, l27 = levy(DOC, 2026), levy(DOC, 2027)
    plan27 = levy(DOC26, 2027)
    t26, t27, tp = sum(l26.values()), sum(l27.values()), sum(plan27.values())
    components = [{"component": c, "name": comp_names[c], "levy_2026": l26[c], "levy_2027": l27[c],
                   "change": l27[c] - l26[c], "pct_change": (l27[c] - l26[c]) / l26[c] if l26[c] else None,
                   "share_of_increase": (l27[c] - l26[c]) / (t27 - t26), "share_of_2027_levy": l27[c] / t27,
                   "plan_2027_in_2026_book": plan27[c], "vs_plan": l27[c] - plan27[c]} for c, _, _ in LEVY_COMPONENTS]

    # General Fund: spending and department-generated revenue by department
    gf = defaultdict(float)
    for r in T["expense_by_fund_dept"]["rows"]:
        if r["fund_type"] == "general" and r["year"] in (2026, 2027):
            gf[(r["department"], r["year"])] += r["amount"]
    gf_rev = defaultdict(float)
    # Department-page revenue uses the proposed organization; fold it back to schedule departments
    page_to_sched = {"communications_ncr": None}
    for r in T["dept_revenue_by_fund"]["rows"]:
        if r["fund_type"] == "general" and r["year"] in (2026, 2027):
            d = page_to_sched.get(r["department"], r["department"])
            if d:
                gf_rev[(d, r["year"])] += r["amount"]
    ncr_rev = {y: sum(r["amount"] for r in T["dept_revenue_by_fund"]["rows"] if r["department"] == "communications_ncr"
                      and r["fund_type"] == "general" and r["year"] == y) for y in (2026, 2027)}
    gf_rev[("ncr", 2026)] += ncr_rev[2026]
    gf_rev[("ncr", 2027)] += ncr_rev[2027]

    gf_total = {y: sum(v for (d, yy), v in gf.items() if yy == y) for y in (2026, 2027)}
    gf_rev_total = {y: sum(r["amount"] for r in T["revenue_by_fund_type"]["rows"]
                           if r["fund_type"] == "general" and r["year"] == y) for y in (2026, 2027)}
    dept_rev_total = {y: sum(v for (d, yy), v in gf_rev.items() if yy == y) for y in (2026, 2027)}
    gf_levy = {2026: l26["general_fund"], 2027: l27["general_fund"]}
    # share of each department's net General Fund cost that the levy pays (same for every department)
    ratio = {y: gf_levy[y] / (gf_total[y] - dept_rev_total[y]) for y in (2026, 2027)}

    depts = sorted({d for (d, y) in gf})
    alloc = []
    for d in depts:
        row = {"department": d, "name": names.get(d, d)}
        for y in (2026, 2027):
            net = gf.get((d, y), 0) - gf_rev.get((d, y), 0)
            row[f"gf_spending_{y}"] = gf.get((d, y), 0)
            row[f"dept_gf_revenue_{y}"] = gf_rev.get((d, y), 0)
            row[f"net_gf_cost_{y}"] = net
            row[f"levy_share_{y}"] = round(net * ratio[y])
        row["levy_change"] = row["levy_share_2027"] - row["levy_share_2026"]
        row["gf_spending_change"] = row["gf_spending_2027"] - row["gf_spending_2026"]
        alloc.append(row)
    alloc.sort(key=lambda r: -r["levy_share_2027"])

    # General Fund revenue mix: how much of the GF increase the levy carries
    rev_mix = defaultdict(dict)
    for r in T["revenue_by_fund_type"]["rows"]:
        if r["fund_type"] == "general" and r["year"] in (2026, 2027):
            rev_mix[r["revenue_type"]][r["year"]] = rev_mix[r["revenue_type"]].get(r["year"], 0) + r["amount"]
    gf_types = defaultdict(dict)
    for r in T["expense_by_type"]["rows"]:
        if r["fund_scope"] == "general" and r["year"] in (2026, 2027):
            gf_types[r["expense_type"]][r["year"]] = r["amount"]

    changes = [r for r in T["budget_changes"]["rows"] if r["fund_type"] == "general" and r["amount_2027"]]
    return {
        "meta": {
            "title": "Minneapolis property tax levy: 2026 adopted vs 2027 recommended",
            "sources": ["2027 book p.90 levy table (image)", "2026 book p.75 levy table (image)",
                        "2027 book Schedules 2-3 and department pages"],
            "method": {
                "components": "Exact: the levy tables list each component.",
                "department_allocation": (
                    "Estimate. Money is fungible inside the General Fund, so no department is 'paid for' by a "
                    "specific revenue. This allocates the General Fund levy in proportion to each department's net "
                    "General Fund cost (General Fund spending in Schedule 3 minus the General Fund revenue the "
                    "department's own page reports: fees, permits, charges). The rest of each department's net cost "
                    "is covered by general non-levy revenue (Local Government Aid, sales taxes, franchise fees, "
                    "interest, transfers in)."),
                "levy_share_of_net_cost": ratio,
            },
        },
        "totals": {"levy_2026": t26, "levy_2027": t27, "change": t27 - t26, "pct_change": (t27 - t26) / t26,
                   "plan_2027_in_2026_book": tp, "above_plan": t27 - tp,
                   "gf_spending": gf_total, "gf_revenue": gf_rev_total, "gf_dept_revenue": dept_rev_total,
                   "gf_levy": gf_levy},
        "components": components,
        "gf_revenue_mix": {k: v for k, v in rev_mix.items()},
        "gf_spending_by_type": {k: v for k, v in gf_types.items()},
        "department_allocation": alloc,
        "gf_budget_changes": sorted(changes, key=lambda r: -abs(r["amount_2027"])),
    }


def money(v, signed=False):
    s = f"{abs(v) / 1e6:,.1f}M"
    if signed:
        return ("+$" if v >= 0 else "−$") + s
    return ("−$" if v < 0 else "$") + s


def write_property_tax_md(pt, path):
    t = pt["totals"]
    L = ["# Property tax levy: 2026 adopted vs 2027 Mayor's recommended", "",
         f"Total levy: **{money(t['levy_2026'])} → {money(t['levy_2027'])}** "
         f"({money(t['change'], True)}, {t['pct_change']:+.1%}). The 2026 book's plan for 2027 was "
         f"{money(t['plan_2027_in_2026_book'])}; the recommendation is {money(t['above_plan'], True)} above that plan.", "",
         "Sources: levy tables on p.90 (2027 book) and p.75 (2026 book), both images, transcribed and checked "
         "against their printed totals. Four cells blacked out in the 2026 image were derived from printed totals (one from the 2027 book) and "
         "match the 2027 book.", "",
         "## 1. Where the levy goes (components)", "",
         "| component | 2026 adopted | 2027 recommended | change | % | share of increase | 2027 plan (2026 book) | vs plan |",
         "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for c in sorted(pt["components"], key=lambda c: -c["levy_2027"]):
        L.append(f"| {c['name']} | {money(c['levy_2026'])} | {money(c['levy_2027'])} | {money(c['change'], True)} | "
                 f"{(c['pct_change'] or 0):+.1%} | {c['share_of_increase']:.0%} | {money(c['plan_2027_in_2026_book'])} | "
                 f"{money(c['vs_plan'], True)} |")
    L.append(f"| **Total** | **{money(t['levy_2026'])}** | **{money(t['levy_2027'])}** | **{money(t['change'], True)}** | "
             f"**{t['pct_change']:+.1%}** | 100% | {money(t['plan_2027_in_2026_book'])} | {money(t['above_plan'], True)} |")
    g = t
    L += ["", "## 2. Why the General Fund levy rises", "",
          f"General Fund spending: {money(g['gf_spending']['2026'] if '2026' in g['gf_spending'] else g['gf_spending'][2026])} → "
          f"{money(g['gf_spending'][2027])} ({money(g['gf_spending'][2027] - g['gf_spending'][2026], True)}). "
          f"General Fund levy: {money(g['gf_levy'][2026])} → {money(g['gf_levy'][2027])} "
          f"({money(g['gf_levy'][2027] - g['gf_levy'][2026], True)}). The levy rises by more than spending because "
          "some non-levy General Fund revenue falls.", "",
          "General Fund revenue by type (Schedule 2):", "", "| revenue type | 2026 | 2027 | change |", "|---|---:|---:|---:|"]
    for k, v in sorted(pt["gf_revenue_mix"].items(), key=lambda kv: -kv[1].get(2027, 0)):
        L.append(f"| {k} | {money(v.get(2026, 0))} | {money(v.get(2027, 0))} | {money(v.get(2027, 0) - v.get(2026, 0), True)} |")
    L += ["", "Note: General Fund 'taxes' is mostly the General Fund levy, budgeted at an assumed ~96% collection rate, "
          "plus other taxes the book does not itemize. It rises $50.2M, close to the levy's +$51.9M. (The book's "
          "General Fund overview on p.89 says 'spending is increasing by 14.4%'; 14.4% is the General Fund levy "
          "increase. Spending rises 6.4%.)", "",
          "General Fund spending by type (p.95, excludes transfers out):", "",
          "| type | 2026 | 2027 | change |", "|---|---:|---:|---:|"]
    for k, v in sorted(pt["gf_spending_by_type"].items(), key=lambda kv: -(kv[1].get(2027, 0) - kv[1].get(2026, 0))):
        L.append(f"| {k} | {money(v.get(2026, 0))} | {money(v.get(2027, 0))} | {money(v.get(2027, 0) - v.get(2026, 0), True)} |")
    r = pt["meta"]["method"]["levy_share_of_net_cost"]
    L += ["", "## 3. General Fund levy by department (estimate)", "",
          pt["meta"]["method"]["department_allocation"],
          f"The levy covers {r[2026]:.1%} of net General Fund cost in 2026 and {r[2027]:.1%} in 2027.", "",
          "| department | GF spending 2027 | dept revenue 2027 | levy share 2026 | levy share 2027 | levy change | GF spending change |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for a in pt["department_allocation"]:
        if max(abs(a["levy_share_2027"]), abs(a["levy_share_2026"])) < 1:
            continue
        L.append(f"| {a['name']} | {money(a['gf_spending_2027'])} | {money(a['dept_gf_revenue_2027'])} | "
                 f"{money(a['levy_share_2026'])} | {money(a['levy_share_2027'])} | {money(a['levy_change'], True)} | "
                 f"{money(a['gf_spending_change'], True)} |")
    L += ["", "## 4. Itemized General Fund changes in the recommendation (largest first)", "",
          "| department | item | FTE | 2027 | 2028 | type |", "|---|---|---:|---:|---:|---|"]
    for c in pt["gf_budget_changes"][:30]:
        L.append(f"| {c['department']} | {c['title']} | {c['fte'] if c['fte'] is not None else ''} | "
                 f"{money(c['amount_2027'], True)} | {money(c['amount_2028'], True) if c['amount_2028'] is not None else ''} | {c['duration']} |")
    L += ["", "Itemized changes exclude inflationary growth (wages, health insurance, internal service charges), "
          "which is most of the increase."]
    open(path, "w").write("\n".join(L) + "\n")


def write_validation(ds, path):
    hard = [c for c in ds["checks"] if not (c["detail"] or "").startswith("informational")]
    info = [c for c in ds["checks"] if (c["detail"] or "").startswith("informational") and not c["ok"]]
    L = ["# Validation report: 2027-28 Mayor's Recommended Budget dataset", "",
         f"{len(hard)} consistency checks, {sum(not c['ok'] for c in hard)} failed.", ""]
    fails = [c for c in hard if not c["ok"]]
    if fails:
        L += ["## Failed checks", "", "| check | expected | actual | diff |", "|---|---:|---:|---:|"]
        L += [f"| {c['check']} | {c['expected']} | {c['actual']} | {c['diff']} |" for c in fails]
        L.append("")
    L += ["## Department pages vs Schedule 3 (informational)", "",
          "Department pages follow the proposed organization; Schedule 3 does not. Differences:", "",
          "| department-year | Schedule 3 | department page | difference |", "|---|---:|---:|---:|"]
    L += [f"| {c['check'].split(': ', 1)[1]} | {c['expected'] if c['expected'] is None else format(c['expected'], ',.0f')} | "
          f"{c['actual']:,.0f} | {'' if c['diff'] is None else format(c['diff'], ',.0f')} |" for c in info]
    um = ds["meta"]["unmapped_names"]
    L += ["", "## Names not mapped to a dimension", "", "None." if not um else json.dumps(um, indent=1)]
    open(path, "w").write("\n".join(L) + "\n")


def main(cg_path, out_dir):
    cg = json.load(open(cg_path))
    ds26 = json.load(open(os.path.join(out_dir, "budget_2026_adopted.json")))
    ds = Builder27(cg, ds26).build()
    with open(os.path.join(out_dir, "budget_2027_recommended.json"), "w") as f:
        json.dump(ds, f, indent=1)
    B.write_csvs(ds, os.path.join(out_dir, "csv_2027"))
    write_validation(ds, os.path.join(out_dir, "VALIDATION_2027.md"))
    pt = property_tax_analysis(ds)
    with open(os.path.join(out_dir, "property_tax_2026_2027.json"), "w") as f:
        json.dump(pt, f, indent=1)
    write_property_tax_md(pt, os.path.join(out_dir, "PROPERTY_TAX.md"))
    v = ds["meta"]["validation"]
    print(f"checks: {v['checks_run']}, failed: {v['failed']}; unmapped: {ds['meta']['unmapped_names']}", file=sys.stderr)
    for name, t in ds["tables"].items():
        print(f"  {name}: {len(t['rows'])} rows", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
