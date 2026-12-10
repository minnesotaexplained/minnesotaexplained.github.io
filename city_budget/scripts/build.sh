#!/usr/bin/env bash
# Rebuild the datasets from the PDFs.
# Usage: scripts/build.sh [2026|2027|all]   (default all; uses $PYTHON, default python3; needs pdfplumber)
set -euo pipefail
here="$(cd "$(dirname "$0")/.." && pwd)"
py="${PYTHON:-python3}"
which="${1:-all}"
work="$here/data/intermediate"
mkdir -p "$work"
if [[ "$which" == 2026 || "$which" == all ]]; then
  pdf="$here/2026 Adopted Budget.pdf"
  "$py" -I "$here/scripts/extract_lines.py" "$pdf" "$work/lines.json"
  "$py" -I "$here/scripts/extract_tables.py" "$work/lines.json" "$work/tables.json"
  "$py" -I "$here/scripts/extract_sections.py" "$work/lines.json" "$work/sections.json"
  "$py" -I "$here/scripts/build_dataset.py" "$work" "$here/data"
fi
if [[ "$which" == 2027 || "$which" == all ]]; then
  # 2027-28 Mayor's Recommended Budget: ClearGov web-book format, different extractor
  pdf="$here/2027 mayors budget proposal.pdf"
  "$py" -I "$here/scripts/extract_lines.py" "$pdf" "$work/lines_2027.json"
  "$py" -I "$here/scripts/extract_cleargov.py" "$work/lines_2027.json" "$work/cleargov_2027.json"
  "$py" -I "$here/scripts/build_2027.py" "$work/cleargov_2027.json" "$here/data"
fi
