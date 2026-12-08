# The welcome card (PNG)

Step 5. A **landscape** picture, **2400 × 1500 px (16:10, the shape of a laptop screen)**, the
member attaches to their intro post, so everyone can see at a glance who they are, how their
business runs and where it hurts. Wide on purpose (Adam, 6 Dec 2026): a picture is shrunk to fit the
screen, and the old tall card shrank to a quarter size, so people had to zoom in. At 16:10 it shows
at about 60% on a laptop and every line reads. A card with a lot in it grows a little taller; never
shrink the text to make it fit.

The layout, on one grid: the Blue Collar AI bar with the community address; **row 1** "HEY, I'M
<NAME>" with their logo, the business, trade, area, role and what they do (left, 760 px) beside **how
a job runs**, the steps in two rows of up to four (right); **row 2** on the same split: **biggest
bottlenecks** under the name, led by the hours total as one big number, then **what I'm here for**
with the first thing to automate and ask me about below it in a blue-edged box, then **still done by
hand** and **tools**. Panels with nothing in them are left out and the others share the width. Drawn by `scripts/welcome_card.py` from a `card.json` you write. Only Pillow is needed,
which Claude's code execution already has; the fonts (Barlow Condensed and Space Grotesk) and the Blue Collar AI mark ship in `assets/`. The card uses the navy-tile mark (`blue-collar-ai-mark-navy.png`), the design system's default on light backgrounds.

**The look is the Blue Collar AI brand, light** (Adam, 5 Dec 2026: light and really readable): a
soft grey page `#F5F6F8`, white panels, navy `#0A1424` text. Barlow Condensed only for capitals: the
"HEY, I'M <NAME>" headline and the big numbers. Everything in sentence case is Space Grotesk, body
`#2E3A4D`. Collar Blue `#1A5CF0` is the one blue: labels, numbers, the role tag, the "Slow step" tags,
the thin bar along the top (5.5:1 on white). Square-cornered tags and chips, as the design system's
Chip says, never pills.

**Sizes** (checked by an independent design review, 6 Dec 2026, against the Blue Collar AI design
system): on a laptop the card shows at about 60%, so nothing a member reads is under 26 px on the
canvas (about 16 px on screen), labels 24 to 25 px. Slow steps get one "Slow step" tag, not a blue box,
so the eye goes to the name, the trade and the hours first. Every text colour meets WCAG AA (4.5:1).
**No yellow, no lime, never red.** Don't restyle it; the script owns the look.

## 1. Write card.json

Everything comes from the **confirmed** summary and the Q16 choices. Leave a field out rather than
guess; the script skips any section with nothing in it.

| Field | What goes in it | Limit |
|---|---|---|
| `name` | Name to show (Q16, first name by default) | Required |
| `business` | Business name, unless they hid it. Role track: left out unless they chose to name the company | Optional |
| `trade` | Trade in a few words | ~45 characters |
| `area` | Region, never a street | Optional |
| `team` | e.g. "Me + 3 techs + office 2 days a week" | Optional |
| `role` | Their track in their words, e.g. "Tradie automating my own business"; role track: role and kind of company, "Estimator at a commercial builder" | ~45 characters |
| `what_i_do` | One or two sentences | 3 lines on the card |
| `goals` | Their three 90-day goals (Q6), short | 3 items, ~60 characters each |
| `steps_title` | "How a job runs at [Business]"; builder track: "How I work with clients"; role track: "How estimating runs on my desk" (their part only, no Before me or After me) | |
| `steps` | 3 to 8 items: `step`, `who`, `tool`, and `pain` (a few words) on the bottleneck steps only. Any step with `pain` gets a "Slow step" tag | `step` ~28 characters |
| `bottlenecks` | Top three (Q12): `what`, `hours` (number a week, or leave out), `why` (one line) | 3 items |
| `hours_lost_total` | Sum of the hours they gave on bottleneck steps, only if they gave hours and Q16 row 4 is shown | Optional |
| `manual` | Jobs still done by hand (Q11), short labels | 6 chips |
| `tools` | Their tools (Q9) | 8 chips |
| `automate_first` | Q14, in their words | 3 lines |
| `ask_me_about` | Q15, in their words | 3 lines |
| `joined` | "Intro done · <Month YYYY>" (shown top right) | |
| `logo` | Path to their logo file (PNG, JPG or WEBP), from 1a. Shown only with `business` | Optional |

### 1a. Their logo (optional)

Only when the business name is shown and Q16 row 6 isn't "hide".

