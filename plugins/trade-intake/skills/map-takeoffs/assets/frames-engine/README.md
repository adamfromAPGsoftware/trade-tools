# Takeoff demo: window and door frames

One Claude skill that takes a set of building drawings and handles a frame maker's estimating work:

- a **takeoff** when the customer sent a design (it reads the legend and the window and door schedule,
  finds every tag on the plans and circles it);
- a **design** when they did not (a checklist first, then the builder's drawings as the common input:
  the fixed lines first, then the rules size and type every frame, check it, and draw it into the
  builder's own elevation);
- **revisions** of either, each one kept and compared with the last.

Every run ends with the same three outputs:

| Output | What is in it |
|---|---|
| `frames rev <code>.dxf` | every frame on its own layers, for AutoCAD (a `.dwg` too when the ODA File Converter is installed) |
| `shop drawings rev <code>.pdf` | the frames drawn into the builder's elevation, then one page per frame with its cut list, glass and title block |
| `cut list rev <code>.xlsx` | **Total cost** (each frame, cost, sell, GST), **Cut list** (every cut nested into stock lengths), **Glass**, **Supplier orders**, **Schedule** |

The demo company is **Harbourline Frames**, which is made up. Its range, prices and stock in `data/`
are demo values: change them to your own before you quote a real job.

## Install

You need [uv](https://docs.astral.sh/uv/) (it installs the Python libraries on first run).

**Claude Code**
```bash
claude plugin marketplace add <path to this folder>
claude plugin install harbourline-frames@harbourline-demo
```
Then type `/harbourline-frames:frames` or say "do a takeoff of these drawings".

**Claude Cowork / claude.ai**: add the same marketplace as a plugin, or upload `skills/frames` as a
skill with the repo alongside. Without helper agents Claude does the reading itself and skips the
blind second check.

## Try it on the worked example

The Telopea House drawings (YourHome, Australian Government, Design For Place, Sydney) are a public
12-sheet set with a window and door schedule. The example replays both avenues with the reads saved
in `examples/telopea/read/`, so you can see every output without re-reading the drawings:

```bash
bash examples/telopea/replay.sh
```

What it gives (10 Dec 2026):

| Run | Result |
|---|---|
| Takeoff (design supplied) | 22 tags on the ground and upper plans for 22 schedule rows: 16 windows, 6 doors, 54.17 m² of openings, no questions. Revision A total $31,450.73 ex GST (demo prices). |
| Design (north elevation only) | 10 frames on a head line of 2250. Two questions (the two sliding doors are over the HF-50 area limit at N2: suggestion, step up to HF-75). Two checks fail on Living 2, because only the north elevation has been read so far. Revision A $16,329.11. |
| Revision B | Monument instead of Black, and the bathroom and ensuite windows changed to match the bedrooms. `compare` lists the 6 changes; $17,690.01. |

Widths in the design run are measured from the reader's boxes on the 1:100 elevation, so they land
within a few per cent of the drawn size (1440 against 1500 on the upper windows). That is why every
output says check measure on site before ordering.

## How it is built

The method is the one that holds up on real estimating work:

1. **The eye reads, code measures.** The drawing reader (`agents/drawing-reader.md`) marks tags, rooms,
   openings and fixed lines, and copies printed numbers word for word. `tools/frames.py` does every
   count, area, size, check, cut and price. The model never does a sum.
2. **Symbols first.** Nothing is counted until the legend and schedule have been copied and the person
   has seen the symbols sheet.
3. **Tile by tile.** Plans are cut into overlapping tiles. Each tile owns only its core box, so
   nothing is counted twice.
4. **A blind second check.** An optional checker (`agents/drawing-checker.md`) sees the plans and the
   mark-up, but never the reader's notes, and lists what is missing or wrong.
5. **Draw first, then ask.** What nobody gave is assumed and listed. Questions come at the end with a
   suggested answer, and the person answers by number.
6. **Fixed lines first.** In a design, the head line and the openings the builder drew are fixed, and
   the rules work back from them: type by use, height from the head line, width from the drawing or
   from the room's light need, then the range, then the checks.
7. **Claude never signs off.** Every sheet carries a "checked by" line for a person.

## Change it for your business

- `data/rules.yaml`: your range (types, sizes, how the drawing's codes map to them), wind class to
  series, NCC and AS 1288 triggers, design rules (sill by use, type by use), and cut rules (profiles,
  deductions, stock length, kerf).
- `data/prices.yaml`: your prices and margin.

The checks are simplified from the NCC Housing Provisions, AS 2047, AS 4055, AS 1288 and AS 3959.
Check them against the current editions before relying on them.

## Repo

| Path | What |
|---|---|
| `skills/frames/SKILL.md` | the one skill: the flow and every message the person sees |
| `agents/` | the drawing reader and the blind checker |
| `tools/frames.py` | every command; each prints one JSON object |
| `data/` | the demo company's rules and prices |
| `references/file-shapes.md` | what the reader writes |
| `examples/telopea/` | the worked example's reads and replay script |
