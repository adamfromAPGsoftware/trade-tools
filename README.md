# Blue Collar AI trade tools

The plugins, lessons and module map for [Blue Collar AI](https://www.skool.com/blue-collar-ai).
The plugins install as the **trade-tools** marketplace.

Short question-and-answer setups for trade businesses. Each one asks how you do a job today, then
builds you your own Claude skill for that job, ready to add to Cowork. You also get one summary file
you can send to Adam if you'd like his help taking it further.

**New to Blue Collar AI? Start with /welcome.** About 15 minutes of quick questions about
you, your goals and how your business runs. You get a welcome card picture to post on the pinned
Stage 1 thread, your intro post words, and a starter pack. Posting the card finishes Stage 1.

Then map each part of your business, one module at a time. Each one maps how you do it today and
builds your first assistant from that map:

| Type this | Module | For |
|---|---|---|
| **/welcome** | Stage 1 | Your intro: who you are, how your business runs, your welcome card |
| **/map-leads** | 1 | Where your work comes from, and following it up |
| **/map-sales** | 2 | How enquiries come in and become jobs |
| **/map-quoting** | 3 | How you quote |
| **/map-takeoffs** | 4 | How you do takeoffs from drawings |
| **/map-purchasing** | 5 | How you order materials (purchase orders) |
| **/map-customer-service** | 6 | How customer messages and orders get handled |
| **/map-admin** | 7 | Bills, the pay run and chasing money |

Every map uses the same clickable page
and picture, from `plugins/trade-intake/shared/map/` (run `python3 tools/sync_map.py` after changing
it).

## Setup (once, about 5 minutes)

You need a paid Claude plan (Pro is enough). The free plan can't add these.

**On your phone**
1. Download the **Claude** app (App Store or Google Play).
2. Sign up with your email, then choose **Pro**.

**On your computer** (this one step needs a computer)
3. Go to **claude.ai** and log in with the same email.
4. Click **Customize**, then **Plugins**, then **Add**, then **Add marketplace**.
5. Paste this and click **Add**: `adamfromAPGsoftware/blue-collar-tools`
6. Find **trade-intake** in the list and click **Install**.

Done. It now works on your phone too.

## Do the questions (about 30 minutes)

1. Open Claude (phone or computer) and start a **new chat**.
2. Type the one Adam asked for, e.g. **/map-quoting**, and send it.
3. Drop in your last two examples (quotes, drawings, orders or enquiries), then answer the questions. Talk or type; rough is fine.
4. Claude draws your process out. Check it step by step and say what's wrong.
5. Claude builds **your own skill** (a .zip), tries it on one of your examples, and walks you through
   adding it: **Customize → Skills → Upload skill**, switch it on, then try it in **Cowork**.
6. You also get **one summary file**. If you want Adam's help taking it further, tap it, then
   **Share**, and send it to him.

That's it.

Using Claude Code instead? `/plugin marketplace add adamfromAPGsoftware/blue-collar-tools`, then
`/plugin install trade-intake@trade-tools`.

## What happens to my information?

The questions run in your own Claude account, and your skill stays in your account. Nothing is sent
to Adam or anyone else unless you share the file yourself. Never put passwords or bank details in the chat.

## What's in this repo

| Path | What it is |
|---|---|
| `plugins/trade-intake/` | The plugin members install: `/welcome` and the intakes |
| `course/` | One folder per module: the typical process, where the time goes, the intake, the skills and the course lessons. [Start here](course/README.md) |
| `course/modules.json` | The one source for `course/` and `course-map.json`. Edit this, then run `python3 tools/build_course.py` |
| `course-map.json` | What exists in Blue Collar AI: stages, modules, lessons (with Skool ids) and skills, so a skill can point a member to the right lesson |

The module process maps come from APG's audits of real businesses, anonymised. Hours are staff
estimates, not measurements.
