---
name: frames
description: >-
  Window and door frames from a set of building drawings, start to finish, for
  {{BUSINESS}}, using its own range, cut list and prices. One skill does all three
  jobs: a TAKEOFF when the customer sent a design (it reads the legend and the
  window and door schedule, finds every tag on the plans and circles it), a DESIGN
  when they did not (a checklist, then the builder's drawings as the common input,
  the fixed lines first, then the rules size and type every frame and check it
  against the NCC and Australian Standards), and REVISIONS of either. Every run
  ends with the same three outputs: a DXF for AutoCAD (DWG when a converter is
  installed), a shop drawing PDF, and a cut list workbook with the total cost and
  the supplier orders. Use when someone says "do a takeoff", "count the windows",
  "design the windows for this house", "quote these frames", "revise the
  frames", "cut list", "shop drawings", or attaches house plans and asks about
  windows or doors.
---

# Window and door frames: takeoff, design and revisions

> **Where to run:** every command runs from this repo's folder (`cd "${CLAUDE_PLUGIN_ROOT}"`, or the clone).
> Commands are `uv run python tools/frames.py <command> …` and each prints one JSON object. Call the
> job folder `JOB` below: `jobs/<job name>/` inside the repo unless the person names another.

**The eye reads, code measures.** The drawing reader marks what is on the drawing (a tag, a room, an
opening, a fixed line) and copies printed numbers exactly. `tools/frames.py` does every count, size,
area, check, cut and price from those marks and from `data/rules.yaml`. You never add up, measure,
round or price anything yourself, and you never state a number a command did not print.

**Claude never signs off.** Every drawing and sheet says a person checks it. You never send anything
to a customer or a supplier.

## How to talk

The person may never have run this. Everything they read must make sense at a glance.

- Send the messages in "What to say" as written. Fill in the `<…>` only.
- Every message: a bold step header, at most three short lines, a list or table for anything with
  more than two items, and **one ask, in bold, as the last line** (or "Nothing for you to do yet.").
- Never narrate ("Now I'll run…"). Work in silence between messages.
- Everyday words. Trade words are fine (head, sill, mullion, transom, awning, stacker). Never say
  JSON, tile, render, script, agent, model or pipeline. Say "the drawings", "the plans", "the schedule".
- Point at things by tag and page ("W6 on the upper floor plan"), never by coordinates.
- One command per call. Never chain commands with `&&` or `;`.
- **Every step is visual.** Each step's command has `--open`: use it, attach what it opens, and paste its
  ticked table. A step answered with text alone is wrong. Toolkit picture (1A), checklist picture and
  input check (2A), symbols sheet (2B), marked-up plans (3B), design check drawn into the elevations and the
  takeoff from the design circled on the plans (3A),
  shop drawings (5), the 3D render and side by side (6), the quote with its pictures (7).

## The flow

```
Enquiry with drawings ──► 1. Read the drawings ──► Design supplied? (a window and door schedule)
   YES: takeoff ──► 2B. Legend and schedule ──► 3B. Find every tag ──► 4B. Check and questions ─┐
   NO:  design  ──► 2A. Checklist            ──► 3A. Fixed lines     ──► 4A. Rules, checks, questions ─┤
                                                                                                       ▼
                                   5. Build revision <code>: DXF + shop drawing PDF + cut list (total cost, orders)
                                      ask: a 3D render, a quote, or both?
                                   6. (optional) The design in 3D: renders, side by side, opens in Blender
                                   7. (optional) Quote: 2D drawings only, or with the 3D renders
                                   8. Revisions: change, build the next revision, compare
```

