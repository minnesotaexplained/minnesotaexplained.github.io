# Validation report: 2026 Adopted Budget dataset

658 consistency checks, 0 failed (tolerance: a few dollars of rounding).

## Department pages vs Schedule 3

124 department-years compared; 17 differ. The department pages and Schedule 3 group some spending differently, so these are expected, not errors.

| department-year | Schedule 3 | department page | difference |
|---|---:|---:|---:|
| arts_cultural_affairs 2023 | 2,191,352.0 | 1,453,099.0 | -738,253.0 |
| arts_cultural_affairs 2024 | 2,297,907.0 | 1,825,583.0 | -472,324.0 |
| cped 2023 | 130,795,581.0 | 124,973,499.0 | -5,822,082.0 |
| cped 2024 | 156,415,482.0 | 145,892,150.0 | -10,523,332.0 |
| cped 2025 | 124,572,816.0 | 118,963,640.0 | -5,609,176.0 |
| cped 2026 | 124,756,024.0 | 118,975,207.0 | -5,780,817.0 |
| downtown_assets 2025 | 1,894,254.0 | 504,254.0 | -1,390,000.0 |
| finance_property_services 2025 | 64,620,171.0 | 64,351,312.0 | -268,859.0 |
| fire 2024 | 89,784,471.0 | 89,797,877.0 | 13,406.0 |
| human_resources 2023 | 11,319,946.0 | 11,316,446.0 | -3,500.0 |
| human_resources 2024 | 14,567,644.0 | 14,563,644.0 | -4,000.0 |
| human_resources 2025 | 11,194,045.0 | 11,190,045.0 | -4,000.0 |
| human_resources 2026 | 11,447,222.0 | 11,443,222.0 | -4,000.0 |
| information_technology 2025 | 49,598,122.0 | 47,712,755.0 | -1,885,367.0 |
| information_technology 2026 | 53,782,994.0 | 48,211,994.0 | -5,571,000.0 |
| public_works 2023 | 392,674,087.0 | 392,674,769.0 | 682.0 |
| public_works 2024 | 436,614,873.0 | 436,618,714.0 | 3,841.0 |

## Corrections applied

- **budget_changes: Information Technology, Transfer out: Capital for Technology Improvement Plan (TIP)**: printed `$250,00`, used `250000`. Schedule 6 shows Internal Service Funds transfer expenses of $250,000 in 2026; IT is the internal service fund that made it.
- **dept_expense_by_fund: Human Resources, row labelled 'Proprietary'**: printed `Proprietary $316,072`, used `fund_type = internal_service`. Schedule 3 lists Human Resources under Internal Service Funds at $316,072 for 2026.

## Budget-change items to review

- 2026_adopted.finance_property_services.04 Budgeted position addition: amount taken from running text, not a parenthetical (p. 248)
- 2026_adopted.information_technology.02 Transfer out: Capital for Technology Improvement Plan (TIP): malformed amount in source: $250,00 one-time funding for Capital for Techno; amount printed as '$250,00'; see corrections (p. 306)

## Names not mapped to a dimension

None.
