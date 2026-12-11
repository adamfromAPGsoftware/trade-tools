#!/usr/bin/env bash
# Replays the Telopea worked example with the reads saved here, so you can see every output
# without re-reading the drawings. Run from the repo folder: bash examples/telopea/replay.sh
set -euo pipefail
PDF="jobs/Technical drawings Telopea Sydney.pdf"
URL="https://www.yourhome.gov.au/sites/default/files/2024-07/Technical%20drawings%20Telopea%20Sydney.pdf"
mkdir -p jobs
[ -f "$PDF" ] || curl -sSL -o "$PDF" "$URL"
F="uv run python tools/frames.py"
E=examples/telopea

# Avenue B: the design was supplied (takeoff)
B=jobs/telopea-takeoff
rm -rf "$B"
$F start "$PDF" --out "$B" >/dev/null
cp $E/read/sheets.json $E/read/schedule.json $E/read/massing.json "$B/read/"
$F tiles "$B" --page 2 3 >/dev/null
mkdir -p "$B/read/tile-reads" && cp $E/read/tile-reads/*.json "$B/read/tile-reads/"
$F key "$B" >/dev/null
$F merge "$B" >/dev/null
$F overlay "$B" >/dev/null
$F takeoff "$B"
$F build "$B" --rev A
$F render "$B" --rev A                   # step 6 (optional): the takeoff on the house in 3D
$F quote "$B" --rev A                    # step 7 (optional): the quote with the 2D drawings

# Avenue A: no design supplied. The builder sent the drawings without the window and door
# schedule (page 12), so head and sill heights are not printed anywhere.
NOS=jobs/telopea-no-schedule.pdf
[ -f "$NOS" ] || uv run python -c "import pymupdf,sys; d=pymupdf.open(sys.argv[1]); d.delete_page(11); d.save(sys.argv[2])" "$PDF" "$NOS"
A=jobs/telopea-design
rm -rf "$A"
$F start "$NOS" --out "$A" >/dev/null
cp $E/read/sheets.a.json "$A/read/sheets.json"
cp $E/read/design-read.a.json "$A/read/design-read.json"
cp $E/read/input-check.json $E/read/massing.json "$A/read/"
cp $E/job.yaml "$A/job.yaml"
# The input check: 8 of 10 found, head and sill heights missing, RFI-001 drafted (not sent)
$F products "$A/products" >/dev/null       # step 1: the product toolkit and DXF block library
$F checklist "$A" >/dev/null           # step 2: the ticked checklist picture (result/checklist.png)
$F inputs "$A"
$F answer "$A" 1=yes >/dev/null        # the person approves the suggested head line and door height
$F inputs "$A" >/dev/null
$F design "$A" >/dev/null
$F answer "$A" all >/dev/null          # in a real run the person answers; here we take the suggestions
$F design "$A"
$F build "$A" --rev A

# A revision: the customer wants Monument frames, and the bathroom and ensuite windows
# to match the bedrooms (casement pair over fixed, sill 600)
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
$F build "$A" --rev B
$F compare "$A" A B
$F render "$A" --rev B                   # step 6 (optional)
$F quote "$A" --rev B --with-3d          # step 7 (optional): the quote with the 3D renders
