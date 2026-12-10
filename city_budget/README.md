# Minneapolis city budget dataset

Numbers from the **2026 Adopted Budget** (`2026 Adopted Budget.pdf`, 557 pages, December 9, 2025), in a form ready for analysis.

- `data/budget_2026_adopted.json`: everything in one file: `meta`, `dimensions`, `tables`, `published_totals`, `checks`
- `data/csv/`: one long-format CSV per table, plus `dim_*.csv` lookup tables
- `data/VALIDATION.md`: results of the consistency checks, corrections applied, and items to review
- `data/intermediate/`: tables and sections as extracted from the PDF, before cleanup (useful for tracing a number back to its page)

Rebuild from the PDF: `pip install -r scripts/requirements.txt && scripts/build.sh` (or set `PYTHON=` to the interpreter to use).

## Tables

Every row has `doc`, `year`, `basis` (`actual`, `adopted`, `plan`), an amount, and the `page` it came from. **Only sum within one table.** The tables overlap, so adding rows from two tables double-counts.

| table | one row per | years | source |
|---|---|---|---|
| `revenue_by_fund_type` | fund type × revenue type | 2023–2026 | Schedule 2 |
| `expense_by_fund_dept` | fund type × department | 2023–2026 | Schedule 3 |
| `dept_expense_by_fund` / `dept_revenue_by_fund` | department × fund type | 2023–2026 | department pages |
| `expense_by_program` | program | 2026 | department pages (program charts) |
| `expense_by_fund_type_and_type` | fund type × expense type (salaries, fringes…) | GF 2023–2026; other funds 2026 | pp. 62, 489 |
| `general_fund_plan` | revenue or expense type | 2026–2031 plan | five-year financial direction |
| `transfers_out_by_fund` | fund type | 2023–2026 | Schedule 6 |
| `fte_by_department`, `fte_by_dept_fund`, `fte_by_program`, `fte_by_job_title` | as named | 2024–2026 | Schedule 5, department pages |
| `budget_changes` | itemized change (cut, addition, dedicated funding, transfer) | 2026 vs 2025 | department pages |

The lookup tables (`dim_departments`, `dim_programs`, `dim_fund_types`, `dim_revenue_types`, `dim_expense_types`) hold names and groupings. A department's `parent` field is used to roll up, for example the Public Works divisions into Public Works. Its `group` field is the City's grouping: Community Safety, Public Service, and so on.

## Things to know

- **The two big totals mean different things.** The City's headline figure ($2.04B spending) leaves out interfund transfers. The Schedule 2 and 3 totals ($2.17B) include them. Both are reproduced in `checks`.
- **Not all revenue is new money.** Revenue types have a `category`: `revenue`, `financing` (bond proceeds, use of fund balance) or `interfund` (transfers).
- **Department pages and Schedule 3 can disagree for the same department.** CPED is the clearest case: some of its debt service and capital is counted elsewhere. `VALIDATION.md` lists every difference.
- **Programs only have 2026 figures,** and only for spending.
- **`budget_changes` lists only the changes the City itemized.** Inflationary growth isn't itemized, so these items don't add up to a department's year-over-year change. `fund_type` is filled in only when the text names a fund.
- **Two values came from repair work.** The Enterprise column on p. 489 is cut off at the page edge, so those values are derived or rounded to the thousand (see `derived` and `precision`). One source typo ("$250,00") is corrected, with the evidence in `meta.corrections`.

## Example (DuckDB)

```sql
-- 2026 spending by department group, all funds
select d."group", round(sum(amount)/1e6, 1) as millions
from 'data/csv/expense_by_fund_dept.csv' e
join 'data/csv/dim_departments.csv' d on e.department = d.id
where year = 2026
group by 1 order by 2 desc;
```

## 2027-28 Mayor's Recommended Budget

`2027 mayors budget proposal.pdf` (719 pages, August 12, 2026) is a ClearGov web book with a different layout. It has its own extractor (`scripts/extract_cleargov.py`) and builder (`scripts/build_2027.py`). The 2027 data uses the same schema and dimensions as 2026; `doc` = `2027_recommended`.

- `data/budget_2027_recommended.json`, `data/csv_2027/`, `data/VALIDATION_2027.md` (870 checks, 0 failed)
- Years: 2024-2025 actual, 2026 adopted, 2027 recommended, 2028 plan (2027-2032 for the levy).
- **Use this book's own 2026 column for 2026 vs 2027 comparisons.** It restates 2026 on the same basis, and differs from the 2026 book in places (IT, Arts, capital, self-insurance, transfers).
- The schedules (Schedule 3, Schedule 5) keep the current departments. The department pages follow the proposed reorganization: `communications_ncr` merger, REIB folded into HR, PMI into OPS Admin. Use the schedules to compare departments across years.
- New or renamed departments in this book: `capital_improvements` (one line; the 2026 book split capital by owner), `interfund_transfers`, `hud_projects`, `communications_ncr`. Aliases map "Debt Service", "Self-Insurance" and the others to the 2026 ids.
- Tables only in 2027: `dept_expense_by_type` and `expense_by_program` (FY27/FY28 only), `expense_by_type`, `fte_by_fund`, `tax_and_aid_detail` (sales taxes, LGA), and `property_tax_levy`.
- `property_tax_levy` holds the levy by component from **both** books (2026 book p.75: 2025-2031; 2027 book p.90: 2026-2032). Both are images in the PDFs. The values were transcribed and checked against the printed totals. Four cells are blacked out in the 2026 image; they are derived and flagged `derived`.

### Property tax analysis

`data/PROPERTY_TAX.md` (readable) and `data/property_tax_2026_2027.json` (data) cover:

1. The levy by component, 2026 vs 2027, and vs the 2026 book's plan for 2027.
2. General Fund revenue and spending mix: why the General Fund levy rises.
3. An **estimate** of the General Fund levy by department, allocated in proportion to each department's net General Fund cost (spending minus the department's own General Fund revenue).
4. The itemized General Fund budget changes.

## Adding another budget

Load it as a new `doc` (for example `2027_adopted`) into the same tables. Then compare 2026 adopted against 2027 recommended per department. Map any renamed departments through the `aliases` in `DEPARTMENTS` and `PROGRAM_ALIASES` in `scripts/build_dataset.py`. Names the build can't map are listed in `meta.unmapped_names`.