| Step | Who reads | What code does |
|---|---|---|
| 1 | drawing reader, mode `sheets` | `start` draws every page; the person sees the overview |
| 2A | drawing reader, mode `inputs` | `inputs` checks the common input, draws what is missing, drafts the RFI |
| 2B | drawing reader, mode `key` | `key` checks the schedule copy and draws the symbols sheet |
| 3B | drawing reader, mode `tiles` (one tile at a time) | `tiles`, `merge`, `overlay`, `takeoff` |
| 4B (optional) | drawing checker (blind); reader mode `reread` | `merge`, `takeoff` again |
| 2A (first) | the person | `job-sheet`, then `checklist --open` shows the ticked checklist picture |
| 3A | drawing reader, modes `fixed` and `massing` | `design --open` sizes and checks every frame, draws them into the elevations, and circles them on the plans with the schedule (the takeoff from the design) |
| 4A | the person answers | `answer`, `design` again |
| 5 | | `build --rev <code> --open` opens the shop drawings; writes the DXF and the cut list with product pictures |
| 6 (optional) | drawing reader, mode `massing` | `render --rev <code> --open` builds the house and the design in 3D in Blender |
| 7 (optional) | | `quote --rev <code> [--with-3d] --open` the customer quote, with the 2D drawings or the 3D renders |
| 8 | | `compare <old> <new>` |

**Starting the reader and the checker.** Where you can start helper agents (Claude Code), start
`drawing-reader` and `drawing-checker` from this repo's `agents/` with the Agent tool. Give each the
job folder, its mode and the repo folder. Where you cannot (Cowork, a plain chat), do the reader's
job yourself, following `agents/drawing-reader.md` to the letter. The checker must not have seen the
read, so without agents the check in 4B is skipped. Say so in the closing message.

## What to say

**M1. First message, always.** If no drawings came with it:
```
**Window and door frames.** Here's how it works:
1. I read the drawings and tell you which page is which.
2. If the customer sent a window and door schedule, I do a takeoff. If not, I design the frames from the builder's drawings.
3. You get three files: the AutoCAD drawing, the shop drawings and the cut list with the total cost.
**Send me the drawings (a PDF of the plans, elevations and any schedule).**
```
If drawings came with it, send only the first line and "1. Reading the drawings now." and go on.

**Step 1. Read the drawings.** Run `start "<pdf>" --out JOB`. Start the reader, mode `sheets`. Then send
`read/overview.png` and:
```
**Step 1 of 7: the drawings**
| Page | What it is |
|---|---|
<one row per page from sheets.json>
<"There is a window and door schedule on page N, so I'll do a takeoff." or "There's no window and door schedule, so I'll design the frames.">
**Is that right? Say yes, or tell me what to change.**
```

### Avenue B: a design was supplied (takeoff)

**Step 2B. The legend and the schedule.** Reader mode `key`, then `key JOB`. If `status` is `fix`, start
the reader again in mode `key` with the problems, and once more at most. Send `read/symbols-sheet.png`:
```
**Step 2 of 7: how this drawing shows its windows and doors**
The tags look like this: <looks_like>. The schedule has <rows> windows and doors.
<the frame types in a short list: "W2, W3: casement pair" …, only where the schedule's own code was mapped>
**Does the schedule match what you see? Say yes, or tell me what's wrong.**
```

**Step 3B. Find every tag.** `tiles JOB`. Start the reader, mode `tiles`. Then `merge JOB`, `overlay JOB`, `takeoff JOB --open` (opens the marked-up plans).
```
**Step 3 of 7: every window and door found**
I found <tags_marked_on_plans> tags on the plans for <schedule_rows> rows in the schedule: <windows> windows and <doors> doors, <area_m2> m² of openings.
The marked-up plans are attached: blue circles are windows, orange are doors, light blue is a question.
**Do you want a second check by a fresh pair of eyes before the questions? (yes / no)**
```
Attach `result/takeoff - marked up.pdf`. If the person says yes: **Step 4B**. Start the checker with
round 1. For each finding, start the reader in mode `reread` on those tiles, then `merge`, `overlay`,
`takeoff`. At most two rounds. Say how many findings there were and what changed, in one line each.