1. If you found a logo on their website, download it with code execution into the working folder
   (`logo.png` or whatever it is). Take the clearest one: the header logo first, then the share
   picture, then the site icon. An SVG needs turning into a PNG first (`cairosvg` if it's there).
2. If the download fails, the site blocks it, or there is no website: "Got your logo handy? Drop the
   file in here and I'll put it on your card. Or say skip." Use the file they send.
3. Check it's actually their logo before using it (not a supplier's badge, a stock photo or an award
   sticker). Not sure? Show it: "Is this your logo? (1 Yes · 2 No, skip it)".
4. **Never draw, trace, recreate or "tidy up" a logo**, and never use another company's. No logo is
   fine: leave `logo` out and the card simply doesn't have one.

The script puts it in a white tile beside "HEY, I'M <NAME>", trims empty edges, keeps its shape, and
skips a file it can't open.

Never on the card (rule 3): phone, email, street address, prices, rates, margins, revenue,
customer or staff names, anything they marked private, or Q13 ("what stays my call").

## 2. Draw it

```bash
python3 scripts/welcome_card.py card.json welcome-card-<slug>.png
```

`<slug>` is the business name (or their name, if the business is hidden) in lowercase with
hyphens. Run the script from the skill's folder or pass its full path. If the script file isn't
reachable, copy it from this skill into the working folder first; don't rewrite it from memory.

## 3. Check it with them

Show the picture, then one table:

| # | Check your card |
|:-:|---|
| 1 | Name, business, logo and what you do |
| 2 | Your three goals |
| 3 | Your steps and which ones are slow |
| 4 | Bottlenecks and hours |
| 5 | Anything to hide or reword |

"Reply 'all good', or the number and what to change." Edit `card.json`, redraw, show it again.
Words too long for a box get shortened with them, never cut silently (the script adds "…" as a
last resort).

## 4. If code execution is off

Ask them to turn on **Settings → Capabilities → Code execution and file creation** and say "try
again". If they can't, publish the card as a self-contained HTML artifact with the same sections,
layout and colours (`#F5F6F8` page, white panels, navy `#0A1424` text, blue `#1A5CF0` labels and
"Slow step" tags, Barlow Condensed headline, Space Grotesk body, both from Google Fonts), 1200 × 750 px
(landscape, same rows as above), the logo embedded as a data URL if they have one, and ask them to
screenshot it.

## 5. Worked example

`card.json` for _Coolabah Air_ (made up, every figure invented):

```json
{
  "name": "Sam",
  "business": "Coolabah Air",
  "trade": "Air conditioning installs and servicing",
  "area": "Western Sydney",
  "team": "Me + 3 techs + office 2 days a week",
  "role": "Tradie automating my own business",
  "what_i_do": "Split systems and ducted for homes, plus service contracts for a few small offices and cafes. 12 years on the tools.",
  "goals": [
    "Get quotes out the same day, not at 10pm",
    "Stop typing the same job into three places",
    "Maybe build this for other air con guys later"
  ],
  "steps_title": "How a job runs at Coolabah Air",
  "steps": [
    {"step": "Enquiry comes in", "who": "Me", "tool": "Phone, website", "pain": "Missed calls on the tools"},
    {"step": "Site visit and quote", "who": "Me", "tool": "Notepad, Excel", "pain": "Written up at night"},
    {"step": "Yes and deposit", "who": "Customer", "tool": "Text, Xero"},
    {"step": "Order the unit", "who": "Office", "tool": "Supplier portal"},
    {"step": "Book the install", "who": "Office", "tool": "ServiceM8"},
    {"step": "Install and commission", "who": "Techs", "tool": "ServiceM8 app", "pain": "Photos and certs re-typed"},
    {"step": "Invoice and chase", "who": "Office", "tool": "Xero", "pain": "Chasing slips"},
    {"step": "Yearly service reminder", "who": "Office", "tool": "Spreadsheet", "pain": "Often never sent"}
  ],
  "bottlenecks": [
    {"what": "Writing quotes up at night", "hours": 6, "why": "Site notes to Excel to PDF, every quote"},
    {"what": "Job paperwork after the install", "hours": 4, "why": "Photos, compliance certs and the refrigerant log typed again"},
    {"what": "Service reminders and chasing invoices", "hours": 3, "why": "Done when the office has time, so mostly not"}
  ],
  "hours_lost_total": 13,
  "manual": ["Quote write-ups", "Re-keying into ServiceM8", "Compliance certs", "Refrigerant log", "Service reminders", "Invoice chasing"],
  "tools": ["ServiceM8", "Xero", "Excel", "Gmail", "Supplier portal", "Claude Pro"],
  "automate_first": "Turn my site notes and photos into a quote I can send from the ute",
  "ask_me_about": "Ducted vs split for old fibro houses, and running a small service team",
  "joined": "Intro done · October 2026"
}
```
