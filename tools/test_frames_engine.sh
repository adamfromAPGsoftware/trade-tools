#!/usr/bin/env bash
# Replays the Telopea worked example (the Harbourline Frames test pack) on a frames engine folder,
# without the Blender renders, and prints one JSON summary: every revision's total and a fingerprint
# of each cut list workbook tab. Used to prove the generic engine in map-takeoffs gives the same
# numbers as the Harbourline demo when it is given the Harbourline data.
#
#   bash tools/test_frames_engine.sh <engine folder> <work folder> [telopea pdf]
#
# The engine folder is copied into the work folder first, so nothing is written into it.
set -euo pipefail
ENGINE="$(cd "$1" && pwd)"
WORK="$2"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
E="$HERE/tests/frames/telopea"
PDF_IN="${3:-}"
URL="https://www.yourhome.gov.au/sites/default/files/2024-07/Technical%20drawings%20Telopea%20Sydney.pdf"

rm -rf "$WORK"; mkdir -p "$WORK"
rsync -a --exclude .venv --exclude jobs "$ENGINE/" "$WORK/engine/"
cd "$WORK/engine"
mkdir -p jobs
PDF="jobs/telopea.pdf"
if [ -n "$PDF_IN" ]; then cp "$PDF_IN" "$PDF"; else curl -sSL -o "$PDF" "$URL"; fi
F="uv run --quiet python tools/frames.py"

B=jobs/telopea-takeoff
$F start "$PDF" --out "$B" >/dev/null
cp $E/read/sheets.json $E/read/schedule.json $E/read/massing.json "$B/read/"
$F tiles "$B" --page 2 3 >/dev/null
mkdir -p "$B/read/tile-reads" && cp $E/read/tile-reads/*.json "$B/read/tile-reads/"
$F key "$B" >/dev/null
$F merge "$B" >/dev/null
$F overlay "$B" >/dev/null
$F takeoff "$B" >/dev/null
$F build "$B" --rev A >/dev/null
$F quote "$B" --rev A >/dev/null

NOS=jobs/telopea-no-schedule.pdf
uv run --quiet python -c "import pymupdf,sys; d=pymupdf.open(sys.argv[1]); d.delete_page(11); d.save(sys.argv[2])" "$PDF" "$NOS"
A=jobs/telopea-design
$F start "$NOS" --out "$A" >/dev/null
cp $E/read/sheets.a.json "$A/read/sheets.json"
cp $E/read/design-read.a.json "$A/read/design-read.json"
cp $E/read/input-check.json $E/read/massing.json "$A/read/"
cp $E/job.yaml "$A/job.yaml"
$F products "$A/products" >/dev/null
$F checklist "$A" >/dev/null
$F inputs "$A" >/dev/null
$F answer "$A" 1=yes >/dev/null
$F inputs "$A" >/dev/null
$F design "$A" >/dev/null
$F answer "$A" all >/dev/null
$F design "$A" >/dev/null
$F build "$A" --rev A >/dev/null
sed -i.bak 's/^colour: .*/colour: Monument/' "$A/job.yaml"
python3 - "$A/read/design-read.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p))
for o in d["openings"]:
    if o["id"] in ("W7", "W8"):
        o.update(type="casement_pair_over_fixed", sill_mm=600, quote="customer: match the bedroom windows")
json.dump(d, open(p, "w"), indent=1)
PY
$F design "$A" >/dev/null
$F build "$A" --rev B >/dev/null
$F compare "$A" A B >/dev/null
$F quote "$A" --rev B >/dev/null

uv run --quiet python - <<'PY'
import hashlib, json, glob
from openpyxl import load_workbook
out = {}
for x in sorted(glob.glob("jobs/*/result/rev */cut list rev *.xlsx")):
    wb = load_workbook(x, data_only=True)
    tabs = {}
    for ws in wb.worksheets:
        if ws.title == "Products":
            continue
        rows = [[c for c in r] for r in ws.iter_rows(values_only=True)]
        tabs[ws.title] = hashlib.sha1(json.dumps(rows[1:], default=str).encode()).hexdigest()[:10]
    tc = wb["Total cost"]
    total = [r for r in tc.iter_rows(values_only=True) if r and any(isinstance(v, str) and "Total" in v for v in r if v)]
    out[x.split("jobs/")[1]] = {"tabs": tabs, "total_rows": [[v for v in r if v is not None] for r in total][-3:]}
print(json.dumps(out, indent=1, default=str))
PY
