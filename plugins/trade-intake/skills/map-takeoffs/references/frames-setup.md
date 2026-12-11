# The frames setup: your own Harbourline-style frames skill

For a business that makes **windows and doors** (aluminium, timber or uPVC frames). It replaces steps 3
to 15 of the takeoff questions. At the end the person has their own frames skill, the same one Harbourline
Frames runs in the Module 2 video, built from **their** products, cut list, prices, pictures, rules and
checklist, and tested on their own past jobs. Then come back to step 16 (sending the file to Adam).

It follows the Module 2 lessons one for one, so a member can do a lesson, stop, and pick up later:

| Round | Lesson | What you collect | Where it goes |
|---|---|---|---|
| F1 | 4 Start the setup questions | business, logo, quote terms, the jobs they quote most | `setup.yaml` › business |
| F2 | 5 Your product range | every product, its sizes, what opens, the drawing codes, colours | Product range.xlsx |
| F3 | 6 Your cut list | the last issued-for-construction cut list, worked backwards | Cut list.xlsx |
| F4 | 7 Prices, suppliers and margin | price list or costing sheet | Price list.xlsx |
| F5 | 8 Pictures and drawing symbols | a photo of each product, the logo | Pictures folder, Products › Picture |
| F6 | 9 Rules and standards | wind classes and series, rooms, head lines, the NCC and AS figures | Product range.xlsx, `setup.yaml` › standards |
| F7 | 10 Checklist and RFI | what they need before a design, how an RFI goes out | `setup.yaml` › checklist, rfi |
| F8 | 11 Example jobs | two past jobs and a revision, with what they quoted | Jobs folder, `setup.yaml` › tests |
| F9 | 12 Build it, test it | nothing new: check, build, install, run on the jobs | Your skill folder |

## Before you start: where this runs

The setup makes files and runs a script, so it needs **Claude Code** (the desktop app's Code tab, or the
terminal) or **Cowork with a folder**, on a computer. On a phone, or a chat with no folder, say:

```markdown
**This setup needs a computer.** It builds files in a folder and runs your skill on real drawings, so it has to happen in Claude Code (or Cowork with a folder open), not on your phone. Open Claude on your computer, make a folder called **Frames setup**, open it, and type `/map-takeoffs` again. I'll pick up from there.
```

The script is `scripts/frames_setup.py` in this skill's folder. Run it with
`uv run --with openpyxl --with pyyaml python <this skill's folder>/scripts/frames_setup.py <command> <setup folder>`.
Every command prints one JSON object. Check `uv --version` once. If uv is missing: "One thing to install
first: open the Terminal and paste `brew install uv` (no Homebrew? the uv website has a one-line
installer). Say **done** when it's in." Don't install it for them.

**The setup folder** is the folder they opened (or `Frames setup` inside it). If it already holds
`setup.yaml`, they're **picking up where they left off**: read `setup.yaml` › `done`, run `check`, say in
two lines what's finished and what's next, and carry on from that round. Never start again over their work.

## The rules for this track

Everything in "How to talk" still holds: short messages, one question at a time, multiple choice with
"(most people)", a suggested answer, voice is fine, Australian English, ex GST said every time.
Example answers come from **Harbourline Frames**, the made-up company in the video (_in italics_).

1. **Files first, questions second.** Every round starts by asking for what they already have (a
   catalogue, a cut list, a price list). Fill the workbook from it, then ask only what the files didn't
   answer.
2. **The workbooks are the record.** Write every answer into the setup pack with code (openpyxl), never
   by hand into the engine's own files. `build` turns the workbooks into the skill. The yellow rows are
   Harbourline's example: replace them, and delete the rows they don't need.
3. **Read every rule back** in one line and fix it on the spot: _"So the head is cut at the frame
   width, nothing off. Right?"_
4. **Work numbers out with code.** Deductions, shares and prices come from their files by calculation
   (run Python), shown in one line each. Never do the sum in your head, never invent a number. What
   nobody knows goes on the parking list with who can answer.
