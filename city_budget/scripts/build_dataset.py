"""Step 4: normalize extracted tables and sections into the analysis dataset.

Inputs : tables.json (extract_tables.py), sections.json (extract_sections.py), lines.json
Outputs: data/budget_2026_adopted.json   one file, every table + dimensions + checks
         data/csv/<table>.csv             one CSV per table (long format)
         data/VALIDATION.md               human-readable check results
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict

DOC = "2026_adopted"

# --------------------------------------------------------------------------- dimensions

FUND_TYPES = [
    # id, name, class, names used in the source
    ("general", "General", "governmental", ["General", "General Fund", "Primary General Fund"]),
    ("special_revenue", "Special Revenue", "governmental", ["Special Revenue", "Special Revenue Funds"]),
    ("capital_projects", "Capital Projects", "governmental", ["Capital Projects", "Capital Projects Funds"]),
    ("debt_service", "Debt Service", "governmental", ["Debt Service", "Debt Service Funds"]),
    ("component_units", "Component Units", "governmental", ["Component Units", "Component Units Funds"]),
    ("joint_venture", "Joint Venture", "governmental", ["Joint Venture"]),
    ("enterprise", "Enterprise", "proprietary", ["Enterprise", "Enterprise Funds"]),
    ("internal_service", "Internal Service", "proprietary", ["Internal Service", "Internal Service Funds"]),
    ("unallocated", "Not shown by fund", "unknown", []),
]

REVENUE_TYPES = [
    # id, source name, category: revenue | financing | interfund
    ("taxes", "Taxes", "revenue"),
    ("charges_for_services", "Charges for Services and Sales", "revenue"),
    ("intergovernmental", "Intergovernmental Revenues", "revenue"),
    ("licenses_permits", "Licenses and Permits", "revenue"),
    ("fines_forfeits", "Fines and Forfeits", "revenue"),
    ("special_assessments", "Special Assessments", "revenue"),
    ("rents", "Rents", "revenue"),
    ("miscellaneous", "Miscellaneous", "revenue"),
    ("non_operating", "Non-Operating", "revenue"),
    ("other_revenues", "Revenues", "revenue"),
    ("bond_activity", "Bond Activity", "financing"),
    ("use_of_fund_balance", "Use Of Fund Balance", "financing"),
    ("transfers", "Transfers", "interfund"),
]

EXPENSE_TYPES = [
    ("salaries_wages", "Salaries and Wages", "personnel"),
    ("fringes", "Fringes", "personnel"),
    ("contractual_services", "Contractual Services", "non_personnel"),
    ("operating_costs", "Operating Costs", "non_personnel"),
    ("capital_equipment", "Capital Equipment", "capital"),
    ("transfers", "Transfers", "interfund"),
    ("other_expenses", "Expenses", "non_personnel"),
]

G_EXEC, G_OCS, G_OPS, G_LEG = "Executive", "Office of Community Safety", "Office of Public Service", "Legislative"
G_NON, G_INS, G_CAP = "Non-departmental", "Self-insurance (internal service)", "Capital program"

# id, display name, group, parent, aliases (every spelling seen in the book)
DEPARTMENTS = [
    ("mayors_office", "Mayor's Office", G_EXEC, None, ["Mayor"]),
    ("city_attorney", "Office of City Attorney", G_EXEC, None, ["Attorney"]),
    ("mecc_911", "911", G_OCS, None, ["911: Minneapolis Emergency Communications Center (MECC)"]),
    ("emergency_management", "Emergency Management", G_OCS, None, []),
    ("fire", "Fire", G_OCS, None, []),
    ("neighborhood_safety", "Neighborhood Safety", G_OCS, None, ["Department of Neighborhood Safety"]),
    ("ocs_admin", "Office of Community Safety Administration", G_OCS, None, ["Office of Community Safety"]),
    ("police", "Police", G_OCS, None, []),
    ("service_center_311", "311 Service Center", G_OPS, None, []),
    ("arts_cultural_affairs", "Arts & Cultural Affairs", G_OPS, None, []),
    ("assessing", "Assessing", G_OPS, None, ["Assessor"]),
    ("civil_rights", "Civil Rights", G_OPS, None, []),
    ("communications", "Communications", G_OPS, None, []),
    ("cped", "Community Planning & Economic Development", G_OPS, None,
     ["CPED", "Community Planning and Economic Development"]),
    ("convention_center_downtown_assets", "Convention Center and Downtown Assets", G_OPS, None, []),
    ("convention_center", "Convention Center", G_OPS, "convention_center_downtown_assets", []),
    ("downtown_assets", "Downtown Assets", G_OPS, "convention_center_downtown_assets", []),
    ("downtown_assets.core", "Downtown Assets (excluding Peavey Plaza)", G_OPS, "downtown_assets", []),
    ("downtown_assets.peavey_plaza", "Peavey Plaza", G_OPS, "downtown_assets", []),
    ("target_center", "Target Center", G_OPS, "convention_center_downtown_assets", []),
    ("finance_property_services", "Finance & Property Services", G_OPS, None, ["Finance and Property Services"]),
    ("health", "Health", G_OPS, None, []),
    ("human_resources", "Human Resources", G_OPS, None, []),
    ("information_technology", "Information Technology", G_OPS, None, []),
    ("intergovernmental_relations", "Intergovernmental Relations", G_OPS, None, []),
    ("ncr", "Neighborhood & Community Relations", G_OPS, None, []),
    ("ops_admin", "Office of Public Service Administration", G_OPS, None, ["Office of Public Service"]),
    ("pmi", "Performance Management and Innovation", G_OPS, None, []),
    ("public_works", "Public Works", G_OPS, None, []),
    ("pw_admin", "Public Works - Admin", G_OPS, "public_works", ["Administration"]),
    ("pw_fleet", "Public Works - Fleet", G_OPS, "public_works", ["Fleet Services"]),
    ("pw_sanitary_sewer", "Public Works - Sanitary Sewer", G_OPS, "public_works", ["Sanitary Sewer"]),
    ("pw_solid_waste", "Public Works - Solid Waste & Recycling", G_OPS, "public_works", ["Solid Waste & Recycling"]),
    ("pw_stormwater", "Public Works - Stormwater Sewer", G_OPS, "public_works", ["Stormwater Sewer"]),
    ("pw_transportation_maintenance", "Public Works - Transportation Maintenance & Repair", G_OPS, "public_works",
     ["Transportation Maintenance & Repair"]),
    ("pw_transportation_operations", "Public Works - Transportation Operations & Mobility", G_OPS, "public_works",
     ["Transportation Operations & Mobility"]),
    ("pw_transportation_planning", "Public Works - Transportation Planning, Design, & Engineering", G_OPS,
     "public_works", ["Transportation Planning, Design, & Engineering"]),
    ("pw_water", "Public Works - Water", G_OPS, "public_works", ["Water"]),
    ("reib", "Racial Equity, Inclusion and Belonging", G_OPS, None, []),
    ("regulatory_services", "Regulatory Services", G_OPS, None, []),
    ("city_council", "City Council", G_LEG, None, []),
    ("city_clerk", "Office of City Clerk", G_LEG, None, ["City Clerk"]),
    ("city_auditor", "Office of City Auditor", G_LEG, None, ["City Auditor"]),
    ("general_fund_contingency", "General Fund Contingency", G_NON, None, []),
    ("general_revenues", "General Revenues", G_NON, None, []),
    ("non_departmental_debt_service", "Non-Departmental Debt Service", G_NON, None, []),
    ("other_non_departmental", "Other/Non-Departmental", G_NON, None, []),
    ("pensions", "Pensions", G_NON, None, []),
    ("other", "Other", G_NON, None, []),
    ("uncategorized", "Uncategorized", G_NON, None, []),
    ("archived", "Archived", G_NON, None, []),
    ("general_liability", "General Liability", G_INS, None, []),
    ("medical_dental", "Medical & Dental Self-Insurance", G_INS, None, []),
    ("workers_compensation", "Workers Compensation", G_INS, None, []),
    ("capital", "Capital (pre-2025, not split by owner)", G_CAP, None, ["Capital"]),
    ("capital.park_board", "Capital: Minneapolis Park & Recreation Board", G_CAP, None, []),
    ("capital.misc", "Capital: Miscellaneous Projects", G_CAP, None, []),
    ("capital.mbc", "Capital: Municipal Building Commission", G_CAP, None, []),
    ("capital.public_grounds", "Capital: Public Grounds and Facilities", G_CAP, None, []),
    ("capital.public_works", "Capital: Public Works Department", G_CAP, None, []),
]

# Department-page table names that differ from the schedule department they stand for.
DEPT_PAGE_UNITS = {
    "Downtown Assets": "downtown_assets.core",   # Peavey Plaza has its own table; together = schedule's Downtown Assets
    "Peavey Plaza": "downtown_assets.peavey_plaza",
}


def norm(s):
    s = s.lower().replace("&", "and")
    s = re.sub(r"\.\.\.$", "", s)
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


class Lookup:
    def __init__(self, entries):
        self.map = {}
        for e in entries:
            for name in [e[1]] + e[-1]:
                self.map[norm(name)] = e[0]

    def __call__(self, name, default=None):
        return self.map.get(norm(name), default)


dept_id = Lookup(DEPARTMENTS)
fund_id = Lookup([(f[0], f[1], f[3]) for f in FUND_TYPES])
rev_id = Lookup([(r[0], r[1], []) for r in REVENUE_TYPES])
exp_id = Lookup([(e[0], e[1], []) for e in EXPENSE_TYPES])

# Program names differ between the expense charts and the FTE tables; same id for both.
PROGRAM_ALIASES = {
    "city_attorney": {"Criminal Justice": "Criminal Division", "Civil Legal Services": "Civil Division"},
    "mecc_911": {"911": "911: MECC", "Radio Shop": "911: Radio Shop"},
    "fire": {"Community Outreach & Administration": "Community Outreach/Administration"},
    "police": {"Constitutional Policing": "MPD: Constitutional Policing",
               "Investigations and Forensics": "MPD: Investigations & Forensics"},
    "health": {"Core Infrastructure": "Core Public Health Infrastructure",
               "Emergency Preparedness & Infectious Disease Preparation": "Emergency Preparedness and Infectious Disease Pre...",
               "Lead Poisoning & Healthy Homes": "Lead and Healthy Homes",
               "School Based Clinic Program": "School Based Clinics",
               "Food, Lodging, & Pools": "Food, Lodging and Pools",
               "Family & Early Childhood": "Family and Early Childhood",
               "Youth Development & Sexual Health": "Youth Development and Sexual Health"},
    "human_resources": {"HR Business Partner Solutions": "Business Partner Solutions",
                        "HR Investigations": "Investigations", "HR Labor Relations": "Labor Relations",
                        "HR Learning & Development Solutions": "Learning & Development",
                        "HR Talent Acquisition": "Talent Acquisition", "HR Total Compensation": "Total Compensation"},
    "information_technology": {"Workforce Enablement Services": "IT: Workforce Enablement Services"},
    "communications": {"Enterprise Communications": "Communications"},
    "convention_center": {"Minneapolis Convention Center Events Program": "Events",
                          "Minneapolis Convention Center Facilities Program": "Facilities"},
    "ncr": {"Neighborhood & Engagement Support": "Neighborhood and Engagement Support"},
}
# Full names for program charts whose titles were cut off in the PDF.
PROGRAM_FULL_NAMES = {
    ("health", "Emergency Preparedness and Infectious Disease Pre..."):
        "Emergency Preparedness and Infectious Disease Preparation",
}

SECTION_DEPT = {  # department section title -> department id
    "Office of Community Safety Administration": "ocs_admin",
    "Office of Public Service Administration": "ops_admin",
}

# Corrections to values printed in the source, each with its evidence.
CORRECTIONS = [
    {"where": "budget_changes: Information Technology, Transfer out: Capital for Technology Improvement Plan (TIP)",
     "printed": "$250,00", "used": 250000,
     "evidence": "Schedule 6 shows Internal Service Funds transfer expenses of $250,000 in 2026; IT is the internal service fund that made it."},
    {"where": "dept_expense_by_fund: Human Resources, row labelled 'Proprietary'",
     "printed": "Proprietary $316,072", "used": "fund_type = internal_service",
     "evidence": "Schedule 3 lists Human Resources under Internal Service Funds at $316,072 for 2026."},
]


def period(col):
    m = re.match(r"(?:FY)?(\d{4})\s*(.*)", col)
    year, rest = int(m.group(1)), m.group(2).lower()
    basis = ("actual" if "actual" in rest else "plan" if "plan" in rest else "recommended" if "recommended" in rest
             else "adopted")
    return year, basis


# --------------------------------------------------------------------------- helpers

class Builder:
    def __init__(self, tables, sections, pages):
        self.tables = tables
        self.by_id = {t["id"]: t for t in tables}
        self.sections = sections
        self.pages = pages
        self.out = {}
        self.checks = []
        self.unmapped = defaultdict(set)
        self.derived_notes = []

    def table(self, title, page_from=None, page_to=None):
        hits = [t for t in self.tables if t["title"] == title
                and (page_from is None or t["page_start"] >= page_from)
                and (page_to is None or t["page_start"] <= page_to)]
        assert len(hits) == 1, (title, len(hits))
        return hits[0]

    def check(self, name, expected, actual, tol=5, detail=None):
        ok = expected is not None and actual is not None and abs(expected - actual) <= tol
        self.checks.append({"check": name, "expected": expected, "actual": actual,
                            "diff": None if expected is None or actual is None else round(actual - expected, 2),
                            "ok": ok, "detail": detail})
        return ok

    def map_or_flag(self, kind, fn, name):
        v = fn(name)
        if v is None:
            self.unmapped[kind].add(name)
        return v

    def rows_long(self, t, **extra):
        """Yield (row, year, basis, value) for every non-total row/column."""
        periods = [period(c) for c in t["columns"]]
        for r in t["rows"]:
            if r["kind"] != "row":
                continue
            for (year, basis), v in zip(periods, r["values"]):
                if v is None:
                    continue
                yield r, year, basis, v

    # ------------------------------------------------------------------- schedule 2
    def revenue_by_fund_type(self):
        rows = []
        per_fund = [t for t in self.tables if 490 <= t["page_start"] <= 494 and t["title"].endswith("revenues by type")
                    and t["title"] != "Revenues by type, all funds"]
        for t in per_fund:
            f = self.map_or_flag("fund_type", fund_id, t["title"].replace(" revenues by type", ""))
            for r, year, basis, v in self.rows_long(t):
                rows.append({"doc": DOC, "fund_type": f, "revenue_type": self.map_or_flag("revenue_type", rev_id, r["label"]),
                             "year": year, "basis": basis, "amount": v, "page": r["page"]})
        all_funds = self.table("Revenues by type, all funds")
        periods = [period(c) for c in all_funds["columns"]]
        # The all-funds table includes a little revenue that no fund-type table shows; keep it as 'unallocated'.
        for r in all_funds["rows"]:
            if r["kind"] != "row":
                continue
            for (year, basis), v in zip(periods, r["values"]):
                got = sum(x["amount"] for x in rows if x["year"] == year and x["revenue_type"] == rev_id(r["label"]))
                if abs(v - got) > 5:
                    rows.append({"doc": DOC, "fund_type": "unallocated", "revenue_type": rev_id(r["label"]),
                                 "year": year, "basis": basis, "amount": v - got, "page": r["page"], "derived": True,
                                 "derivation": "all-funds table minus the fund-type tables (Schedule 2)"})
        for r in all_funds["rows"]:
            for (year, basis), v in zip(periods, r["values"]):
                got = sum(x["amount"] for x in rows if x["year"] == year and
                          (r["kind"] == "total" or x["revenue_type"] == rev_id(r["label"])))
                self.check(f"Schedule 2: fund tables add up to all-funds '{r['label']}' {year}", v, got)
        self.out["revenue_by_fund_type"] = {
            "grain": ["fund_type", "revenue_type", "year"],
            "source": "Schedule 2: Revenues by fund and type (pp. 490-494)",
            "rows": rows}

    # ------------------------------------------------------------------- schedule 3
    def expense_by_fund_dept(self):
        rows = []
        per_fund = [t for t in self.tables if 495 <= t["page_start"] <= 500 and "expenses by department" in t["title"]
                    and t["title"] != "Expenses by department, all funds"]
        for t in per_fund:
            f = self.map_or_flag("fund_type", fund_id, t["title"].replace(" expenses by department", ""))
            for r, year, basis, v in self.rows_long(t):
                rows.append({"doc": DOC, "fund_type": f, "department": self.map_or_flag("department", dept_id, r["label"]),
                             "year": year, "basis": basis, "amount": v, "page": r["page"]})
            tot = [r for r in t["rows"] if r["kind"] == "total"][0]
            for (year, basis), v in zip([period(c) for c in t["columns"]], tot["values"]):
                self.out.setdefault("_published", []).append(
                    {"what": f"expenses, {f} funds (Schedule 3)", "year": year, "basis": basis, "amount": v, "page": tot["page"]})
        all_funds = self.table("Expenses by department, all funds")
        periods = [period(c) for c in all_funds["columns"]]
        for r in all_funds["rows"]:
            if r["kind"] != "row":
                continue
            for (year, basis), v in zip(periods, r["values"]):
                d = dept_id(r["label"])
                got = sum(x["amount"] for x in rows if x["year"] == year and x["department"] == d)
                if abs(v - got) > 5:
                    # 'Other' matches the Joint Venture line on p.97 (2023: $50,619; 2024: $45,500)
                    f = "joint_venture" if d == "other" else "unallocated"
                    rows.append({"doc": DOC, "fund_type": f, "department": d, "year": year, "basis": basis,
                                 "amount": v - got, "page": r["page"], "derived": True,
                                 "derivation": "all-funds table minus the fund-type tables (Schedule 3)"})
        for r in all_funds["rows"]:
            for (year, basis), v in zip(periods, r["values"]):
                got = sum(x["amount"] for x in rows if x["year"] == year and
                          (r["kind"] == "total" or x["department"] == dept_id(r["label"])))
                self.check(f"Schedule 3: fund tables add up to all-funds '{r['label']}' {year}", v, got)
        self.out["expense_by_fund_dept"] = {
            "grain": ["fund_type", "department", "year"],
            "source": "Schedule 3: Expenses by fund and department (pp. 495-500)",
            "rows": rows}

    # ------------------------------------------------------------------- department pages
    def dept_by_fund(self):
        exp, rev = [], []
        for t in self.tables:
            m = re.match(r"(.+?) (expenses|revenues) by fun", t["title"])
            if not m or t["page_start"] > 399:
                continue
            unit = m.group(1)
            d = DEPT_PAGE_UNITS.get(unit) or self.map_or_flag("department", dept_id, unit)
            target = exp if m.group(2) == "expenses" else rev
            for r, year, basis, v in self.rows_long(t):
                label = r["label"]
                note = None
                if label == "Proprietary":
                    label, note = "Internal Service", "row printed as 'Proprietary'; see corrections"
                row = {"doc": DOC, "department": d, "fund_type": self.map_or_flag("fund_type", fund_id, label),
                       "year": year, "basis": basis, "amount": v, "page": r["page"]}
                if note:
                    row["note"] = note
                target.append(row)
            tot = [r for r in t["rows"] if r["kind"] == "total"]
            if tot:
                for (year, basis), v in zip([period(c) for c in t["columns"]], tot[-1]["values"]):
                    got = sum(x["amount"] for x in target if x["department"] == d and x["year"] == year)
                    self.check(f"Dept page: {unit} {m.group(2)} by fund rows = TOTAL {year}", v, got)
        self.out["dept_expense_by_fund"] = {
            "grain": ["department", "fund_type", "year"],
            "source": "Department pages: '<department> expenses by fund (2023-2026)'",
            "note": "Department-page view. It can differ from Schedule 3 for the same department: Schedule 3 assigns some "
                    "debt service, capital and grant spending differently. Compare with the 'Department pages vs "
                    "Schedule 3' checks before mixing the two.",
            "rows": exp}
        self.out["dept_revenue_by_fund"] = {
            "grain": ["department", "fund_type", "year"],
            "source": "Department pages: '<department> revenues by fund (2023-2026)'",
            "rows": rev}

    # ------------------------------------------------------------------- programs
    def section_dept(self, title):
        return SECTION_DEPT.get(title) or dept_id(title) or {
            "Convention Center and Downtown Assets": "convention_center_downtown_assets"}.get(title)

    def programs(self):
        rows, programs, dept_totals = [], {}, []
        for s in self.sections:
            sec_dept = self.section_dept(s["section"])
            for p in s["programs"]:
                if p["dept_level"]:
                    unit = re.sub(r" (expenses|revenues) by.*", "", p["title"])
                    d = DEPT_PAGE_UNITS.get(unit) or dept_id(unit) or sec_dept
                    dept_totals.append({"department": d, "flow": p["kind"], "year": 2026, "basis": "adopted",
                                        "amount": round(p["amount"], 2), "page": p["page"]})
                    continue
                unit_dept = DEPT_PAGE_UNITS.get(p["unit"]) or dept_id(p["unit"] or "") or sec_dept
                name = PROGRAM_FULL_NAMES.get((unit_dept, p["title"]), p["title"])
                d = unit_dept
                if unit_dept == "public_works":  # Public Works programs are its divisions
                    d = self.map_or_flag("department", dept_id, p["title"])
                pid = f"{d}.{norm(name).replace(' ', '_')}" if d != unit_dept or norm(name) != norm(dict(
                    (x[0], x[1]) for x in DEPARTMENTS).get(d, "")) else f"{d}.all"
                programs[pid] = {"id": pid, "name": name, "department": d, "aliases": []}
                rows.append({"doc": DOC, "department": d, "program": pid, "year": 2026, "basis": "adopted",
                             "amount": round(p["amount"]), "amount_exact": p["amount"], "page": p["page"]})
        # check: programs add up to the department total shown on the first department page
        by_parent = defaultdict(float)
        dims = {d[0]: d for d in DEPARTMENTS}
        for r in rows:
            d = r["department"]
            top = dims[d][3] if dims[d][3] == "public_works" else d
            by_parent[top] += r["amount_exact"]
        for t in dept_totals:
            if t["flow"] != "expenses" or t["department"] not in by_parent:
                continue
            self.check(f"Programs add up to department total: {t['department']} 2026", t["amount"],
                       round(by_parent[t["department"]], 2), tol=1)
        self.programs_dim = programs
        self.out["expense_by_program"] = {
            "grain": ["program", "year"],
            "source": "Department pages: program charts captioned 'Expenses in 2026'",
            "note": "2026 only; the PDF gives no program figures for other years. amount is rounded to whole dollars; "
                    "amount_exact keeps the cents printed.",
            "rows": rows}
        self.dept_totals = dept_totals

    # ------------------------------------------------------------------- FTE
    def fte(self):
        by_dept = []
        t = self.table("Budgeted FTE count by department")
        for r, year, basis, v in self.rows_long(t):
            if r["label"] == "FTE COUNT":
                continue
            by_dept.append({"doc": DOC, "department": self.map_or_flag("department", dept_id, r["label"]),
                            "year": year, "basis": "adopted", "fte": v, "page": r["page"]})
        tot = [r for r in t["rows"] if r["label"] == "FTE COUNT"][0]
        for (year, _), v in zip([period(c) for c in t["columns"]], tot["values"]):
            self.check(f"Schedule 5: FTE by department adds up {year}", v,
                       round(sum(x["fte"] for x in by_dept if x["year"] == year), 3), tol=0.01)
        self.out["fte_by_department"] = {"grain": ["department", "year"],
                                         "source": "Schedule 5: Staffing information (p. 502)", "rows": by_dept}

        by_fund, by_program, by_job = [], [], []
        # walk dept-page FTE tables in order, attaching each to the section it sits in
        sec_of_page = {}
        for s in self.sections:
            for p in range(s["page_start"], s["page_end"] + 1):
                sec_of_page[p] = s["section"]
        last_title = None
        for t in self.tables:
            if t["page_start"] > 399 or t["page_start"] < 102:
                continue
            title = t["title"]
            if not title and t["columns"][0] == "2024 Adopted Budget" and last_title:
                title = "Budgeted FTE count by job title"  # a long job-title table continued on the next page
            last_title = title
            if not title.startswith("Budgeted FTE count by"):
                continue
            d = self.section_dept(sec_of_page[t["page_start"]])
            kind = title.replace("Budgeted FTE count by ", "")
            for r, year, basis, v in self.rows_long(t):
                base = {"doc": DOC, "department": d, "year": year, "basis": basis, "fte": v, "page": r["page"]}
                if kind == "fund":
                    by_fund.append({**base, "fund_type": self.map_or_flag("fund_type", fund_id, r["label"])})
                elif kind == "program":
                    by_program.append({**base, "program": self.program_id(d, r["label"])})
                else:
                    by_job.append({**base, "job_title": r["label"]})
        self.out["fte_by_dept_fund"] = {"grain": ["department", "fund_type", "year"],
                                        "source": "Department pages: 'Budgeted FTE count by fund'", "rows": by_fund}
        self.out["fte_by_program"] = {"grain": ["program", "year"],
                                      "source": "Department pages: 'Budgeted FTE count by program'",
                                      "note": "FTE tables name some programs differently from the expense charts; "
                                              "PROGRAM_ALIASES in build_dataset.py maps them onto the same program id.",
                                      "rows": by_program}
        self.out["fte_by_job_title"] = {"grain": ["department", "job_title", "year"],
                                        "source": "Department pages: 'Budgeted FTE count by job title'", "rows": by_job}
        # FTE by fund per department vs Schedule 5
        sched = {(x["department"], x["year"]): x["fte"] for x in by_dept}
        agg = defaultdict(float)
        for x in by_fund:
            agg[(x["department"], x["year"])] += x["fte"]
        for k, v in sorted(agg.items(), key=str):
            if k in sched:
                self.check(f"Dept-page FTE by fund vs Schedule 5: {k[0]} {k[1]}", sched[k], round(v, 3), tol=0.01)

    def program_id(self, d, label):
        """Find the expense-chart program this FTE-table program is, or create one."""
        if d == "public_works":
            sub = dept_id(label)
            pid = f"{sub}.all" if sub else None
            if pid and pid not in self.programs_dim:
                # expense chart named the division differently; find it by department
                pid = next((p for p, v in self.programs_dim.items() if v["department"] == sub), pid)
            if pid:
                return pid
        dims = {x[0]: x for x in DEPARTMENTS}
        if dept_id(label) == d and f"{d}.all" in self.programs_dim:  # program named after its department
            return f"{d}.all"
        children = [x[0] for x in DEPARTMENTS if x[3] == d]
        for scope in [d] + children:  # aliases may be filed under a sub-unit (e.g. Convention Center)
            if label in PROGRAM_ALIASES.get(scope, {}):
                d_alias, alias = scope, PROGRAM_ALIASES[scope][label]
                break
        else:
            d_alias, alias = d, label
        alias = PROGRAM_FULL_NAMES.get((d_alias, alias), alias)
        for pid, p in self.programs_dim.items():
            same_dept = p["department"] == d or dims[p["department"]][3] == d
            if same_dept and norm(p["name"]) == norm(alias):
                if label != p["name"] and label not in p["aliases"]:
                    p["aliases"].append(label)
                return pid
        # programs with staff but no expense chart (or charts under a sub-unit)
        sub = next((x[0] for x in DEPARTMENTS if x[3] == d and norm(x[1]) == norm(label)), None)
        if sub:
            pid = next((p for p, v in self.programs_dim.items() if v["department"] == sub), None)
            if pid:
                return pid
        pid = f"{d}.{norm(label).replace(' ', '_')}"
        self.programs_dim.setdefault(pid, {"id": pid, "name": label, "department": d, "aliases": [],
                                           "note": "appears only in the FTE table"})
        return pid

    # ------------------------------------------------------------------- expense types
    def expense_by_fund_type_and_type(self):
        rows = []
        gf = self.table("General Fund Revenues vs. Expenses, 2023-2026", 60, 65)
        for r, year, basis, v in self.rows_long(gf):
            if r["group"] == "Expenses" and exp_id(r["label"]):
                rows.append({"doc": DOC, "fund_type": "general", "expense_type": exp_id(r["label"]),
                             "year": year, "basis": basis, "amount": v, "page": r["page"], "derived": False})
        # p.489 "Expense and revenue detail": 2026, by fund type. The Enterprise column is cut off at the page edge.
        page = self.pages[488]
        cols = ["general", "special_revenue", "capital_projects", "debt_service", "internal_service", "enterprise"]
        detail, prefixes, section = {}, {}, None
        for l in page["lines"]:
            if l["text"] in ("Expenses by type", "Revenues by type"):
                section = l["text"]
                continue
            if section != "Expenses by type":
                continue
            vals = [w["text"] for w in l["words"] if w["text"].startswith("$")]
            label = " ".join(w["text"] for w in l["words"] if not w["text"].startswith("$"))
            if label == "Total expenses":
                detail["_total"] = [int(v.replace("$", "").replace(",", "")) for v in vals[:5]]
                prefixes["_total"] = vals[5]
                section = None
                continue
            e = exp_id(label)
            if not e:
                continue
            detail[e] = [int(v.replace("$", "").replace(",", "")) for v in vals[:5]]
            prefixes[e] = vals[5] if len(vals) > 5 else None
        for e, vals in detail.items():
            if e == "_total":
                continue
            for f, v in zip(cols[:5], vals):
                if f == "general":
                    gf26 = next(x for x in rows if x["fund_type"] == "general" and x["expense_type"] == e and x["year"] == 2026)
                    self.check(f"GF 2026 {e}: p.62 table vs p.489 detail", gf26["amount"], v, tol=0)
                    continue
                rows.append({"doc": DOC, "fund_type": f, "expense_type": e, "year": 2026, "basis": "adopted",
                             "amount": v, "page": 489, "derived": False})
        # Derive Enterprise 2026 = all funds excl. transfers (p.81) - other funds - component units (all capital).
        allf = self.table("City spending, all funds 2023-26")
        all26 = {exp_id(r["label"]): r["values"][3] for r in allf["rows"] if r["kind"] == "row"}
        transfers_by_fund = {fund_id(r["label"]): r["values"][3]
                             for r in self.table("All interfund transfer expenses by fund")["rows"] if r["kind"] == "row"}
        cu_total = sum(x["amount"] for x in self.out["expense_by_fund_dept"]["rows"]
                       if x["fund_type"] == "component_units" and x["year"] == 2026)
        for e in [x[0] for x in EXPENSE_TYPES]:
            if e == "transfers":
                v = transfers_by_fund["enterprise"]
                how = "Schedule 6 interfund transfer expenses, Enterprise, 2026"
            else:
                others = sum(x["amount"] for x in rows if x["year"] == 2026 and x["expense_type"] == e
                             and x["fund_type"] != "enterprise")
                cu = cu_total if e == "capital_equipment" else 0
                v = all26.get(e, 0) - others - cu
                how = ("p.81 all-funds-excluding-transfers by type, minus the other five fund types on p.489"
                       + (", minus Component Units (all capital, Schedule 3)" if cu else ""))
            pre = prefixes.get(e)
            ok = pre is None or f"${v:,}".startswith(pre.rstrip(","))
            row = {"doc": DOC, "fund_type": "enterprise", "expense_type": e, "year": 2026, "basis": "adopted",
                   "amount": v, "page": 489, "derived": True, "derivation": how}
            if not ok:
                # the derivation disagrees with the visible digits: trust the page, to the nearest thousand
                floor = int(pre.replace("$", "").replace(",", "")) * 1000
                row.update({"amount": floor, "precision": "thousands",
                            "derivation": f"PDF shows only '{pre}' (cut off at the page edge); amount is that figure "
                                          f"rounded down to the thousand. Derivation from p.81 gave {v:,}, which "
                                          f"contradicts the visible digits."})
            self.derived_notes.append((e, pre, v, ok))
            rows.append(row)
        rows.append({"doc": DOC, "fund_type": "component_units", "expense_type": "capital_equipment", "year": 2026,
                     "basis": "adopted", "amount": cu_total, "page": 498, "derived": True,
                     "derivation": "Component Units spending is entirely capital (Schedule 3: Park Board and MBC capital)"})
        tot26 = sum(x["amount"] for x in rows if x["year"] == 2026)
        sched3 = sum(x["amount"] for x in self.out["expense_by_fund_dept"]["rows"] if x["year"] == 2026)
        self.check("Expense by fund type and type, 2026, adds up to Schedule 3 total "
                   "(within the thousands cut off in the Enterprise column)", sched3, tot26, tol=3000)
        self.out["expense_by_fund_type_and_type"] = {
            "grain": ["fund_type", "expense_type", "year"],
            "source": "General Fund 2023-2026: p.62. Other fund types, 2026 only: 'Expense and revenue detail' p.489.",
            "note": "Enterprise (and Component Units) for 2026 are derived because the PDF cuts the Enterprise column "
                    "off at the page edge; each derived value is checked against the visible leading digits.",
            "rows": rows}

    # ------------------------------------------------------------------- GF plan / transfers
    def general_fund_plan(self):
        rows = []
        for title, flow, lookup in (("General Fund revenues vs expenditures, 2026-2031 General Fund Revenues, 2026-2031",
                                     "revenue", rev_id),
                                    ("General Fund Expenses 2026-2031", "expense", exp_id)):
            t = self.table(title)
            for r, year, basis, v in self.rows_long(t):
                rows.append({"doc": DOC, "flow": flow, "type": self.map_or_flag(flow + "_type", lookup, r["label"]),
                             "year": year, "basis": basis, "amount": v, "page": r["page"]})
            tot = [r for r in t["rows"] if r["kind"] == "total"][0]
            for (year, basis), v in zip([period(c) for c in t["columns"]], tot["values"]):
                got = sum(x["amount"] for x in rows if x["flow"] == flow and x["year"] == year)
                self.check(f"GF five-year plan {flow} {year} adds up", v, got)
        self.out["general_fund_plan"] = {
            "grain": ["flow", "type", "year"],
            "source": "Five-year financial direction (pp. 77-78)",
            "note": "2027-2031 are the plan as of this book; compare with the 2027 Mayor's Recommended Budget.",
            "rows": rows}

    def transfers_out_by_fund(self):
        t = self.table("All interfund transfer expenses by fund")
        rows = []
        for r, year, basis, v in self.rows_long(t):
            rows.append({"doc": DOC, "fund_type": self.map_or_flag("fund_type", fund_id, r["label"]), "year": year,
                         "basis": "adopted" if year == 2026 else basis, "amount": v, "page": r["page"]})
        self.out["transfers_out_by_fund"] = {
            "grain": ["fund_type", "year"], "source": "Schedule 6: Interfund transfer expenses (p. 504)",
            "note": "The source labels the 2026 column 'Recommended Budget'; its total equals the adopted transfers in "
                    "Schedule 2, so it is recorded as adopted.",
            "rows": rows}

    # ------------------------------------------------------------------- budget changes
    def budget_changes(self):
        rows = []
        for s in self.sections:
            d = self.section_dept(s["section"])
            for n, c in enumerate(s["changes"], 1):
                comps = c["components"]
                note = None
                if c["amount_text"] and c["amount_text"].startswith("$250,00 "):
                    comps = [{**comps[0], "amount": -250000}]
                    note = "amount printed as '$250,00'; see corrections"
                counter = c.get("transfer_counterparty")
                row = {
                    "doc": DOC, "id": f"{DOC}.{d}.{n:02d}", "department": d, "year": 2026,
                    "category": c["category"], "number": c["number"], "title": c["title"],
                    "amount_net": sum(x["amount"] for x in comps),
                    "amount_ongoing": sum(x["amount"] for x in comps if x["duration"] == "ongoing"),
                    "amount_one_time": sum(x["amount"] for x in comps if x["duration"] == "one-time"),
                    "fund_type": next((fund_id(x["fund"].replace(" Fund", "")) for x in comps if x["fund"]), None),
                    "components": comps, "amount_text": c["amount_text"], "amount_source": c["amount_source"],
                    "counterparty_department": (self.map_or_flag("department", dept_id, counter)
                                                or self.section_dept(counter)) if counter else None,
                    "description": c["description"],
                    "equity_service_impact": c.get("equity_service_impact"),
                    "performance_impact": c.get("performance_impact"),
                    "needs_review": c["needs_review"] + ([note] if note else []),
                    "page": c["page"],
                }
                rows.append(row)
        xfer = sum(r["amount_net"] for r in rows if r["category"] == "Transfers" and r["counterparty_department"])
        self.check("Budget-change transfers between departments net to zero", 0, xfer, tol=0)
        self.out["budget_changes"] = {
            "grain": ["id"],
            "source": "Department pages: '2026 budget changes' (changes from the 2025 Adopted Budget)",
            "note": "Itemized changes only. They do not add up to the year-over-year change: inflationary growth to "
                    "keep the current service level is not itemized. fund_type is filled only when the text names a "
                    "fund. Transfers: positive = money into this department.",
            "rows": rows}
        self.change_summaries = [{"department": self.section_dept(s["section"]), "summary": s["changes_summary"]}
                                 for s in self.sections]

    # ------------------------------------------------------------------- cross-source checks
    def cross_checks(self):
        sched = defaultdict(float)
        for r in self.out["expense_by_fund_dept"]["rows"]:
            sched[(r["department"], r["year"])] += r["amount"]
        page = defaultdict(float)
        for r in self.out["dept_expense_by_fund"]["rows"]:
            page[(r["department"], r["year"])] += r["amount"]
        parent = {d[0]: d[3] for d in DEPARTMENTS}
        roll = defaultdict(float)
        for (d, y), v in sched.items():
            roll[(d, y)] += v
            if parent.get(d):
                roll[(parent[d], y)] += v
                if parent.get(parent[d]):
                    roll[(parent[parent[d]], y)] += v
        page_roll = defaultdict(float)
        for (d, y), v in page.items():
            page_roll[(d, y)] += v
            if d.startswith("downtown_assets."):
                page_roll[("downtown_assets", y)] += v
        for (d, y), v in sorted(page_roll.items(), key=str):
            if d.startswith("downtown_assets."):
                continue
            self.check(f"Department pages vs Schedule 3: {d} {y}", roll.get((d, y)), v, tol=5,
                       detail="informational: the two views can legitimately differ")
        # headline: total spending excluding transfers
        t26 = sum(r["amount"] for r in self.out["expense_by_fund_dept"]["rows"] if r["year"] == 2026)
        tr26 = sum(r["amount"] for r in self.out["transfers_out_by_fund"]["rows"] if r["year"] == 2026)
        self.check("Headline 2026 spending ($2.04B, p.80) = Schedule 3 total - interfund transfers", 2035677637,
                   t26 - tr26)
        r26 = sum(r["amount"] for r in self.out["revenue_by_fund_type"]["rows"] if r["year"] == 2026)
        rt26 = sum(r["amount"] for r in self.out["revenue_by_fund_type"]["rows"]
                   if r["year"] == 2026 and r["revenue_type"] == "transfers")
        self.check("Headline 2026 revenue (p.83) = Schedule 2 total - transfers", 2036689425, r26 - rt26)

    # ------------------------------------------------------------------- assemble
    def build(self):
        self.revenue_by_fund_type()
        self.expense_by_fund_dept()
        self.dept_by_fund()
        self.programs()
        self.fte()
        self.expense_by_fund_type_and_type()
        self.general_fund_plan()
        self.transfers_out_by_fund()
        self.budget_changes()
        self.cross_checks()
        published = self.out.pop("_published")
        published += [
            {"what": "headline spending excluding independent boards and transfers", "year": 2026, "basis": "adopted",
             "amount": 2035677637, "page": 80},
            {"what": "headline revenue excluding independent boards and transfers", "year": 2026, "basis": "adopted",
             "amount": 2036689425, "page": 83},
            {"what": "property tax levy", "year": 2026, "basis": "adopted", "amount": 545000000, "page": 99,
             "note": "stated as '$545 million' in the text"},
        ]
        published += [{"what": f"department page total {t['flow']}: {t['department']}", **{k: t[k] for k in
                       ("year", "basis", "amount", "page")}} for t in self.dept_totals]
        dims = {
            "fund_types": [{"id": f[0], "name": f[1], "class": f[2]} for f in FUND_TYPES],
            "revenue_types": [{"id": r[0], "name": r[1], "category": r[2]} for r in REVENUE_TYPES],
            "expense_types": [{"id": e[0], "name": e[1], "category": e[2]} for e in EXPENSE_TYPES],
            "departments": [{"id": d[0], "name": d[1], "group": d[2], "parent": d[3], "aliases": d[4]}
                            for d in DEPARTMENTS],
            "programs": sorted(self.programs_dim.values(), key=lambda p: p["id"]),
        }
        failed = [c for c in self.checks if not c["ok"] and not (c["detail"] or "").startswith("informational")]
        return {
            "meta": {
                "title": "City of Minneapolis 2026 Adopted Budget",
                "documents": [{"id": DOC, "title": "2026 Adopted Budget", "stage": "adopted",
                               "date": "2025-12-09", "file": "2026 Adopted Budget.pdf", "pages": 557}],
                "units": "USD (whole dollars unless a field says otherwise); FTE for staffing tables",
                "basis_values": ["actual", "adopted", "recommended", "plan"],
                "notes": [
                    "Every row carries doc, year and basis; never compare rows across basis without meaning to.",
                    "Sum only within one table: each table's grain lists the fields that make a row unique.",
                    "The City's headline $2.04B excludes interfund transfers (Schedule 6) and the independent boards; "
                    "Schedule 2/3 totals include transfers.",
                    "Revenue types with category 'financing' (bond proceeds, use of fund balance) and 'interfund' "
                    "(transfers) are not new money.",
                ],
                "corrections": CORRECTIONS,
                "unmapped_names": {k: sorted(v) for k, v in self.unmapped.items()},
                "validation": {"checks_run": len(self.checks), "failed": len(failed)},
            },
            "dimensions": dims,
            "tables": self.out,
            "budget_change_summaries": self.change_summaries,
            "published_totals": published,
            "checks": self.checks,
        }


def write_csvs(ds, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    for name, t in list(ds["tables"].items()) + [(f"dim_{k}", {"rows": v}) for k, v in ds["dimensions"].items()]:
        rows = t["rows"]
        if not rows:
            continue
        keys = []
        for r in rows:
            for k in r:
                if k not in keys:
                    keys.append(k)
        with open(os.path.join(out_dir, f"{name}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys)
            w.writeheader()
            for r in rows:
                w.writerow({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in r.items()})


def write_validation(ds, path):
    checks = ds["checks"]
    hard = [c for c in checks if not (c["detail"] or "").startswith("informational")]
    info = [c for c in checks if (c["detail"] or "").startswith("informational")]
    lines = ["# Validation report: 2026 Adopted Budget dataset", "",
             f"{len(hard)} consistency checks, {sum(not c['ok'] for c in hard)} failed "
             f"(tolerance: a few dollars of rounding).", ""]
    fails = [c for c in hard if not c["ok"]]
    if fails:
        lines += ["## Failed checks", "", "| check | expected | actual | diff | detail |", "|---|---:|---:|---:|---|"]
        lines += [f"| {c['check']} | {c['expected']} | {c['actual']} | {c['diff']} | {c['detail'] or ''} |" for c in fails]
        lines.append("")
    diffs = [c for c in info if not c["ok"]]
    lines += ["## Department pages vs Schedule 3", "",
              f"{len(info)} department-years compared; {len(diffs)} differ. The department pages and Schedule 3 "
              "group some spending differently, so these are expected, not errors.", "",
              "| department-year | Schedule 3 | department page | difference |", "|---|---:|---:|---:|"]
    lines += [f"| {c['check'].split(': ', 1)[1]} | {c['expected']:,} | {c['actual']:,} | {c['diff']:,} |"
              if c["expected"] is not None else
              f"| {c['check'].split(': ', 1)[1]} | (none) | {c['actual']:,} | |" for c in diffs]
    lines += ["", "## Corrections applied", ""]
    lines += [f"- **{c['where']}**: printed `{c['printed']}`, used `{c['used']}`. {c['evidence']}" for c in ds["meta"]["corrections"]]
    review = [r for r in ds["tables"]["budget_changes"]["rows"] if r["needs_review"]]
    lines += ["", "## Budget-change items to review", ""]
    lines += [f"- {r['id']} {r['title']}: {'; '.join(r['needs_review'])} (p. {r['page']})" for r in review]
    um = ds["meta"]["unmapped_names"]
    lines += ["", "## Names not mapped to a dimension", "", "None." if not um else json.dumps(um, indent=1)]
    open(path, "w").write("\n".join(lines) + "\n")


def main(work_dir, out_dir):
    tables = json.load(open(os.path.join(work_dir, "tables.json")))
    sections = json.load(open(os.path.join(work_dir, "sections.json")))
    pages = json.load(open(os.path.join(work_dir, "lines.json")))
    ds = Builder(tables, sections, pages).build()
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "budget_2026_adopted.json"), "w") as f:
        json.dump(ds, f, indent=1)
    write_csvs(ds, os.path.join(out_dir, "csv"))
    write_validation(ds, os.path.join(out_dir, "VALIDATION.md"))
    v = ds["meta"]["validation"]
    print(f"checks: {v['checks_run']}, failed: {v['failed']}; unmapped: {ds['meta']['unmapped_names']}", file=sys.stderr)
    for name, t in ds["tables"].items():
        print(f"  {name}: {len(t['rows'])} rows", file=sys.stderr)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