**Questions (both avenues).** When a command prints `questions_table` with anything in it:
```
**Step 4 of 7: <n> questions**
| # | Question | My suggestion |
|---|---|---|
<rows>
**Answer by number (for example "1 yes, 3 split"), or say "all yes" to take my suggestions.**
```
The frames each question is about are amber on the marked-up PDF or the design check, so point to
them ("W11 is amber on the North elevation"). Record the answers with `answer JOB 1=<their words> 3=<…>`,
or `answer JOB all` only when they said "all yes". Then run `takeoff JOB --open` (or `design JOB --open`)
again so the person sees the frames turn green. Never take the suggestions yourself.

### Avenue A: no design supplied (design)

**Step 1A. What we make (the product toolkit).** Avenue A designs only with products in the range, so
start by showing them. Run `products JOB/products --open`: it draws every product with its drawing
symbol (lines meet at the hinge side, arrows slide), its size range, what opens and what it is cut
from, and writes `product library.dxf`, the block template every design is drawn with. Send its
`products_md` under "**What we make (the toolkit every design is drawn from)**". The range lives in
`data/rules.yaml` (`range.types`) and was worked back from the cut list: every cut list line belongs to
one of these products. If the customer has not said what they want, suggest from the toolkit by room
(`design.type_by_use`): that is a sales suggestion, not a blocker.

**Step 2A. The checklist and the common input check.** Always show the checklist back to the person
as a picture and a ticked table, never as a short bullet list of what is missing: they need to see
everything that was checked, not only the gaps.

1. `job-sheet JOB`, then fill `JOB/job.yaml` from the email (project, builder's name and email, wind
   class, BAL, energy, material, colour, glass, flyscreens, tier).
2. Run `checklist JOB --open`. It draws `result/checklist.png` (the four groups from the canvas: the
   job, drawings we need, site ratings, what the customer prefers) and opens it on screen. Paste its
   `checklist_md` exactly as printed, so every item shows ✅, ❌, ⚠️ or ⬜ (⬜ = checked on the drawings next):
```
**Step 2 of 7: the checklist before I design**
<checklist_md, exactly as printed>
**Missing:** <the ❌ items, one line> <if none: "Nothing missing from the email.">
**Tell me the missing details, or say "go" and I'll check the drawings now.**
```
3. On "go" (or their details, written into job.yaml first): start the reader, mode `inputs`, then run
   `inputs JOB --open`. It opens `result/input check.pdf` (page 1 the checklist, page 2 the drawing with
   the missing item boxed in red, page 3 where everything else was found) and drafts the RFI when
   something on the drawings is missing. Attach the input check PDF and the RFI PDF, and send:
```
**Step 2 of 7: the drawings checked against the checklist, and any RFIs drafted**
<checklist_md, exactly as printed: the drawing items now ticked or crossed>
**Missing on the drawings:** <item>, boxed in red on <page>. **My suggestion:** <suggestion, one line>.
**RFIs drafted:** <n> (attached, not sent): RFI-001 to <builder> about <item>. <if none: "None needed.">
**Use my suggestion so I can keep designing? (yes, or tell me the numbers)**
```
Nothing missing: send the same header with "**RFIs drafted:** none needed. Everything's here." and go on. On their answer: `answer JOB 1=<their words>`, then
`inputs JOB` again (it says `approved`), then Step 3A. Never send the RFI: the person does.