5. **After each round:** tick it off in `setup.yaml` › `done` (business, range, cut, prices, pictures,
   rules, checklist, jobs, built), run `check`, and say one line: "**Lesson 5 done. Next: your cut list.
   Keep going, or stop here and finish later?**"
6. **Question budget:** about 30 questions for the whole setup, hard cap 45 (follow-ups included). Their
   files answer most. Building, checking and testing don't count.
7. Same privacy rules as the file for Adam: no customer, builder or architect details anywhere; supplier
   names only with their okay (ask once, in F3 or F4); never a password or login.
8. **Their setup is their IP.** The workbooks, cut list, prices, photos and jobs stay in their setup
   folder. Never suggest posting any of it in the community, and never put a price, margin or cut rule
   in anything meant to be shared. What they post is the **calculator card** only (apgsoftware.com/takeoffs):
   the Before card at the start, the After card on Day 14.

## F1. Lesson 4: the setup questions and your setup pack

**Lesson 4 of 12: your setup pack.** Run `pack <setup folder>`. Say what it made, in three lines: Product
range, Cut list and Price list workbooks with Harbourline's example rows in yellow, `setup.yaml`, and the
Pictures and Jobs folders. "Each lesson fills one of them."

Then ask, one at a time (skip what their website or files already showed):
1. **Business name as it goes on a quote**, phone, email, address and ABN. _(Harbourline Frames, 02 9000 0000, quotes@harbourline.example, Unit 4, 12 Example Road, Sydney NSW)_
2. **Your logo**: drop it in (PNG or SVG). Save it to `Pictures/logo.png`.
3. **Your quote terms**: how many days a quote is valid, the deposit, and anything you always include or
   leave out. Offer the standard lines (from Harbourline's quote) as the suggested answer. _(30 days, 30% deposit; installation by others)_
4. **The jobs you quote most**: supplied designs you take off, builder drawings you design from, or both.
   This sets which example jobs F8 asks for.

If they haven't posted their **Before card** yet, say it once, in two lines: "Before we start: put
your numbers into **apgsoftware.com/takeoffs**, download the Before card and comment with it on the
Before and after thread. Just the card, nothing from your setup." Then carry on; don't wait for it.

Write `business` in `setup.yaml` (name, tagline, abn, phone, email, address, logo, valid_days,
deposit_pct; included, excluded or terms only if they gave their own lines). Pick a 2 to 4 letter
`layer_prefix` from their initials and say it: "Your CAD layers will start **CW-**. Fine?"

## F2. Lesson 5: your product range

Ask for **a brochure, catalogue, price list or website page** that lists what they make. Fill the
**Products** tab: one row per product, a product key (lowercase with underscores: `sliding_door`), the
name they use, the drawing code, window or door, the size range, lights across and how many open, the
share that opens and the glass share. Then:

- **Size limits** the files didn't give: "What's the widest **sliding window** you make, and the tallest?"
- **What opens**: "On a **casement pair over fixed**, both top sashes open?"
- **Shares**: work out the glass share from a real frame on their cut list or shop drawing (glass area ÷
  frame area), with code. Opening share: from the sash area. Read each back as a percentage.
- **Drawing codes** (Drawing codes tab): "When a builder's schedule says **CW CW over FG**, which of yours
  is that?" Longer codes first. Use the codes on their example jobs' schedules (F8) if they have them.
- **Colours** they offer.

Show the range back as a short list, one line per product (name, code, widths, heights, what opens),
and ask "**Anything missing or wrong?**"

## F3. Lesson 6: your cut list (start at the end)

"**The most important upload in the whole setup.** Your cut list from a job that went to the factory
holds every material you order. Working backwards from it shows exactly how each frame is made."

Ask for **the cut list from a recent issued-for-construction job** (Excel best, a PDF from their software
fine), and the **shop drawings** for the same job if they have them. Then, with code:

1. For each frame on it, line up the frame's width and height with every part cut for it.
2. For each part, find the rule: cut off the **W** or **H** (or the sash width or height), **less** how many
   mm, **how many** per frame, which **profile code**. The same part on frames of different sizes must
   give the same deduction; if it doesn't, ask.
3. Settings: the stock length, saw cut, and the sash and glass deductions (from the sash and glass sizes
   on the cut list).
4. Parts only some products have (a sliding door's track): rows for that product key alone.

Fill the **Parts** and **Settings** tabs. Read each part back: _"Jamb: profile HF-FR-03, cut at the frame
height, nothing off, two per frame. Right?"_ Ask who supplies each profile (Supplier column) if supplier
names are okay. A part type the engine can't hold (a coupled frame, a bay window) goes on the parking
list for Adam.

**No cut list in a file?** Fill the template by hand with them for three products, one row per part.

## F4. Lesson 7: prices, suppliers and margin

Ask for **their price list or costing sheet**. The skill prices every frame the same way, so say it once:

"Each frame is priced as: **a base price** for the product, plus **glass** by the square metre, plus
**profile** by the metre, plus **labour** per frame, plus any **extras**, then your **margin** on top.
All ex GST."

Fill the **Frames**, **Glass**, **Extras** and **Other** tabs from their files. Ask only what's missing:
the margin (one figure, %), labour per frame, the profile price per metre. If their costing works
differently (by the m², or a price per window size), work out the base prices from a past job with code
so a typical frame lands where they'd price it, say so, and check it in F9. Every glass on the job sheet
needs a price, and there must be a **Clear** row.

## F5. Lesson 8: product pictures and drawing symbols

"**One photo of each product**, straight on, plain background if you can. They go on the drawings, the
quote and the 3D render." They drop the photos in the **Pictures** folder (or into the chat; save them
there). Put each file name in the Products tab's **Picture** column. A product with no photo yet keeps
Harbourline's line drawing of that type if there is one, and `check` lists it.

**Symbols**: their drawing codes are already on the Drawing codes tab (F2). If they have their own
legend sheet or AutoCAD blocks, look at them and add any code that's missing.

The 3D render is optional and needs Blender (free, blender.org).

## F6. Lesson 9: the standards and your own rules

1. **Wind classes** (Wind classes and Series tabs): "Which of your frame series does each wind class
   need, and the biggest frame it's tested to?" _(N2: HF-50 Residential up to 5 m²; N3: HF-75 Heavy)_
2. **Rooms** (Rooms tab): the sill height and the products to try, in order, for each kind of room.
   _(Kitchen bench: sill 1050, an awning; upstairs bedroom: sill 600, casement over fixed)_
3. **Head lines and doors** (Settings tab): the head heights they usually work to, and the door frame
   height when the drawings show none. _(2100, 2250, 2400; doors 2290)_
4. **The NCC and AS figures**: read back the ones the skill checks, one line each, and ask "**Same for
   you?**": daylight glazing at least 10% of the floor area; openable at least 5%; fall protection when
   the floor is 2 m or more above the ground (opening at least 1.7 m up, or restricted to 125 mm);
   Grade A safety glass in doors, side panels, glass under 500 mm and wet areas. Only what they change
   goes in `setup.yaml` › standards.
5. **Their own rules**: "Anything you always or never do?" A size or room rule goes into the Products
   or Rooms tab. Anything else goes on the parking list for Adam.

## F7. Lesson 10: your checklist and RFI

Show the job sheet's three parts in a short list (site ratings: wind class, BAL, energy values; what the
customer prefers: material, colour, glass, flyscreens; anything they asked for), then:

1. "**What else do you need before you design a job?**" Each becomes a `checklist.extra_questions` entry
   (a short key and the question). _(Timber reveals included? Who's installing?)_
2. The **materials** and **glass** options they offer (every glass needs a price in F4).
3. **Flyscreens and security screens**: on by default or not.
4. **The RFI**: who it comes from (role, not a name), how it's signed off, and how many days the builder
   gets to reply. If they have an RFI they've sent before, read it and keep their wording for the
   sign-off. Claude only ever drafts an RFI; a person sends it.

## F8. Lesson 11: two past jobs and a revision

"These become **the tests your skill has to pass**." Ask for, each into its own folder in **Jobs**:

- **Job 1**: a job where the customer sent a design (plans with a window schedule). The drawings as they
  came, plus the quote or cut list they sent back.
- **Job 2**: a job where they designed from builder drawings. Same: drawings plus what they quoted.
- **Job 1 revision** (or any revision): the change request and the revised quote.

Only one kind of job (F1 Q4)? Two of that kind is fine. Record each in `setup.yaml` › tests: `job`,
`kind` (takeoff or design or revision), `folder`, and `quoted_ex_gst` (read off their quote, ex GST).
Read the schedules on Job 1: any code not on the Drawing codes tab gets added now.

## F9. Lesson 12: build it, test it, add it to Claude

1. Run `check`. Each error says the file, tab and row. Fix them one at a time with the person, plainly:
   "**Your Price list has no price for the louvre.** What does a louvre cost you, ex GST?" Warnings
   (a missing photo, a room with no products) are said once and can wait.
2. Run `build`. It makes `Your skill/<name>-frames` and a zip beside it.
3. **Install it.** In Claude Code they type the two `install` lines the build printed, then restart
   Claude Code. (Cowork: Customize → Plugins → Add marketplace with the folder.)
4. **Show the product toolkit**: in their new skill, `uv run python tools/frames.py products` from its
   folder. "**This is every product your skill designs with.** Look right?"
5. **Run it on Job 1** with their new command (`/<name>-frames:frames`), as in the video, and put the
   total next to what they quoted: "**Your skill: $X ex GST. You quoted: $Y.**" A difference: find the
   cause in the cut list workbook's Total cost tab (a base price, a deduction, a margin), fix that
   workbook, `build` again, and rerun. Ask how close is close enough; it never has to match to the dollar.
6. Then Job 2 and the revision, the same way. Note each result under `tests` (`skill_ex_gst`, `matched`).

Tick `built` in `setup.yaml` › `done`. Then say:

```markdown
**Your frames skill is built.** Type `/<name>-frames:frames` with a job's drawings, the same way as in the video. Change a price or a product any time: edit the workbook and type `/map-takeoffs` in this folder again; I'll rebuild it.

**On Day 14:** open **apgsoftware.com/takeoffs?stage=after**, put in your new numbers and reply to your Before comment on the Before and after thread with the After card. Only the card goes in the community; your setup folder stays with you.
```

## The file for Adam (then step 16)

Write `map-takeoffs-<business-name>-<YYYY-MM-DD>.md` in the setup folder, short:

```markdown
---
intake: takeoff
track: frames
intake_version: 0.5.0
status: complete            # complete | incomplete (stopped after lesson N)
date: <today>
consent_to_send: not asked
sent_via: not sent
skill_exported: true        # the frames skill was built
skill_name: <name>-frames
business: <name>
products: <n> (<n> doors)
wind_classes: [N1, N2, N3]
supplier_names_ok: <true|false>
tests: [{job: Job 1, kind: takeoff, within_pct: <n>, matched: <yes|no>}]   # how close, never the dollars
open_items: <n>
questions_asked: <n>
---

# <Business>: frames setup

## The business
## The range (one line per product)
## How a frame is cut (which parts each product has, in words; no deductions)
## How a frame is priced (the method in words; no prices, rates or margin)
## Rules and standards (only what differs from the defaults)
## Checklist and RFI
## The tests (each job: how close the skill came, in %, and why any gap)
## Parking list (what nobody knew, and who can answer)
```

No customer, builder or architect details; suppliers by name only with their okay. No prices, rates,
margins, deductions or quote totals: those are their IP. The workbooks, the photos and the jobs stay
with them: the file says what they hold, never copies them. Then go to step 16.