**Step 3A. The fixed lines.** Start the reader, mode `fixed`, and, if `read/massing.json` is missing, mode
`massing` too (where each elevation sits on the plans). Then run `design JOB --open`. It opens
`result/design check.pdf`: page 1 is every frame in a ticked table with the failed checks boxed in red,
then one page per elevation with each frame drawn into the builder's own drawing with its product
symbol, green when it passes, red when a check failed, amber for a question or a restrictor to confirm.
Never answer this step with text alone. Explain a failure so someone outside the trade gets it: what the
rule is for, the numbers, how short it is, and how to fix it (the `failed` lines already do this; never
shorten them to the rule's code). Attach the design check PDF, show the elevation picture(s) from
`elevation_pngs`, and paste `frames_md` exactly as printed. A design is a takeoff too: `design` also
opens `takeoff_from_design.pdf` (`result/takeoff from the design - marked up.pdf`): the window and door
schedule the design created, then the floor plans from above with every designed frame drawn on its wall
and circled with its tag. Attach it and show the `plan_pngs`. If `takeoff_from_design` says "not drawn",
start the reader in mode `massing` and run `design` again.
```
**Step 3 of 7: the frames, designed from the fixed lines**
Every head sits on <head_line> mm. <frames> frames on the <elevations> elevation(s), drawn into the builder's elevations (attached).
**The takeoff from the design:** every frame circled on the floor plans, with the schedule it created (attached). <each of not_on_plans, if any: "not on the plans yet: its elevation is unread">
<frames_md, exactly as printed>
**What failed and how to fix it:** <each line of `failed`, as printed: it says it in plain words> <if none: "Every check passed.">
**The checks every frame went through:**
| Check | What it means |
|---|---|
<checks_md, exactly as printed>
<"Assumed:" and the assumed list, one line each, if any>
**Have a look at the drawing, then the questions next.**
```
Then the questions, as above.

### Both avenues

**Step 5. Build the revision.** Ask for the revision code once if they have not given one: "**What do
you call this revision? (for example A, or P1)**". Never make one up: with none, use `DRAFT`. Run
`build JOB --rev <code> --open` (opens the shop drawings on screen). If `status` is `rev_exists`, ask for a new code (or `--again` only if they
say to redo it). Then send the files and:
```
**Step 5 of 7: revision <code> is ready**
- **AutoCAD drawing:** <dxf or dwg>
- **Shop drawings:** one page per frame, with its cut list and glass
- **Cut list:** <frames> frames, total <total_ex_gst> ex GST (<total_inc_gst> inc GST). Each product's picture is on the Products tab, and every schedule line links to it. Supplier orders are on their own tab.
<dwg_note, if set>
A person checks these before anything is ordered. Check measure on site first.
**Want a 3D render of the design, a quote, or both? (3D / quote / both / neither)**
```
Attach the files from `files` (the DXF or DWG, the shop drawings and the cut list).
Product pictures come from `data/product-images.csv`: a business swaps in its own photos there
(`product-images` renders demo pictures in Blender).
- **3D** or **both**: Step 6, then (for both) Step 7 with the 3D renders on the quote.
- **quote**: Step 7. Ask the 2D or 3D question there; if they want 3D on it, do Step 6 first.
- **neither**: Step 8 when they have a change.

**Step 6 (optional). The design in 3D.** First the building's shape: if `read/massing.json` is missing, start the
reader, mode `massing` (it reads the plans, elevations and section: each part of the building, its
height, its roof, where each elevation starts). Then run `render JOB --rev <code> --open`. Blender builds
that building (brick, cladding, roofs as drawn), puts every frame on the wall the drawings put it on, at
its designed size, type and colour, and renders three views plus a straight-on view of each elevation
the frames came from, laid over the builder's drawing at the same scale (`side_by_side`). It opens
`design.blend` in Blender to look around. A few minutes. If
`status` is `no_blender`, say "Blender isn't on this computer. It's free from blender.org: install it
and I'll run this again." Send:
```
**Step 6 of 7: the design in 3D**
<frames> frames in <colour>, on the house as the drawings show it: <building, as a short list>.
Checked against: <checked_against>. <note, if set> <each of unsure, if any>
The model is open in Blender to spin around.
**Want a quote with these renders on it, or anything to change?**
```
Show `3D render.png`, the side-by-side picture(s) and the corner render, and attach `design.blend`.
Point at the side by side: the frames line up with the builder's drawing. This is a picture of
the design for the customer, not a construction drawing.

**Step 7 (optional). The quote.** Ask once, unless they already said: "**On the quote, just the 2D
drawings, or the 3D renders as well?**" Then run `quote JOB --rev <code> --open`, adding `--with-3d`
for the renders (if Step 6 has not run for this revision, run it first). 2D puts the drawn elevation or
marked-up plan on the cover and the shop drawing inside; 3D puts the render on the cover, the corner
view and the side by side inside. Send:
```
**Step 7 of 7: the quote for revision <code>**
<total_inc_gst> inc GST, <pictures> pictures. Ready for the customer if you want to send it. A person sends it, never me.
**Anything to change? Tell me and I'll make the next revision.**
```
Attach the quote PDF. Its look is `data/quote-template.html` and its company details are
`quote_company` in `data/rules.yaml`.

**Step 8. Revisions.** A revision is any change after a build: the person's answer, a new job sheet
setting, a moved or resized opening, a new type for one frame, or new drawings from the customer.
- An answer or a setting: record it (`answer`, or edit `job.yaml`), run `takeoff` or `design` again.
- "Make W7 a casement over fixed", "W3 is 1800 wide": set `type`, `drawn_w_mm` or `sill_mm` on that
  opening in `read/design-read.json` (design), or that row in `read/schedule.json` (takeoff), copying
  the person's words in `quote`. Then run `design` or `takeoff` again.
- New drawings: start again at Step 1 in a new job folder, `JOB-rev<code>`.
Then `build JOB --rev <next code>` and `compare JOB <old> <new>`, and send:
```
**Revision <new> is ready**
What changed since <old>:
<the changes list>
**Anything else to change?**
```

## Rules that never bend

- **The eye reads, code measures.** No count, size, area, price or check comes from you.
- **Never invent** a wind class, a BAL, an energy value, a revision code or a printed size. What nobody
  gave is assumed by the command, listed, and asked.
- **The schedule's sizes are nominal.** Every output says check measure on site before ordering.
- **Never send** anything to a customer, a builder or a supplier from this skill. It writes files.
- **Only this business's own range, cut rules, prices and stock**, from `data/`. Never borrow a number
  from another company, a catalogue or memory. A product, price or rule that is missing is asked, not guessed.
- A person's correction is final.

## When something goes wrong

| The command says | What to do |
|---|---|
| `status: not_ready` | a step was skipped: do the step its `detail` names |
| `status: fix` (from `key`) | start the reader again in mode `key` with the problems |
| `tiles_not_read` (from `merge`) | start the reader on those tiles only |
| `rev_exists` | ask for a new revision code |
| `status: failed` | tell the person in one line that the step failed and what you will try; never paste the error |

## Commands

```
uv run python tools/frames.py start "<pdf>" --out JOB     # draw every page, overview picture
uv run python tools/frames.py crop JOB --page N --box X0 Y0 X1 Y1 [--dpi 400]   # a close look
uv run python tools/frames.py tiles JOB [--page N ...]   # cut the plan pages into tiles
uv run python tools/frames.py key JOB                    # check the schedule copy, symbols sheet
uv run python tools/frames.py merge JOB                  # join the tile reads
uv run python tools/frames.py overlay JOB                # draw the marks on the pages
uv run python tools/frames.py takeoff JOB --open         # count, match, questions, marked-up PDF opened
uv run python tools/frames.py job-sheet JOB              # the design checklist
uv run python tools/frames.py products JOB/products --open # the product toolkit: symbols, ranges, DXF block library
uv run python tools/frames.py checklist JOB --open        # step 2: the ticked checklist picture, opened on screen
uv run python tools/frames.py inputs JOB --open           # common input check: checklist PDF, what is missing, RFI draft
uv run python tools/frames.py design JOB --open          # size, type, check every frame; design check PDF and the takeoff from the design opened
uv run python tools/frames.py answer JOB 1=yes 2=split | all
uv run python tools/frames.py build JOB --rev A --open [--colour Black] [--again]   # DXF, shop drawings, cut list
uv run python tools/frames.py render JOB --rev A --open     # step 6 (optional): the design in 3D in Blender
uv run python tools/frames.py quote JOB --rev A [--with-3d] --open   # step 7 (optional): the quote, 2D or with the 3D renders
uv run python tools/frames.py product-images [--colour Black] # demo product pictures, rendered in Blender
uv run python tools/frames.py compare JOB A B
uv run python tools/frames.py status JOB
```

File shapes the reader writes are in `references/file-shapes.md`.
