"""Frames engine: the code half of the takeoff, design and order skill (first built for the Harbourline Frames demo).

The rule the whole repo keeps: **the eye reads, code measures.** A person or a
drawing reader marks what is on the drawing (a tag, a room, a fixed line) and
copies printed numbers exactly. This file does every count, size, area, check,
cut and price, from those marks and from data/rules.yaml. It never guesses a
mark, and the model never does a sum.

Every command prints one JSON object. Run from the repo folder:
    uv run python tools/frames.py <command> ...
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
RULES = yaml.safe_load((ROOT / "data" / "rules.yaml").read_text())
PRICES = yaml.safe_load((ROOT / "data" / "prices.yaml").read_text())
# Who the business is: everything that names it comes from data/rules.yaml, never from the code.
CO = RULES.get("quote_company") or {}
COMPANY = RULES.get("company") or CO.get("name") or "Frames"   # e.g. "Harbourline Frames (demo)"
CO_NAME = CO.get("name") or COMPANY                               # e.g. "Harbourline Frames"
LP = RULES.get("layer_prefix", "HF")                              # CAD layer and block prefix

RENDER_DPI = 150          # page pictures the reader sees
TILE = 1400               # tile size in page pixels
OVERLAP = 220

# Colours (RGB 0-1) on every marked-up picture and PDF. Fixed: do not change.
COL = {
    "window": (0.12, 0.39, 0.85),   # blue
    "door": (0.90, 0.42, 0.10),     # orange
    "check": (0.20, 0.75, 0.85),    # light blue: needs a person
    "core": (0.85, 0.10, 0.70),     # magenta: tile core box
}


# ---------------------------------------------------------------- helpers
def out(obj):
    print(json.dumps(obj, indent=1, default=str))


def load(p, default=None):
    p = Path(p)
    if not p.exists():
        return default
    return json.loads(p.read_text())


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1))


def pdf_of(o: Path) -> Path:
    return Path(load(o / "read" / "pages.json")["pdf"])


def is_door(tag: str, type_text: str = "") -> bool:
    t = (type_text or "").lower()
    if "door" in t:
        return True
    return bool(re.match(r"^(D|SD|HD|GD|ED|FD|BD)\d", tag.upper()))


def range_type(type_text: str, tag: str, w: float | None) -> tuple[str | None, bool]:
    """Map the schedule's own words or codes to a range type (data/rules.yaml code_patterns).
    Returns (type, was_guessed). Nothing matched: a guess from the tag, and the person is asked."""
    t = type_text or ""
    for pat in RULES["range"]["code_patterns"]:
        if re.search(pat["match"], t, flags=re.I):
            rt = pat["type"]
            if rt == "sliding_door" and w and w > RULES["range"].get("sliding_door_max_panel_w", 10 ** 6) * 2 \
                    and "stacker_door" in RULES["range"]["types"]:
                return "stacker_door", False
            return rt, False
    if is_door(tag, t):
        guess = "stacker_door" if w and w >= 2700 else "sliding_door" if w and w >= 1500 else "hinged_door"
        return _in_range(guess, w), True
    return None, True


def _in_range(typ, w=None):
    """A guessed type the business does not make: its door (or window) whose widths take w, else its first."""
    types = RULES["range"]["types"]
    if typ in types:
        return typ
    fam = PRODUCT_INFO.get(typ, (typ, "?", "window"))[2]
    same = [k for k in types if PRODUCT_INFO.get(k)[2] == fam] or list(types)
    fit = [k for k in same if w and types[k]["min_w"] <= w <= types[k]["max_w"]]
    return (fit or same)[0]


def _wind(cls=None):
    """The series row for a wind class; an unknown class gets N2 if the business lists it, else its first."""
    ws = RULES["wind_series"]
    return ws.get(str(cls)) or ws.get("N2") or next(iter(ws.values()))


def snap(v: float) -> int:
    s = RULES["range"]["step_mm"]
    return int(math.ceil(v / s) * s)


# ---------------------------------------------------------------- start / crop / tiles
def cmd_start(a):
    import pymupdf
    o = Path(a.out)
    (o / "read" / "pages").mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(a.pdf)
    pages = []
    for i, pg in enumerate(doc, start=1):
        png = o / "read" / "pages" / f"p{i:02d}.png"
        pix = pg.get_pixmap(dpi=RENDER_DPI)
        pix.save(png)
        text = pg.get_text().strip()
        pages.append({"n": i, "png": str(png), "w_px": pix.width, "h_px": pix.height,
                      "w_pt": pg.rect.width, "h_pt": pg.rect.height,
                      "has_text": bool(text), "first_words": " ".join(text.split()[:12])})
    save(o / "read" / "pages.json", {"pdf": str(Path(a.pdf).resolve()), "dpi": RENDER_DPI, "pages": pages})
    # contact sheet of every page, numbered, for the first look
    from PIL import Image, ImageDraw
    thumbs = []
    for p in pages:
        im = Image.open(p["png"]).convert("RGB")
        im.thumbnail((600, 600))
        d = ImageDraw.Draw(im)
        d.rectangle([0, 0, 70, 34], fill=(20, 20, 20))
        d.text((8, 8), f"p{p['n']}", fill=(255, 255, 255))
        thumbs.append(im)
    cols = 4
    rows = math.ceil(len(thumbs) / cols)
    sheet = Image.new("RGB", (cols * 610, rows * 610), "white")
    for k, im in enumerate(thumbs):
        sheet.paste(im, ((k % cols) * 610 + 5, (k // cols) * 610 + 5))
    sheet.save(o / "read" / "overview.png")
    out({"status": "ok", "pages": len(pages), "overview": str(o / "read" / "overview.png"),
         "next": "read the overview and write read/sheets.json (which page is which)"})


def cmd_crop(a):
    import pymupdf
    o = Path(a.out)
    doc = pymupdf.open(pdf_of(o))
    pg = doc[a.page - 1]
    k = 72 / RENDER_DPI
    x0, y0, x1, y1 = a.box
    clip = pymupdf.Rect(x0 * k, y0 * k, x1 * k, y1 * k)
    pix = pg.get_pixmap(dpi=a.dpi, clip=clip)
    p = o / "read" / "crops" / f"p{a.page:02d}-{int(x0)}-{int(y0)}-{int(x1)}-{int(y1)}-{a.dpi}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    pix.save(p)
    out({"image": str(p)})


def cmd_tiles(a):
    from PIL import Image, ImageDraw
    o = Path(a.out)
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    sheets = load(o / "read" / "sheets.json", {})
    wanted = a.page or [s["page"] for s in sheets.get("sheets", []) if s.get("kind") in ("plan", "elevation")]
    tiles = []
    for n in wanted:
        p = pages[n]
        im = Image.open(p["png"]).convert("RGB")
        W, H = im.size
        nx = max(1, math.ceil((W - OVERLAP) / (TILE - OVERLAP)))
        ny = max(1, math.ceil((H - OVERLAP) / (TILE - OVERLAP)))
        sx = (W - TILE) / max(1, nx - 1) if nx > 1 else 0
        sy = (H - TILE) / max(1, ny - 1) if ny > 1 else 0
        for j in range(ny):
            for i in range(nx):
                x0 = int(i * sx) if nx > 1 else 0
                y0 = int(j * sy) if ny > 1 else 0
                x1, y1 = min(W, x0 + TILE), min(H, y0 + TILE)
                tid = f"p{n:02d}-{j}{i}"
                # core box: the share of the tile this tile owns (no double count)
                # the core boundary sits halfway across each overlap, so cores never overlap
                ox = lambda k: int(k * sx) if nx > 1 else 0
                oy = lambda k: int(k * sy) if ny > 1 else 0
                cx0 = 0 if i == 0 else (ox(i) + min(W, ox(i - 1) + TILE)) // 2
                cy0 = 0 if j == 0 else (oy(j) + min(H, oy(j - 1) + TILE)) // 2
                cx1 = W if i == nx - 1 else (ox(i + 1) + x1) // 2
                cy1 = H if j == ny - 1 else (oy(j + 1) + y1) // 2
                t = im.crop((x0, y0, x1, y1))
                d = ImageDraw.Draw(t)
                d.rectangle([cx0 - x0, cy0 - y0, cx1 - x0 - 1, cy1 - y0 - 1],
                            outline=tuple(int(c * 255) for c in COL["core"]), width=3)
                tp = o / "read" / "tiles" / f"{tid}.png"
                tp.parent.mkdir(parents=True, exist_ok=True)
                t.save(tp)
                tiles.append({"id": tid, "page": n, "png": str(tp), "origin": [x0, y0],
                              "core_page": [cx0, cy0, cx1, cy1]})
    save(o / "read" / "tiles.json", {"tiles": tiles})
    out({"status": "ok", "tiles": len(tiles), "pages": wanted})


# ---------------------------------------------------------------- the symbols (key) check
def cmd_key(a):
    """Check the reader's sheets.json and schedule.json, and draw the symbols sheet."""
    from PIL import Image, ImageDraw
    o = Path(a.out)
    sheets = load(o / "read" / "sheets.json")
    sched = load(o / "read" / "schedule.json")
    problems = []
    if not sheets:
        problems.append("sheets.json is missing: say which page is which")
    if not sched:
        problems.append("schedule.json is missing: copy the window and door schedule")
    if problems:
        out({"status": "not_ready", "problems": problems})
        return
    rows = sched.get("rows", [])
    seen = set()
    for r in rows:
        if r["tag"] in seen:
            problems.append(f"{r['tag']} is in the schedule twice")
        seen.add(r["tag"])
        if not r.get("w_mm") or not r.get("h_mm"):
            problems.append(f"{r['tag']} has no width or height copied")
        if not r.get("quote"):
            problems.append(f"{r['tag']} has no quote (the words it was copied from)")
    key = sched.get("tag_style") or {}
    if not key.get("example_box"):
        problems.append("tag_style.example_box is missing: box one clear tag on a plan")
    plans = [s["page"] for s in sheets["sheets"] if s.get("kind") == "plan"]
    if not plans:
        problems.append("no page is marked kind plan")
    # symbols sheet: the example tag, then the schedule as read
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    canvas = Image.new("RGB", (1600, 220 + 34 * (len(rows) + 2)), "white")
    d = ImageDraw.Draw(canvas)
    d.text((20, 16), "How this drawing shows a window or door (please check)", fill=(0, 0, 0))
    if key.get("example_box") and key.get("example_page") in pages:
        im = Image.open(pages[key["example_page"]]["png"]).convert("RGB")
        x0, y0, x1, y1 = key["example_box"]
        pad = 60
        c = im.crop((max(0, x0 - pad), max(0, y0 - pad), x1 + pad, y1 + pad))
        c.thumbnail((360, 160))
        canvas.paste(c, (20, 44))
        d.text((400, 60), f"Tag style: {key.get('looks_like', '')}", fill=(0, 0, 0))
        d.text((400, 90), f"Windows start: {', '.join(key.get('window_prefixes', []))}   "
                          f"Doors start: {', '.join(key.get('door_prefixes', []))}", fill=(0, 0, 0))
    y = 220
    d.text((20, y), "Tag     W x H (mm)       Type as written            Notes", fill=(0, 0, 0))
    for r in rows:
        y += 34
        rt, guessed = range_type(r.get("type_text", ""), r["tag"], r.get("w_mm"))
        d.text((20, y), f"{r['tag']:<7} {r.get('w_mm')} x {r.get('h_mm'):<10} {str(r.get('type_text',''))[:26]:<26} "
                        f"-> {rt or '?'}{' (guess)' if guessed else ''}   {str(r.get('notes',''))[:40]}", fill=(0, 0, 0))
    p = o / "read" / "symbols-sheet.png"
    canvas.save(p)
    out({"status": "ok" if not problems else "fix", "problems": problems, "rows": len(rows),
         "plan_pages": plans, "symbols_sheet": str(p)})


# ---------------------------------------------------------------- merge the tile reads
def cmd_merge(a):
    o = Path(a.out)
    tiles = {t["id"]: t for t in load(o / "read" / "tiles.json")["tiles"]}
    marks, unsure, missing = [], [], []
    for tid, t in tiles.items():
        r = load(o / "read" / "tile-reads" / f"{tid}.json")
        if r is None:
            missing.append(tid)
            continue
        cx0, cy0, cx1, cy1 = t["core_page"]
        for m in r.get("tags", []):
            x0, y0, x1, y1 = m["box"]
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            if cx0 <= cx < cx1 and cy0 <= cy < cy1:     # count only what the core box owns
                marks.append({**m, "page": t["page"], "tile": tid})
        for u in r.get("unsure", []):
            unsure.append({**u, "page": t["page"], "tile": tid})
    # two reads of the same tag within 40 px on one page are one mark
    kept = []
    for m in sorted(marks, key=lambda m: (m["page"], m["tag"])):
        cx, cy = (m["box"][0] + m["box"][2]) / 2, (m["box"][1] + m["box"][3]) / 2
        dup = next((k for k in kept if k["page"] == m["page"] and k["tag"] == m["tag"] and
                    abs((k["box"][0] + k["box"][2]) / 2 - cx) < 40 and abs((k["box"][1] + k["box"][3]) / 2 - cy) < 40), None)
        if not dup:
            kept.append(m)
    for i, m in enumerate(kept, start=1):
        m["n"] = i
    save(o / "read" / "marks.json", {"marks": kept, "unsure": unsure})
    out({"status": "ok" if not missing else "tiles_not_read", "marks": len(kept),
         "unsure": len(unsure), "tiles_not_read": missing})


def _draw_marks(o: Path, marks, unsure, sched_tags, suffix="overlay"):
    from PIL import Image, ImageDraw
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    outp = {}
    for n in sorted({m["page"] for m in marks} | {u["page"] for u in unsure}):
        im = Image.open(pages[n]["png"]).convert("RGB")
        d = ImageDraw.Draw(im)
        for m in [m for m in marks if m["page"] == n]:
            x0, y0, x1, y1 = m["box"]
            kind = "door" if is_door(m["tag"]) else "window"
            if m["tag"] not in sched_tags:
                kind = "check"
            c = tuple(int(v * 255) for v in COL[kind])
            r = max(x1 - x0, y1 - y0) / 2 + 14
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=c, width=5)
            d.rectangle([cx + r - 6, cy - r - 22, cx + r + 34, cy - r + 2], fill=c)
            d.text((cx + r, cy - r - 18), str(m["n"]), fill=(255, 255, 255))
        for u in [u for u in unsure if u["page"] == n]:
            c = tuple(int(v * 255) for v in COL["check"])
            d.rectangle(u["box"], outline=c, width=6)
        p = o / "read" / suffix / f"p{n:02d}.png"
        p.parent.mkdir(parents=True, exist_ok=True)
        im.save(p)
        outp[n] = str(p)
    # tile-sized overlays for the blind checker
    tl = load(o / "read" / "tiles.json", {"tiles": []})["tiles"]
    for t in tl:
        if t["page"] in outp:
            im = Image.open(outp[t["page"]])
            x0, y0 = t["origin"]
            im.crop((x0, y0, x0 + TILE, y0 + TILE)).save(o / "read" / suffix / f"{t['id']}.png")
    return outp


def cmd_overlay(a):
    o = Path(a.out)
    mk = load(o / "read" / "marks.json")
    tags = {r["tag"] for r in load(o / "read" / "schedule.json")["rows"]}
    pages = _draw_marks(o, mk["marks"], mk["unsure"], tags)
    out({"status": "ok", "overlays": pages})


# ---------------------------------------------------------------- the takeoff
def _takeoff_rows(o: Path):
    sched = load(o / "read" / "schedule.json")
    mk = load(o / "read" / "marks.json")
    ans = load(o / "answers.json", {"answers": {}})["answers"]
    marks = [m for m in mk["marks"] if ans.get(f"mark{m['n']}") != "not an opening"]
    rows, questions = [], []
    by_tag = {}
    for m in marks:
        by_tag.setdefault(m["tag"], []).append(m)
    sched_tags = {r["tag"] for r in sched["rows"]}
    qn = 0

    def ask(key, text, options, guess, where=None):
        nonlocal qn
        qn += 1
        questions.append({"n": qn, "key": key, "question": text, "options": options,
                          "guess": guess, "answer": ans.get(key), "where": where})

    for r in sched["rows"]:
        tag = r["tag"]
        found = by_tag.get(tag, [])
        printed_qty = r.get("qty")
        if printed_qty:
            qty = printed_qty
            if len(found) != printed_qty:
                a_ = ans.get(f"qty:{tag}")
                ask(f"qty:{tag}", f"The schedule says {printed_qty} of {tag}, the plans show {len(found)}. How many?",
                    [str(printed_qty), str(len(found))], str(printed_qty),
                    [{"page": m["page"], "n": m["n"]} for m in found])
                qty = int(a_) if a_ else printed_qty
        else:
            qty = len(found)
            if qty == 0:
                a_ = ans.get(f"qty:{tag}")
                ask(f"qty:{tag}", f"{tag} is in the schedule but I can't find it on the plans. How many are there?",
                    ["0, leave it out", "1"], "1")
                qty = int(a_.split(",")[0]) if a_ else 1
        rt, guessed = range_type(r.get("type_text", ""), tag, r.get("w_mm"))
        if guessed:
            a_ = ans.get(f"type:{tag}")
            ask(f"type:{tag}", f"What kind of frame is {tag} ({r.get('w_mm')} x {r.get('h_mm')})?",
                list(RULES["range"]["types"].keys())[:6], rt or "awning")
            rt = a_ or rt or "awning"
        w, h = r.get("w_mm"), r.get("h_mm")
        area = round(w * h / 1e6, 3) if w and h else None
        rows.append({"tag": tag, "kind": "door" if is_door(tag, r.get("type_text", "")) else "window",
                     "type": rt, "type_as_written": r.get("type_text", ""), "w_mm": w, "h_mm": h,
                     "qty": qty, "area_each_m2": area, "area_total_m2": round(area * qty, 3) if area else None,
                     "pages": sorted({m["page"] for m in found}), "marks": [m["n"] for m in found],
                     "notes": r.get("notes", ""), "source": r.get("quote", ""),
                     "sill_mm": r.get("sill_mm") or 0, "glass": _takeoff_glass(tag, r, rt)})
    for tag, ms in by_tag.items():
        if tag not in sched_tags:
            a_ = ans.get(f"extra:{tag}")
            ask(f"extra:{tag}", f"{tag} is on the plans but not in the schedule. What is it?",
                ["not an opening, ignore it", "an opening: give me its size"], "not an opening, ignore it",
                [{"page": m["page"], "n": m["n"]} for m in ms])
    for u in mk.get("unsure", []):
        ask(f"unsure:{u['tile']}:{u['box'][0]}", u["question"], u.get("options", ["yes", "no"]), u.get("guess"),
            [{"page": u["page"], "box": u["box"]}])
    return rows, questions, marks, sched


def _takeoff_glass(tag, r, rt):
    """AS 1288 for a supplied design: doors and low sills take Grade A. Wet areas are not on the
    schedule, so the schedule's own notes win and the person checks the rest."""
    if rt and rt.endswith("_door") or is_door(tag, r.get("type_text", "")):
        return RULES["glass"]["door_or_side_panel"]
    if r.get("sill_mm") is not None and (r.get("sill_mm") or 0) < RULES["glass"]["low_sill_mm"]:
        return RULES["glass"]["door_or_side_panel"]
    return None


def cmd_takeoff(a):
    o = Path(a.out)
    rows, questions, marks, sched = _takeoff_rows(o)
    tot = {
        "openings": sum(r["qty"] for r in rows),
        "windows": sum(r["qty"] for r in rows if r["kind"] == "window"),
        "doors": sum(r["qty"] for r in rows if r["kind"] == "door"),
        "schedule_rows": len(sched["rows"]),
        "tags_marked_on_plans": len(marks),
        "area_m2": round(sum(r["area_total_m2"] or 0 for r in rows), 2),
    }
    res = o / "result"
    res.mkdir(exist_ok=True)
    with open(res / "takeoff.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Tag", "Kind", "Frame type", "Type as written", "W mm", "H mm", "Qty", "Area each m2", "Area total m2", "Plan pages", "Mark numbers", "Notes", "Copied from"])
        for r in rows:
            w.writerow([r["tag"], r["kind"], r["type"], r["type_as_written"], r["w_mm"], r["h_mm"], r["qty"],
                        r["area_each_m2"], r["area_total_m2"], " ".join(map(str, r["pages"])),
                        " ".join(map(str, r["marks"])), r["notes"], r["source"]])
    save(res / "schedule.final.json", {"source": "takeoff", "rows": rows, "notes": sched.get("notes", [])})
    save(o / "questions.json", {"questions": questions})
    pdf = _marked_pdf(o, marks, load(o / "read" / "marks.json").get("unsure", []), {r["tag"] for r in sched["rows"]}, rows)
    open_q = [q for q in questions if not q["answer"]]
    out({"status": "ok", "totals": tot, "questions_open": len(open_q), "opened": _open_file(pdf) if getattr(a, "open", False) else False,
         "questions_table": [{"n": q["n"], "question": q["question"], "suggested": q["guess"]} for q in open_q],
         "files": {"marked_up_pdf": pdf, "takeoff_csv": str(res / "takeoff.csv")},
         "next": "build --rev <code> writes the DXF, shop drawings and cut list"})


def _marked_pdf(o: Path, marks, unsure, sched_tags, rows):
    """Copy the drawing and circle every tag on it, numbered, with a legend page."""
    import pymupdf
    doc = pymupdf.open(pdf_of(o))
    k = 72 / RENDER_DPI
    for m in marks:
        pg = doc[m["page"] - 1]
        x0, y0, x1, y1 = [v * k for v in m["box"]]
        kind = "check" if m["tag"] not in sched_tags else ("door" if is_door(m["tag"]) else "window")
        r = max(x1 - x0, y1 - y0) / 2 + 5
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        pg.draw_circle((cx, cy), r, color=COL[kind], width=1.6)
        pg.insert_text((cx + r + 1, cy - r), str(m["n"]), fontsize=7, color=COL[kind])
    for u in unsure:
        pg = doc[u["page"] - 1]
        pg.draw_rect(pymupdf.Rect(*[v * k for v in u["box"]]), color=COL["check"], width=1.6)
    # legend and totals page at the front
    lp = doc.new_page(0, width=842, height=595)
    lp.insert_text((40, 50), "Takeoff mark-up: every window and door circled and numbered", fontsize=16)
    lp.insert_text((40, 74), "Blue = window   Orange = door   Light blue = a question for a person", fontsize=10)
    y = 104
    lp.insert_text((40, y), "Tag      Type                 W x H (mm)       Qty    Marks", fontsize=9)
    for r in rows[:40]:
        y += 12
        lp.insert_text((40, y), f"{r['tag']:<8} {str(r['type']):<20} {r['w_mm']} x {r['h_mm']:<10} {r['qty']:<6} {' '.join(map(str, r['marks']))}", fontsize=8)
    lp.insert_text((40, 570), "Claude marks and measures. A person checks and signs off. Sizes are nominal: check measure on site before ordering.", fontsize=8)
    p = o / "result" / "takeoff - marked up.pdf"
    doc.save(p)
    return str(p)


def _xlsx(path, title, header, rows, totals=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = title
    ws.append(header)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F3A5F")
    for r in rows:
        ws.append(r)
    if totals:
        ws.append([])
        for k, v in totals.items():
            ws.append([k.replace("_", " "), v])
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = max(10, min(40, max(len(str(c.value or "")) for c in col) + 2))
    wb.save(path)


def cmd_answer(a):
    o = Path(a.out)
    qs = {q["n"]: q for q in load(o / "questions.json", {"questions": []})["questions"]}
    st = load(o / "answers.json", {"answers": {}})
    done = []
    for item in a.pairs:
        n, _, val = item.partition("=")
        if n == "all":
            for q in qs.values():
                if not q["answer"]:
                    st["answers"][q["key"]] = q["guess"]
                    done.append(q["n"])
            continue
        q = qs.get(int(n))
        if not q:
            out({"status": "not_understood", "detail": f"there is no question {n}"})
            return
        st["answers"][q["key"]] = (q["guess"] if q["key"] != "inputs:heights" else "yes") if (not val or val.lower() in YES) else val
        done.append(q["n"])
    save(o / "answers.json", st)
    out({"status": "ok", "answered": done, "next": "run takeoff (or design) again to apply them"})


# ---------------------------------------------------------------- design (no design supplied)
def _checklist_text(job, pdf):
    """The job sheet (job.yaml). Options and extra questions come from data/rules.yaml `checklist`."""
    ck = RULES.get("checklist") or {}
    mats = ck.get("materials") or ["Aluminium", "Thermally broken aluminium", "Timber", "uPVC"]
    cols = RULES.get("colours") or ["Black"]
    glz = ck.get("glass") or ["Clear", "Low-E", "Double glazed", "Laminated", "Toughened"]
    winds = " ".join(RULES.get("wind_series") or {}) or "N1 N2 N3 N4 N5 N6 C1 C2 C3 C4"
    L = [f"# Job sheet: what we need before we design ({CO_NAME})",
         "# Fill in what you know. Anything left blank is assumed, drawn, and asked at the end.",
         f"job: {job}",
         "project:             # the job name and address, as on the drawings",
         "builder:             # who sent it: name and email, for any RFI",
         f"drawings: {pdf}",
         "# 1. Site ratings, from the builder or designer (we never work these out)",
         f"wind_class:          # {winds} (AS 4055, tested to AS 2047)",
         "bal:                 # BAL-LOW, BAL-12.5, BAL-19, BAL-29, BAL-40, BAL-FZ (AS 3959)",
         "energy:              # U-value and SHGC from the NCC energy report, e.g. {u: 4.8, shgc: 0.5}",
         "# 2. What the customer prefers",
         f"material: {mats[0]}  # " + " | ".join(mats),
         f"colour: {cols[0]}        # " + " | ".join(cols),
         f"glass: {glz[0]}         # " + " | ".join(glz),
         f"flyscreens: {'true' if ck.get('flyscreens', True) else 'false'}",
         f"security_screens: {'true' if ck.get('security_screens', False) else 'false'}",
         "tier: standard       # standard | premium",
         "# 3. Anything the customer asked for, in their words",
         'notes: ""']
    extra = ck.get("extra_questions") or []
    if extra:
        L.append("# 4. Our own questions before we design")
        for q in extra:
            L.append(f"{q['key']}:   # {q['ask']}")
    return "\n".join(L) + "\n"


def cmd_job_sheet(a):
    p = Path(a.out) / "job.yaml"
    if p.exists() and not a.force:
        out({"status": "exists", "job_sheet": str(p)})
        return
    pdf = load(Path(a.out) / "read" / "pages.json", {}).get("pdf", "")
    p.write_text(_checklist_text(Path(a.out).name, pdf))
    out({"status": "ok", "job_sheet": str(p)})


# ---------------------------------------------------------------- the common input check (before designing)
YES = {"yes", "y", "ok", "okay", "approve", "approved", "go", "use it", "all yes"}
INPUT_ITEMS = [  # (key, what we need, where it comes from)
    ("plans", "Floor plans, to scale", "drawing"),
    ("elevations", "Elevations, every side", "drawing"),
    ("section", "Section with ceiling heights", "drawing"),
    ("site", "Site plan with north point", "drawing"),
    ("rooms", "Room names on the plans", "drawing"),
    ("heights", "Window and door head and sill heights", "drawing"),
    ("wind_class", "Wind class (AS 4055)", "job"),
    ("bal", "Bushfire attack level (AS 3959)", "job"),
    ("energy", "Energy report: U-value and SHGC", "job"),
    ("prefs", "Frame material, colour and glass", "job"),
]
GREEN, RED, AMBER, INK, MUTED = (22, 128, 61), (200, 30, 30), (200, 120, 0), (25, 30, 40), (100, 105, 115)


def _font(size, bold=False):
    from PIL import ImageFont
    for name in (["DejaVuSans-Bold.ttf", "Arial Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"] if bold
                 else ["DejaVuSans.ttf", "Arial.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf"]):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def _mark(d, x, y, state, s=34):
    """A tick box: green tick (found), red cross (missing), amber ! (to confirm)."""
    if state == "pending":
        d.rounded_rectangle([x, y, x + s, y + s], radius=6, outline=(170, 175, 185), width=3)
        return
    col = {"found": GREEN, "missing": RED, "confirm": AMBER}[state]
    d.rounded_rectangle([x, y, x + s, y + s], radius=6, fill=col)
    if state == "found":
        d.line([(x + 8, y + s // 2), (x + s // 2 - 2, y + s - 9), (x + s - 7, y + 8)], fill="white", width=5)
    elif state == "missing":
        d.line([(x + 9, y + 9), (x + s - 9, y + s - 9)], fill="white", width=5)
        d.line([(x + s - 9, y + 9), (x + 9, y + s - 9)], fill="white", width=5)
    else:
        d.text((x + s // 2, y + s // 2), "!", fill="white", font=_font(26, True), anchor="mm")


def _wrap(d, text, font, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _measure_heights(o: Path, m):
    """Code measures head and sill heights off an elevation at its printed scale, from the reader's floor lines."""
    k = _mm_per_px(o, m["page"])
    rows = []
    for op in m["openings"]:
        fy = m["floors"][op["level"]]
        head = round((fy - op["top"]) * k)
        sill = 0 if op.get("door") else round((fy - op["bottom"]) * k)
        rows.append({**op, "head_mm": head, "sill_mm": sill, "h_mm": head - sill})
    return rows, k


ICON = {"found": "✅", "missing": "❌", "confirm": "⚠️", "pending": "⬜"}
OPTS = {
    "wind_class": ["N1", "N2", "N3", "N4", "N5", "N6", "C1", "C2", "C3", "C4"],
    "bal": ["BAL-LOW", "BAL-12.5", "BAL-19", "BAL-29", "BAL-40", "BAL-FZ"],
    "material": ["Aluminium", "Thermally broken aluminium", "Timber", "uPVC"],
    "colour": [("Black", (29, 29, 27)), ("Monument", (50, 50, 51)), ("Woodland Grey", (107, 110, 107)),
               ("Surfmist", (219, 216, 207)), ("White", (255, 255, 255)), ("Silver", (185, 187, 189))],
    "glass": ["Clear", "Low-E", "Double glazed", "Laminated", "Toughened", "Obscure"],
    "tier": ["standard", "premium"],
}


def _checklist_groups(o: Path, job):
    """The checklist as four groups of (label, state, detail). Drawing items stay 'pending' until the reader checks them."""
    fin = load(o / "read" / "inputs.final.json", {})
    dr = {i["key"]: i for i in fin.get("items", [])}
    def has(k): return job.get(k) not in (None, "", [], {})
    builder = str(job.get("builder") or "")
    g_job = [("Project and address", "found" if has("project") else "missing", job.get("project") or "not given"),
             ("Builder's name", "found" if builder.split("(")[0].strip() else "missing", builder.split("(")[0].strip() or "not given"),
             ("Builder's email (for questions and RFIs)", "found" if "@" in builder else "missing",
              (re.findall(r"[\w.+-]+@[\w.-]+", builder) or ["not given"])[0]),
             ("Drawings received", "found" if (o / "read" / "pages.json").exists() else "missing",
              Path(load(o / "read" / "pages.json", {}).get("pdf", "") or "none").name)]
    g_draw = []
    for key, what, src in INPUT_ITEMS:
        if src != "drawing":
            continue
        i = dr.get(key)
        g_draw.append((what, i["state"] if i else "pending", (i["detail"][:110] if i else "checked against the drawings next")))
    g_site = [("Wind class (AS 4055)", "found" if has("wind_class") else "missing", job.get("wind_class") or "ask the builder, never assumed"),
              ("Bushfire attack level (AS 3959)", "found" if has("bal") else "missing", job.get("bal") or "ask the builder, never assumed"),
              ("Energy report: U-value and SHGC", "found" if has("energy") else "confirm",
               str(job.get("energy")) if has("energy") else "not supplied: does not stop the design")]
    # Preferences are never a blocker: if the customer has not said, Claude suggests (the salesperson can change it).
    sug = {"material": "Aluminium", "colour": "Monument", "glass": "Clear", "tier": "standard"}
    def pref(label, k):
        return (label, "found", job[k]) if has(k) else (label, "confirm", f"not given: I'll suggest {sug[k]} (sales can change it)")
    g_pref = [pref("Frame material", "material"), pref("Frame colour", "colour"), pref("Glass", "glass"),
              ("Flyscreens / security screens", "found" if "flyscreens" in job else "confirm",
               f"flyscreens {'yes' if job.get('flyscreens') else 'no'}, security screens {'yes' if job.get('security_screens') else 'no'}"
               if "flyscreens" in job else "not given: I'll suggest flyscreens on opening sashes"),
              pref("Range (tier)", "tier")]
    return [("1. The job", g_job), ("2. Drawings we need", g_draw), ("3. Site ratings (from the builder or designer)", g_site),
            ("4. What the customer prefers", g_pref)]


def _checklist_md(groups):
    lines = []
    for title, rows in groups:
        lines += [f"**{title}**", "| | Item | What I have |", "|---|---|---|"]
        lines += [f"| {ICON[st]} | {lab} | {str(det).replace('|', '/')} |" for lab, st, det in rows]
        lines.append("")
    return "\n".join(lines).strip()


def _open_file(path):
    import platform, subprocess
    cmd = {"Darwin": ["open"], "Windows": ["cmd", "/c", "start", ""]}.get(platform.system(), ["xdg-open"])
    try:
        subprocess.Popen(cmd + [str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True
    except OSError:
        return False


def _chips(d, x, y, opts, sel, maxw):
    f = _font(22, True)
    for o_ in opts:
        name, col = (o_ if isinstance(o_, tuple) else (o_, None))
        on = str(sel or "").lower() == name.lower()
        if col:
            if x + 140 > maxw:
                x, y = x0, y + 92
            d.ellipse([x + 38, y, x + 82, y + 44], fill=col, outline=(29, 78, 216) if on else (170, 170, 170), width=5 if on else 2)
            d.text((x + 60, y + 52), name, fill=INK if on else MUTED, font=_font(18, on), anchor="mt")
            x += 130
            continue
        w = int(d.textlength(name, font=f)) + 36
        if x + w > maxw:
            x, y = x0, y + 54
        d.rounded_rectangle([x, y, x + w, y + 42], radius=21, fill=(29, 78, 216) if on else "white",
                            outline=(29, 78, 216) if on else (205, 200, 192), width=2)
        d.text((x + 18, y + 8), name, fill="white" if on else INK, font=f)
        x += w + 10
    return y + (92 if opts and isinstance(opts[0], tuple) else 54)


def _checklist_png(o: Path, job, groups, name="checklist.png"):
    from PIL import Image, ImageDraw
    global x0
    W, H = 2480, 1754
    im = Image.new("RGB", (W, H), (250, 247, 242))
    d = ImageDraw.Draw(im)
    proj = job.get("project") or o.name
    d.text((90, 60), "The checklist before we design", fill=INK, font=_font(60, True))
    d.text((90, 140), f"{proj}. Green = I have it. Red = missing. Amber = to confirm. Grey = checked on the drawings next.",
           fill=MUTED, font=_font(28))
    allrows = [r for _, rows in groups for r in rows]
    n_ok = sum(r[1] == "found" for r in allrows); n_miss = sum(r[1] == "missing" for r in allrows)
    n_pend = sum(r[1] == "pending" for r in allrows)
    x = 90
    for chip in [c for c in [(f"{n_ok} of {len(allrows)} in hand", GREEN, (232, 245, 236)),
                             (f"{n_miss} missing", RED, (253, 232, 232)) if n_miss else None,
                             (f"{n_pend} to check on the drawings", MUTED, (236, 236, 240)) if n_pend else None] if c]:
        w = int(d.textlength(chip[0], font=_font(30, True))) + 50
        d.rounded_rectangle([x, 200, x + w, 262], radius=14, fill=chip[2])
        d.text((x + 25, 212), chip[0], fill=chip[1], font=_font(30, True))
        x += w + 20
    cards = [(90, 300, 1220, 950), (1260, 300, 2390, 950), (90, 980, 1220, 1690), (1260, 980, 2390, 1690)]
    order = [groups[0], groups[1], groups[2], groups[3]]
    for (cx0, cy0, cx1, cy1), (title, rows) in zip(cards, order):
        d.rounded_rectangle([cx0, cy0, cx1, cy1], radius=22, fill="white", outline=(228, 217, 204), width=2)
        d.text((cx0 + 30, cy0 + 26), title, fill=INK, font=_font(34, True))
        y = cy0 + 90
        for lab, st, det in rows:
            if st == "missing":
                d.rounded_rectangle([cx0 + 16, y - 8, cx1 - 16, y + 74], radius=10, fill=(253, 236, 236))
            _mark(d, cx0 + 30, y, st)
            d.text((cx0 + 80, y - 2), lab, fill=RED if st == "missing" else INK, font=_font(27, True))
            d.text((cx0 + 80, y + 34), _wrap(d, str(det), _font(22), cx1 - cx0 - 120)[0], fill=RED if st == "missing" else MUTED, font=_font(22))
            y += 88
        x0 = cx0 + 30
        if title.startswith("3."):
            y += 6
            d.text((x0, y), "Wind class", fill=MUTED, font=_font(22, True)); y += 32
            y = _chips(d, x0, y, OPTS["wind_class"], job.get("wind_class"), cx1 - 30)
            d.text((x0, y), "Bushfire (BAL)", fill=MUTED, font=_font(22, True)); y += 32
            y = _chips(d, x0, y, OPTS["bal"], job.get("bal"), cx1 - 30)
        if title.startswith("4."):
            y += 6
            d.text((x0, y), "Colour", fill=MUTED, font=_font(22, True)); y += 32
            _chips(d, x0, y, OPTS["colour"], job.get("colour"), cx1 - 30)
    d.text((90, H - 50), "Claude fills this from the email and asks only for what is missing. A person approves every design.",
           fill=MUTED, font=_font(22))
    res = o / "result"; res.mkdir(exist_ok=True)
    path = res / name
    im.save(path)
    return path


# ---------------------------------------------------------------- the product toolkit (what we make, how it is drawn)
PRODUCT_DEFAULTS = {  # type: (name, legend code on drawings, family); data/rules.yaml range types override these
    "fixed": ("Fixed", "FG", "window"), "awning": ("Awning", "AW", "window"),
    "awning_bank": ("Awning bank", "AW FG AW", "window"), "casement": ("Casement", "CW", "window"),
    "casement_pair": ("Casement pair", "CW CW", "window"), "casement_over_fixed": ("Casement over fixed", "CW over FG", "window"),
    "casement_pair_over_fixed": ("Casement pair over fixed", "CW CW over FG", "window"),
    "sliding": ("Sliding window", "SW", "window"), "sliding_over_fixed": ("Sliding over fixed", "SW over FG", "window"),
    "double_hung": ("Double hung", "DH", "window"), "louvre": ("Louvre", "LV", "window"),
    "hinged_door": ("Hinged door", "D", "door"), "sliding_door": ("Sliding door", "SD", "door"),
    "stacker_door": ("Stacker door", "SD (3 panel)", "door"), "bifold_door": ("Bi-fold door", "BF", "door"),
}


class _Info(dict):
    """type -> (name, code, family): the range in data/rules.yaml first, then the defaults."""
    def get(self, typ, default=None):
        t = (RULES["range"]["types"] or {}).get(typ)
        d = PRODUCT_DEFAULTS.get(typ)
        if t is None and d is None:
            return default
        d = d or (typ.replace("_", " ").capitalize(), "?", "door" if "door" in typ else "window")
        t = t or {}
        return (t.get("name") or d[0], t.get("code") or d[1], t.get("family") or d[2])


PRODUCT_INFO = _Info()


def _cut_rules(typ):
    """The cut rules for one product: the shared rules, with any rows given for this product alone."""
    cut = RULES["cut"]
    return {**cut, **((cut.get("by_type") or {}).get(typ) or {})}


def _stock_for(profile):
    cut = RULES["cut"]
    return (cut.get("stock_by_profile") or {}).get(profile, cut["stock_length_mm"])


def _product_rows():
    """Every product in the range, with its sizes, what opens, what it is made from and its base price."""
    rows = []
    for typ, t in RULES["range"]["types"].items():
        cut = _cut_rules(typ)
        name, code, fam = PRODUCT_INFO.get(typ, (typ, "?", "window"))
        members = [f"{m['profile']} {m['name']}" for m in cut["frame_members"]]
        if t.get("transom"):
            members.append(f"{cut['mullion']['profile']} transom")
        if t["lights"] > 1:
            members.append(f"{cut['mullion']['profile']} mullion x{t['lights'] - 1}")
        if t["opening"]:
            members += [f"{m['profile']} {m['name']} (sash x{t['opening']})" for m in cut["sash_members"]]
        rows.append({"type": typ, "name": name, "code": code, "family": fam,
                     "w": f"{t['min_w']:,} to {t['max_w']:,}", "h": f"{t['min_h']:,} to {t['max_h']:,}",
                     "opens": f"{t['opening']} of {t['lights']} lights, {int(t['opens'] * 100)}% openable",
                     "made_from": members, "base": PRICES["per_frame_base"].get(typ)})
    return rows


def cmd_products(a):
    """The toolkit: every product we make, its variations, its drawing symbol, what it is cut from.
    Writes a sheet (PDF and PNG) and a DXF block library, the template every design is drawn with."""
    from PIL import Image, ImageDraw
    import ezdxf
    o = Path(a.out); o.mkdir(parents=True, exist_ok=True)
    rows = _product_rows()
    W, H = 3508, 2480
    im = Image.new("RGB", (W, H), "white"); d = ImageDraw.Draw(im)
    d.text((100, 70), f"Product toolkit: what {RULES.get('company', 'we')} makes, and how each one is drawn", fill=INK, font=_font(66, True))
    d.text((100, 160), "Lines meet at the hinge side. Arrows slide. Every design is drawn from these symbols, and every cut list "
                       "line traces back to one of them.", fill=MUTED, font=_font(32))
    cols, cw, ch = 5, 650, 690
    for i, r in enumerate(rows):
        cx, cy = 100 + (i % cols) * (cw + 30), 240 + (i // cols) * (ch + 30)
        d.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=20, outline=(220, 214, 205), width=3)
        t = RULES["range"]["types"][r["type"]]
        fw, fh = (1800, 2100) if r["family"] == "door" else (1200, 1200)
        if r["type"] in ("stacker_door", "bifold_door"): fw = 3000
        if r["type"] in ("awning_bank", "sliding"): fw = 1800
        if t.get("transom"): fh = 1800
        sc = min(380 / fw, 330 / fh)
        ox, oy = cx + (cw - fw * sc) / 2, cy + 40 + 330
        for kind, (a0, b0, a1, b1) in _frame_lines({"type": r["type"], "w_mm": fw, "h_mm": fh, "sill_mm": 0}, 0, 0, sc):
            if kind == "frame":
                d.rectangle([ox + a0, oy - b1, ox + a1, oy - b0], outline=(29, 78, 216), width=6)
            else:
                d.line([(ox + a0, oy - b0), (ox + a1, oy - b1)], fill=(29, 78, 216) if kind == "sash" else (234, 88, 12),
                       width=4 if kind == "sash" else 3)
        y = cy + 400
        d.text((cx + 26, y), r["name"], fill=INK, font=_font(36, True)); y += 48
        d.rounded_rectangle([cx + 26, y, cx + 26 + d.textlength(r["code"], font=_font(26, True)) + 24, y + 40], radius=8, fill=(255, 237, 213))
        d.text((cx + 38, y + 5), r["code"], fill=(154, 52, 18), font=_font(26, True)); y += 56
        for ln in [f"W {r['w']} mm", f"H {r['h']} mm", r["opens"], f"from ${r['base']:,} + glass + extras"]:
            d.text((cx + 26, y), ln, fill=MUTED, font=_font(25)); y += 34
    d.text((100, H - 110), "Variations on every product. Colours: " + ", ".join(RULES["colours"]) + ". Glass: " + ", ".join(PRICES["per_m2_glass"]) + ".",
           fill=MUTED, font=_font(26))
    d.text((100, H - 70), "Series by wind class: " + ", ".join(RULES["design"]["series_order"]) + ". Extras: flyscreens, security screens, restrictors. Demo values.",
           fill=MUTED, font=_font(26))
    png = o / "product toolkit.png"; im.save(png); im.save(o / "product toolkit.pdf")
    # DXF block library: one block per product, the template the designs are drawn with
    doc = ezdxf.new(units=4)
    for name, col in [(f"{LP}-FRAME", 5), (f"{LP}-SASH", 4), (f"{LP}-OPENING", 3), (f"{LP}-TEXT", 7)]:
        doc.layers.add(name, color=col)
    msp = doc.modelspace()
    x = 0
    for r in rows:
        fam = r["family"]
        fw, fh = (1800, 2100) if fam == "door" else (1200, 1200)
        blk = doc.blocks.new(name=f"{LP}-" + r["type"].upper())
        for kind, (a0, b0, a1, b1) in _frame_lines({"type": r["type"], "w_mm": fw, "h_mm": fh, "sill_mm": 0}, 0, 0, 1):
            if kind == "frame":
                blk.add_lwpolyline([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], close=True, dxfattribs={"layer": f"{LP}-FRAME"})
            else:
                blk.add_line((a0, b0), (a1, b1), dxfattribs={"layer": f"{LP}-OPENING" if kind == "open" else f"{LP}-SASH"})
        msp.add_blockref(blk.name, (x, 0))
        msp.add_text(f"{r['name']} ({r['code']})", height=100, dxfattribs={"layer": f"{LP}-TEXT"}).set_placement((x, -250))
        x += fw + 600
    dxf = o / "product library.dxf"; doc.saveas(dxf)
    md = ["| Symbol code | Product | Width (mm) | Height (mm) | Opens | Made from |", "|---|---|---|---|---|---|"]
    md += [f"| {r['code']} | {r['name']} | {r['w']} | {r['h']} | {r['opens']} | {', '.join(r['made_from'][:4])}{' …' if len(r['made_from']) > 4 else ''} |" for r in rows]
    opened = _open_file(png) if a.open else False
    out({"status": "ok", "products": len(rows), "products_md": "\n".join(md), "opened": opened,
         "files": {"toolkit_png": str(png), "toolkit_pdf": str(o / "product toolkit.pdf"), "block_library_dxf": str(dxf)}})


def cmd_checklist(a):
    """Step 2, shown back to the person: everything we need, what we have and what is missing."""
    o = Path(a.out)
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    groups = _checklist_groups(o, job)
    png = _checklist_png(o, job, groups)
    opened = _open_file(png) if a.open else False
    rows = [r for _, g in groups for r in g]
    out({"status": "ok", "checklist_md": _checklist_md(groups),
         "missing": [r[0] for r in rows if r[1] == "missing"], "to_confirm": [r[0] for r in rows if r[1] == "confirm"],
         "files": {"checklist_png": str(png)}, "opened": opened,
         "next": "paste checklist_md as it is; ask only for the missing items, or 'go' to check the drawings (reader mode inputs, then inputs JOB)"})


def cmd_inputs(a):
    o = Path(a.out)
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    rd = load(o / "read" / "input-check.json")
    if not rd:
        out({"status": "not_ready", "detail": "read/input-check.json is missing: the reader checks the drawings first (mode inputs)"})
        return
    ans = load(o / "answers.json", {"answers": {}})["answers"]
    items, questions, final = [], [], {}
    for key, what, src in INPUT_ITEMS:
        if src == "drawing":
            r = rd["items"].get(key, {})
            state = "found" if r.get("found") else "missing"
            items.append({"key": key, "what": what, "state": state, "evidence": r.get("evidence", []),
                          "detail": r.get("quote") or "; ".join(e.get("quote", "") for e in r.get("evidence", []))})
        elif key == "prefs":
            got = [str(job.get(x)) for x in ("material", "colour", "glass") if job.get(x)]
            items.append({"key": key, "what": what, "state": "found" if len(got) == 3 else "missing",
                          "detail": ", ".join(got) + " (job sheet)" if got else "not given"})
        elif key == "energy":
            items.append({"key": key, "what": what, "state": "found" if job.get("energy") else "confirm",
                          "detail": str(job.get("energy")) if job.get("energy") else
                          "not supplied: does not stop the design; the building designer checks the frames against it"})
        else:
            items.append({"key": key, "what": what, "state": "found" if job.get(key) else "missing",
                          "detail": f"{job.get(key)} (job sheet)" if job.get(key) else "not given: ask the builder, never assumed"})
    heights = next(i for i in items if i["key"] == "heights")
    measured, suggestion = [], None
    if heights["state"] == "missing" and rd.get("measure"):
        measured, k = _measure_heights(o, rd["measure"])
        wins = sorted(r["head_mm"] for r in measured if not r.get("door"))
        med = wins[len(wins) // 2] if wins else None
        std = RULES["design"]["standard_head_lines_mm"]
        head = min(std, key=lambda s: abs(s - med)) if med else None
        door = RULES["design"]["door_height_mm"]
        drs = sorted(r["head_mm"] for r in measured if r.get("door"))
        dmed = round(drs[len(drs) // 2], -1) if drs else None
        suggestion = {"head_line_mm": head, "door_height_mm": door,
                      "why": f"window heads measure {wins[0]:,} to {wins[-1]:,} mm off the elevation at its printed scale "
                             f"(about {k * 2:.0f} mm either way); the nearest standard head line is {head:,}. "
                             + (f"Doors measure about {dmed:,}; we suggest the standard {door:,} door frame and ask." if dmed else "")}
        questions.append({"n": 1, "key": "inputs:heights",
                          "question": f"Head and sill heights are not on the drawings. Use head line {head:,} and door height {door:,} "
                                      f"until the builder answers RFI-001?",
                          "options": ["yes", "no, use head <mm> door <mm>"], "guess": "yes", "answer": ans.get("inputs:heights")})
    a_h = str(ans.get("inputs:heights") or "").lower()
    if suggestion and a_h:
        nums = [int(x) for x in re.findall(r"\d{4}", a_h)]
        hl = nums[0] if nums else suggestion["head_line_mm"]
        dh = nums[1] if len(nums) > 1 else suggestion["door_height_mm"]
        final = {"head_line": {"mm": hl, "quote": f"approved at the input check ({a_h}); RFI-001 asks the builder to confirm"},
                 "door_height": {"mm": dh, "quote": "approved at the input check; RFI-001 asks the builder to confirm"}}
    res = o / "result"
    res.mkdir(exist_ok=True)
    save(o / "read" / "inputs.final.json", {"items": items, "measured": measured, "suggestion": suggestion, "approved": final})
    save(o / "questions.json", {"questions": questions})
    rfi = _rfi(o, job, measured, suggestion) if heights["state"] == "missing" else None
    pdf = _input_check_pdf(o, job, items, measured, suggestion, rd, rfi)
    missing = [i["what"] for i in items if i["state"] == "missing"]
    open_q = [q for q in questions if not q["answer"]]
    groups = _checklist_groups(o, job)
    _checklist_png(o, job, groups, "checklist after the drawing check.png")
    opened = _open_file(pdf) if getattr(a, "open", False) else False
    out({"status": "ok" if not missing or final else "missing",
         "checklist": [{"item": i["what"], "state": {"found": "ok", "missing": "MISSING", "confirm": "to confirm"}[i["state"]],
                        "detail": i["detail"][:160]} for i in items],
         "checklist_md": _checklist_md(groups), "opened": opened,
         "missing": missing, "suggestion": suggestion, "approved": bool(final),
         "questions_open": len(open_q),
         "questions_table": [{"n": q["n"], "question": q["question"], "suggested": q["guess"]} for q in open_q],
         "files": {"input_check_pdf": str(pdf), "input_check_png": str(res / "input check.png"),
                   **({"rfi_pdf": str(rfi[0]), "rfi_md": str(rfi[1])} if rfi else {})},
         "next": "design JOB" if (not missing or final) else "show the input check; on their yes run answer JOB 1=yes, then inputs JOB again"})


def _rfi(o: Path, job, measured, sug):
    import datetime
    res = o / "result"
    proj = job.get("project") or job.get("job") or o.name
    to = job.get("builder") or "the builder"
    today = datetime.date.today()
    rq = RULES.get("rfi") or {}
    due = today + datetime.timedelta(days=rq.get("reply_days", 5))
    sh = load(o / "read" / "sheets.json", {}).get("sheets", [])
    pg = lambda k: [x["page"] for x in sh if x.get("kind") == k]
    els, secs = pg("elevation"), pg("section")
    dw = ", ".join(([f"Elevations (page {els[0]}" + (f" to {els[-1]})" if len(els) > 1 else ")")] if els else [])
                   + ([f"Section (page {secs[0]})"] if secs else [])) or "The drawings sent"
    L = [f"# RFI-001: window and door head and sill heights", "",
         "**DRAFT, not sent.** A person reviews and sends it. Claude never sends anything.", "",
         f"| | |", "|---|---|", f"| Project | {proj} |", f"| To | {to} |", f"| From | {rq.get('from') or CO_NAME + ', estimating'} |",
         f"| Date | {today.strftime('%-d %b %Y')} |", f"| Reply needed by | {due.strftime('%-d %b %Y')} |",
         f"| Drawings | {dw} |", "",
         "## Question", "",
         "The elevations and the section show the floor levels and ceiling heights, but not the head or sill height of any window "
         "or door, and there is no window and door schedule. Please confirm the head and sill height of every window and door.", ""]
    if sug:
        L += ["## What we will price on until you reply", "",
              f"- Window heads on one line at **{sug['head_line_mm']:,} mm** above finished floor.",
              f"- Sliding and hinged doors: **{sug['door_height_mm']:,} mm** frame height.",
              "- Sills set by the room (for example 600 mm upstairs in bedrooms, 1,200 mm in wet areas).", "",
              "We measured these off the north elevation at 1:100. Measured heights are not exact, so we check measure on site "
              "before anything is ordered.", "",
              "| Opening | Level | Measured head (mm) | Measured sill (mm) |", "|---|---|---|---|"]
        for r in measured:
            L.append(f"| {r['id']} | {r['level']} | {r['head_mm']:,} | {'door' if r.get('door') else format(r['sill_mm'], ',')} |")
        L.append("")
    L += ["Thanks,", "", rq.get("sign_off") or f"{CO_NAME} estimating"]
    md = res / "RFI-001 head and sill heights.md"
    md.write_text("\n".join(L))
    # the same text as a one-page PDF
    import html as _h
    import pymupdf
    def md_html(lines):
        outl, tbl = [], []
        for ln in lines + [""]:
            if ln.startswith("|"):
                if not ln.startswith("|---"):
                    tbl.append([c.strip() for c in ln.strip("|").split("|")])
                continue
            if tbl:
                rows = "".join("<tr>" + "".join(f"<td>{_h.escape(c)}</td>" for c in r) + "</tr>" for r in tbl if any(r))
                outl.append(f"<table>{rows}</table>")
                tbl = []
            x = _h.escape(ln)
            x = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", x)
            if ln.startswith("# "):
                outl.append(f"<h1>{x[2:]}</h1>")
            elif ln.startswith("## "):
                outl.append(f"<h2>{x[3:]}</h2>")
            elif ln.startswith("- "):
                outl.append(f"<p>&#8226; {x[2:]}</p>")
            elif ln.strip():
                outl.append(f"<p>{x}</p>")
        return "".join(outl)
    css = ("* {font-family: sans-serif; font-size: 9.5pt; color: #1f2933} h1 {font-size: 16pt} h2 {font-size: 12pt; margin-top: 10pt} "
           "p {margin: 3pt 0} table {border-collapse: collapse; margin: 4pt 0} td {border: 0.5pt solid #ccc; padding: 2pt 6pt}")
    doc = pymupdf.open()
    pg = doc.new_page(width=595, height=842)
    pg.draw_rect(pymupdf.Rect(40, 28, 555, 50), color=None, fill=(1, 0.93, 0.8))
    pg.insert_text((48, 43), "DRAFT, not sent. A person reviews and sends it. Claude never sends anything.", fontsize=9, color=(0.6, 0.3, 0))
    pg.insert_htmlbox(pymupdf.Rect(48, 60, 547, 810), md_html([l for l in L if not l.startswith("**DRAFT")]), css=css)
    p = res / "RFI-001 head and sill heights.pdf"
    doc.save(p)
    return p, md


def _input_check_pdf(o: Path, job, items, measured, sug, rd, rfi):
    from PIL import Image, ImageDraw
    res = o / "result"
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    W, H = 2480, 1754
    proj = job.get("project") or job.get("job") or o.name
    # page 1: the checklist
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    d.text((90, 70), "Common input check", fill=INK, font=_font(64, True))
    d.text((90, 150), f"{proj}. Everything we need before we design, checked against the drawings and the job sheet.",
           fill=MUTED, font=_font(30))
    n_ok = sum(i["state"] == "found" for i in items)
    n_miss = sum(i["state"] == "missing" for i in items)
    d.rounded_rectangle([90, 215, 1080, 285], radius=14, fill=(232, 245, 236))
    d.text((115, 232), f"{n_ok} of {len(items)} found", fill=GREEN, font=_font(32, True))
    if n_miss:
        d.rounded_rectangle([1110, 215, 1600, 285], radius=14, fill=(253, 232, 232))
        d.text((1135, 232), f"{n_miss} missing: RFI drafted", fill=RED, font=_font(32, True))
    y = 330
    groups = [("From the drawings", "drawing"), ("From the job sheet and the email", "job")]
    for title, src in groups:
        d.text((90, y), title.upper(), fill=MUTED, font=_font(24, True))
        y += 44
        for key, what, s in INPUT_ITEMS:
            if s != src:
                continue
            it = next(i for i in items if i["key"] == key)
            bg = {"missing": (253, 240, 240), "confirm": (255, 247, 230)}.get(it["state"])
            lines = _wrap(d, it["detail"], _font(24), 1120)[:2]
            hrow = 70 if len(lines) < 2 else 96
            if bg:
                d.rounded_rectangle([80, y - 8, 2400, y + hrow - 14], radius=10, fill=bg)
            _mark(d, 100, y + 4, it["state"])
            d.text((160, y + 4), what, fill=INK, font=_font(30, True))
            pg = ", ".join(f"p{e['page']}" for e in it.get("evidence", []) if e.get("page"))
            for k2, ln in enumerate(lines):
                d.text((1080, y + 6 + k2 * 30), ln, fill=RED if it["state"] == "missing" else MUTED, font=_font(24))
            if pg:
                d.text((2380, y + 8), pg, fill=MUTED, font=_font(24), anchor="ra")
            y += hrow
        y += 30
    if sug:
        d.rounded_rectangle([80, y, 2400, y + 250], radius=16, outline=RED, width=4, fill=(255, 250, 250))
        d.text((110, y + 24), "Missing: head and sill heights. Suggested fix", fill=RED, font=_font(34, True))
        txt = (f"Use a head line of {sug['head_line_mm']:,} mm and {sug['door_height_mm']:,} mm door frames to start the design. "
               + sug["why"][0].upper() + sug["why"][1:] + " RFI-001 is drafted to the builder to confirm (not sent).")
        for k2, ln in enumerate(_wrap(d, txt, _font(27), 2240)[:5]):
            d.text((110, y + 80 + k2 * 34), ln, fill=INK, font=_font(27))
    d.text((90, H - 60), "Claude checks; a person approves. Measured values are not exact: check measure on site before ordering.",
           fill=MUTED, font=_font(22))
    shots = [im]
    im.save(res / "input check.png")
    # page 2: where the missing item should be, with the measurement drawn on the drawing
    if measured:
        m = rd["measure"]
        el = Image.open(pages[m["page"]]["png"]).convert("RGB")
        e = ImageDraw.Draw(el, "RGBA")
        for lvl, fy in m["floors"].items():
            e.line([(300, fy), (2200, fy)], fill=(0, 120, 200, 200), width=3)
            e.text((1990, fy - 30), f"{lvl} floor", fill=(0, 120, 200), font=_font(20, True))
        prev = {}
        for r in sorted(measured, key=lambda r: (r["level"], r["x0"])):
            x0, x1 = r["x0"], r["x1"]
            lift = 78 if (r["level"] in prev and x0 - prev[r["level"]][0] < 165 and not prev[r["level"]][1]) else 0
            prev[r["level"]] = (x0, lift)
            e.rectangle([x0 - 4, r["top"] - 4, x1 + 4, r["bottom"] + 4], outline=RED, width=4)
            fy = m["floors"][r["level"]]
            xd = x1 + 12
            e.line([(xd, fy), (xd, r["top"])], fill=RED, width=3)
            e.line([(xd - 8, r["top"]), (xd + 8, r["top"])], fill=RED, width=3)
            lab = [r["id"], f"head {r['head_mm']:,}"] + ([] if r.get("door") else [f"sill {r['sill_mm']:,}"])
            ty = r["top"] - 14 - 24 * len(lab) - lift
            e.rectangle([x0, ty - 4, x0 + 150, ty + 24 * len(lab) + 2], fill=(255, 255, 255, 235), outline=RED, width=2)
            for k3, ln in enumerate(lab):
                e.text((x0 + 6, ty + k3 * 24), ln, fill=RED, font=_font(20, True))
        canvas = Image.new("RGB", (W, H), "white")
        cd = ImageDraw.Draw(canvas)
        cd.rectangle([0, 0, W, 130], fill=(253, 232, 232))
        cd.text((90, 30), f"Missing on the drawings: window and door head and sill heights",
                fill=RED, font=_font(44, True))
        cd.text((90, 86), "Not printed on any elevation or the section. Red: measured by Claude at 1:100, for the suggestion only. "
                          "RFI-001 asks the builder to confirm.", fill=INK, font=_font(26))
        crop = el.crop((380, 380, 2160, 960))
        sc = min((W - 120) / crop.width, (H - 220) / crop.height)
        crop = crop.resize((int(crop.width * sc), int(crop.height * sc)))
        canvas.paste(crop, (60, 170))
        shots.append(canvas)
    # page 3: what was found, with each piece of evidence boxed in green
    found = []
    for i in items:
        evs = [e for e in i.get("evidence", []) if e.get("box")]
        if i["state"] == "found" and evs:
            found.append((i, {**evs[0], "quote": "; ".join(f"p{e['page']} {e.get('quote', '')}" for e in evs)}))
    if found:
        canvas = Image.new("RGB", (W, H), "white")
        cd = ImageDraw.Draw(canvas)
        cd.text((90, 50), "Found on the drawings", fill=GREEN, font=_font(48, True))
        cols, tw, th = 4, 560, 600
        for k2, (it, ev) in enumerate(found[:8]):
            src = Image.open(pages[ev["page"]]["png"]).convert("RGB")
            dd = ImageDraw.Draw(src)
            x0, y0, x1, y1 = ev["box"]
            dd.rectangle([x0 - 6, y0 - 6, x1 + 6, y1 + 6], outline=GREEN, width=10)
            pad = 120
            c = src.crop((max(0, x0 - pad), max(0, y0 - pad), min(src.width, x1 + pad), min(src.height, y1 + pad)))
            c.thumbnail((tw, 440))
            cx, cy = 90 + (k2 % cols) * (tw + 25), 150 + (k2 // cols) * (th + 20)
            cd.rectangle([cx - 2, cy - 2, cx + tw + 2, cy + 442], outline=(210, 210, 210), width=2)
            canvas.paste(c, (cx + (tw - c.width) // 2, cy + (440 - c.height) // 2))
            _mark(cd, cx, cy + 456, "found")
            cd.text((cx + 46, cy + 456), it["what"], fill=INK, font=_font(24, True))
            for k3, ln in enumerate(_wrap(cd, ev.get("quote", ""), _font(20), tw - 10)[:4]):
                cd.text((cx, cy + 496 + k3 * 25), ln, fill=MUTED, font=_font(20))
        shots.append(canvas)
    p = res / "input check.pdf"
    shots[0].save(p, save_all=True, append_images=shots[1:], resolution=150)
    return p


def _mm_per_px(o: Path, page: int):
    """Millimetres per page pixel, from the sheet's printed scale (sheets.json, e.g. "1:100 at A3")."""
    sheets = {x["page"]: x for x in load(o / "read" / "sheets.json", {"sheets": []})["sheets"]}
    m = re.search(r"1\s*:\s*(\d+)", str(sheets.get(page, {}).get("scale", "")))
    if not m:
        return None
    return 25.4 / RENDER_DPI * int(m.group(1))


def _openable_height_ok(sill, h, typ):
    # the openable part sits at the top for these types
    top_open = {"awning", "casement_over_fixed", "casement_pair_over_fixed", "sliding_over_fixed", "louvre", "awning_bank"}
    lowest_open = sill + (h * 0.5 if typ in top_open else 0)
    return lowest_open >= RULES["ncc"]["fall_sill_mm"]


def cmd_design(a):
    o = Path(a.out)
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    dr = load(o / "read" / "design-read.json")
    if not dr:
        out({"status": "not_ready", "detail": "read/design-read.json is missing: read the fixed things first"})
        return
    ans = load(o / "answers.json", {"answers": {}})["answers"]
    assumed, questions, frames, checks = [], [], [], []
    qn = 0

    def ask(key, text, options, guess):
        nonlocal qn
        qn += 1
        questions.append({"n": qn, "key": key, "question": text, "options": options, "guess": guess, "answer": ans.get(key)})
        return ans.get(key) or guess

    appr = (load(o / "read" / "inputs.final.json", {}) or {}).get("approved") or {}
    for k_ in ("head_line", "door_height"):
        if not (dr.get(k_) or {}).get("mm") and appr.get(k_):
            dr[k_] = appr[k_]
            assumed.append(f"{k_.replace('_', ' ')} {appr[k_]['mm']} mm: {appr[k_]['quote']}")
    head = (dr.get("head_line") or {}).get("mm")
    if not head:
        head = int(ask("head_line", "The drawings show no head height. What line do the window heads sit on (mm above floor)?",
                       ["2100", "2250", "2400"], "2100"))
        assumed.append(f"head line {head} mm (no head height on the drawings)")
    door_h = (dr.get("door_height") or {}).get("mm") or RULES["design"]["door_height_mm"]
    if not (dr.get("door_height") or {}).get("mm"):
        assumed.append(f"door height {door_h} mm (default)")
    wind = job.get("wind_class") or ask("wind_class", "What wind class did the builder give for this site?",
                                        list(RULES["wind_series"].keys())[:6], "N2" if "N2" in RULES["wind_series"] else next(iter(RULES["wind_series"])))
    if not job.get("wind_class"):
        assumed.append(f"wind class {wind}")
    series = _wind(wind)
    glass_pref = job.get("glass") or "Clear"
    levels = {l["name"]: l for l in dr.get("levels", [])}
    rooms = {(r["level"], r["name"]): r for r in dr.get("rooms", [])}
    # code measures what the reader boxed: a room's floor area, an opening's width
    for r in rooms.values():
        if not r.get("area_m2") and r.get("box") and r.get("page"):
            k = _mm_per_px(o, r["page"])
            if k:
                x0, y0, x1, y1 = r["box"]
                r["area_m2"] = round((x1 - x0) * k * (y1 - y0) * k / 1e6, 1)
                r["area_from"] = f"measured off page {r['page']} at its printed scale"
    for op in dr["openings"]:
        if not op.get("drawn_w_mm") and op.get("box") and op.get("page"):
            k = _mm_per_px(o, op["page"])
            if k:
                op["drawn_w_mm"] = round((op["box"][2] - op["box"][0]) * k)
                op["w_from"] = "measured off the elevation"
    per_room = {}
    for op in dr["openings"]:
        per_room.setdefault((op["level"], op["room"]), []).append(op)

    types = RULES["range"]["types"]
    for op in dr["openings"]:
        use = op.get("use", "default")
        lvl = levels.get(op["level"], {})
        floor_above = lvl.get("floor_above_ground_mm", 0) or 0
        door = op.get("door", False)
        # type by use: the first type whose range takes the width
        choices = [op["type"]] if op.get("type") else RULES["design"]["type_by_use"].get(use, RULES["design"]["type_by_use"]["default"])
        measured = op.get("drawn_w_mm")
        typ = next((c for c in choices if not measured or types[c]["min_w"] <= measured <= types[c]["max_w"]), choices[-1])
        t = types[typ]
        # height: worked back from the fixed line
        if door or typ.endswith("_door"):
            h = door_h
            sill = 0
        else:
            sill = op.get("sill_mm") or RULES["design"]["sill_by_use"].get(use, RULES["design"]["sill_by_use"]["default"])
            h = head - sill
        # width: measured or printed, else sized to the room's light need
        room = rooms.get((op["level"], op["room"]))
        n_in_room = len(per_room[(op["level"], op["room"])])
        why_w = ""
        if measured:
            w = measured
            why_w = "measured off the elevation" if op.get("w_from") else "as printed"
        else:
            area = (room or {}).get("area_m2")
            if not area:
                area = float(ask(f"area:{op['level']}:{op['room']}",
                                 f"What is the floor area of {op['room']} ({op['level']}), in m2?", ["9", "12", "16"], "12"))
                assumed.append(f"{op['room']} floor area {area} m2")
            need_glass = area * RULES["ncc"]["light_share"] / n_in_room * 1e6
            w = need_glass / (t["glass"] * h)
            why_w = f"sized so {op['room']} gets 10% light"
        w = max(snap(w), t["min_w"])
        h = snap(h)
        flags = []
        f_series = series["series"]
        if w > t["max_w"]:
            key = f"wide:{op['id']}"
            choice = ask(key, f"{op['id']} ({op['room']}) is {w} mm wide, over the {typ.replace('_', ' ')} range ({t['max_w']} mm). What should I do?",
                         ["split it into two frames", "keep it and I will check it"], "split it into two frames")
            if choice.startswith("split") and ans.get(key):
                w = snap(w / 2)
                op = {**op, "_split": True}
            else:
                flags.append(f"wider than the {typ.replace('_', ' ')} range ({t['max_w']} mm)")
        a_m2 = w * h / 1e6
        lim = RULES["design"]["series_max_area_m2"]
        if a_m2 > series["max_area_m2"]:
            order = RULES["design"]["series_order"]
            nxt = next((sname for sname in order[order.index(f_series) + 1:] if lim[sname] >= a_m2), None)
            key = f"area:{op['id']}"
            opts = ([f"use {nxt}"] if nxt else []) + ["split it into two frames", "keep it and check with the engineer"]
            choice = ask(key, f"{op['id']} ({op['room']}) is {a_m2:.2f} m2, over {series['max_area_m2']} m2 for {f_series} at {wind}. What should I do?",
                         opts, opts[0])
            if ans.get(key) and choice.startswith("use "):
                f_series = choice[4:]
            elif ans.get(key) and choice.startswith("split"):
                w = snap(w / 2)
                op = {**op, "_split": True}
                a_m2 = w * h / 1e6
            else:
                flags.append(f"over the {f_series} area limit at {wind}")
        # glass
        glass = glass_pref
        why_glass = ""
        if door or typ.endswith("_door"):
            glass, why_glass = RULES["glass"]["door_or_side_panel"], "door (AS 1288)"
        elif any(k in op["room"].lower() for k in RULES["glass"]["wet_areas"]) or use == "wet":
            glass, why_glass = RULES["glass"]["wet_area_glass"], "wet area (AS 1288)"
        elif sill < RULES["glass"]["low_sill_mm"]:
            glass, why_glass = RULES["glass"]["door_or_side_panel"], "low sill (AS 1288)"
        extras = []
        if job.get("flyscreens", True) and not typ.endswith("_door") and t["opens"] > 0:
            extras.append("flyscreen")
        # fall protection: bedroom openings well above the ground
        if "bedroom" in use and floor_above >= RULES["ncc"]["fall_height_mm"] and t["opens"] > 0 \
                and not _openable_height_ok(sill, h, typ):
            extras.append("restrictor")
            checks.append({"item": op["id"], "check": "Fall protection (NCC)", "result": "restrictor added",
                           "detail": f"floor {floor_above} mm above ground, openable part below {RULES['ncc']['fall_sill_mm']} mm: limit to {RULES['ncc']['restrictor_mm']} mm"})
        for _k, _tag in enumerate([op["id"] + "a", op["id"] + "b"] if op.get("_split") else [op["id"]]):
          frames.append({"tag": _tag, "kind": "door" if (door or typ.endswith('_door')) else "window", "type": typ,
                       "w_mm": w, "h_mm": h, "qty": 1, "sill_mm": sill, "head_mm": sill + h,
                       "level": op["level"], "room": op["room"], "elevation": op.get("elevation"),
                       "use": use, "glass": glass, "why_glass": why_glass, "extras": extras,
                       "series": f_series, "why_width": why_w + (" (split in two)" if op.get("_split") else ""), "flags": flags,
                       "area_each_m2": round(a_m2, 3), "area_total_m2": round(a_m2, 3),
                       "box": op.get("box"), "page": op.get("page")})
    # room checks: light and ventilation (only the openings read so far count)
    read_els = sorted({op.get("elevation") or "?" for op in dr["openings"]})
    read_note = "" if len(read_els) >= 4 else f" (only the {', '.join(read_els)} elevation read so far)"
    for (lv, rn), ops in per_room.items():
        room = rooms.get((lv, rn)) or {}
        area = room.get("area_m2") or ans.get(f"area:{lv}:{rn}")
        if not area:
            continue
        area = float(area)
        fr = [f for f in frames if f["level"] == lv and f["room"] == rn]
        glass_m2 = sum(f["w_mm"] * f["h_mm"] * types[f["type"]]["glass"] for f in fr) / 1e6
        open_m2 = sum(f["w_mm"] * f["h_mm"] * types[f["type"]]["opens"] for f in fr) / 1e6
        hab = any(h in (room.get("use") or rn).lower() for h in RULES["ncc"]["habitable"])
        tags = ", ".join(f["tag"] for f in fr) or "none yet"
        other = (" Only some walls have been read so far, so check the other elevations first: the room may "
                 "already have more windows there.") if read_note else ""
        if hab:
            need_l = area * RULES["ncc"]["light_share"]
            checks.append({"item": f"{rn} ({lv})", "check": "Light, at least 10% of floor (NCC)",
                           "result": "pass" if glass_m2 >= need_l else "FAIL",
                           "detail": f"{glass_m2:.2f} m2 glass for {area} m2 floor, needs {need_l:.2f}" + read_note,
                           "plain": f"Not enough daylight. {rn} has {area:g} m² of floor, so the building code needs glass of at least a "
                                    f"tenth of that: {need_l:.2f} m². The windows designed for it ({tags}) have {glass_m2:.2f} m² of glass, "
                                    f"{max(0, need_l - glass_m2):.2f} m² short.",
                           "fix": f"Make {tags} bigger, or add another window to this room.{other}"})
        need_v = area * RULES["ncc"]["vent_share"]
        checks.append({"item": f"{rn} ({lv})", "check": "Ventilation, at least 5% openable (NCC)",
                       "result": "pass" if open_m2 >= need_v else "FAIL",
                       "detail": f"{open_m2:.2f} m2 opens for {area} m2 floor, needs {need_v:.2f}" + read_note,
                       "plain": f"Not enough fresh air. The parts of the windows that actually open must add up to at least a twentieth of "
                                f"the floor: {need_v:.2f} m² for {rn}. {tags} {'opens' if len(fr) == 1 else 'open'} {open_m2:.2f} m², {max(0, need_v - open_m2):.2f} m² short "
                                f"(a sliding window only opens on one side, so only half its glass counts).",
                       "fix": f"Swap {tags} for a type that opens more (for example a casement pair), make it bigger, or add an opening window.{other}"})
    for f in frames:
        if f["why_glass"]:
            checks.append({"item": f["tag"], "check": "Safety glass (AS 1288)", "result": f["glass"], "detail": f["why_glass"]})
        checks.append({"item": f["tag"], "check": f"Wind {wind} (AS 2047 / AS 4055)", "result": f["series"],
                       "detail": "over the series area limit: see the questions" if any("area limit" in x for x in f["flags"]) else "within the series limit"})
    if job.get("bal") and str(job["bal"]).upper() not in ("BAL-LOW", "LOW"):
        checks.append({"item": "all", "check": f"Bushfire {job['bal']} (AS 3959)", "result": "check",
                       "detail": "frames and glass must suit this BAL: a person confirms"})
    if not job.get("energy"):
        assumed.append("energy values (U, SHGC): none given, frames not checked against the energy report")
    res = o / "result"
    res.mkdir(exist_ok=True)
    save(res / "schedule.final.json", {"source": "design", "rows": frames, "wind_class": wind, "series": series["series"],
                                        "head_line_mm": head, "assumed": assumed})
    save(o / "questions.json", {"questions": questions})
    with open(res / "design schedule.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Tag", "Level", "Room", "Elevation", "Type", "W mm", "H mm", "Sill mm", "Head mm", "Glass", "Extras", "Series", "Why this width", "Flags"])
        for f in frames:
            w.writerow([f["tag"], f["level"], f["room"], f["elevation"], f["type"], f["w_mm"], f["h_mm"], f["sill_mm"], f["head_mm"],
                        f["glass"], " ".join(f["extras"]), f["series"], f["why_width"], "; ".join(f["flags"])])
    _check_report(res / "checks.md", checks, assumed, wind, series, head)
    vis, frames_md = _design_visual(o, frames, checks, questions, head, wind, assumed)
    opened = _open_file(vis) if getattr(a, "open", False) else False
    dt = _design_takeoff(o, frames, open_it=getattr(a, "open", False))
    open_q = [q for q in questions if not q["answer"]]
    out({"status": "ok", "frames": len(frames), "checks_failed": sum(1 for c in checks if c["result"] == "FAIL"),
         "frames_md": frames_md, "failed": [f"{c['item']}: {c.get('plain') or c['detail']} How to fix it: {c.get('fix', 'a person decides')}" for c in checks if c["result"] == "FAIL"],
         "checks_md": "\n".join(f"| {name} | {why} |" for name, key, why in CHECK_GUIDE if any(c["check"].startswith(key) for c in checks)),
         "elevation_pngs": sorted(str(x) for x in res.glob("design check *.png")),
         "assumed": assumed, "questions_open": len(open_q),
         "questions_table": [{"n": q["n"], "question": q["question"], "suggested": q["guess"]} for q in open_q],
         "takeoff_from_design": ({"pdf": dt[0], "plan_pngs": dt[1], "not_on_plans": dt[2]} if dt else
                                 "not drawn: read the building's shape first (reader mode massing), then run design again"),
         "files": {"design_check_pdf": str(vis), "design_check_png": str(res / "design check.png"),
                   "schedule_csv": str(res / "design schedule.csv"), "checks": str(res / "checks.md")}, "opened": opened,
         "next": "build --rev <code> writes the DXF, shop drawings and cut list"})


def _design_takeoff(o: Path, frames, open_it=False):
    """The design's own takeoff: every designed frame found on the plans from above, circled and tagged,
    with the window and door schedule the design created. Needs read/massing.json to know where each
    elevation sits on the plan. Returns (pdf, pngs, not_placed) or None when the building's shape is unread."""
    import pymupdf
    from PIL import Image, ImageDraw
    M = _massing(o)
    if not M:
        return None
    page_of = {v: int(k) for k, v in M["plan_levels"].items()}
    marks, missed = [], []
    for f in frames:
        n = NORMAL.get(f.get("elevation"))
        lvl = f.get("level") if f.get("level") in M["levels"] else "Ground"
        w, h = f["w_mm"] / 1000, f["h_mm"] / 1000
        z = M["levels"].get(lvl, 0.15) + (f.get("sill_mm") or 0) / 1000
        pl = _place_on_elevation(M, f, z, w, h) if n else None
        if not pl or lvl not in page_of:
            missed.append(f["tag"])
            continue
        d = sum(RIGHT[n])
        x0, y0 = pl["loc"][0], pl["loc"][1]
        if n[0]:
            x0 += n[0] * 0.05
            a0, a1 = (x0, y0), (x0, y0 + d * w)
        else:
            y0 += n[1] * 0.05
            a0, a1 = (x0, y0), (x0 + d * w, y0)
        uv = lambda pt: (M["U0"] + pt[0] / M["s"], M["V0"] - pt[1] / M["s"])
        marks.append({"tag": f["tag"], "page": page_of[lvl], "a": uv(a0), "b": uv(a1), "n": n, "f": f})
    marks.sort(key=lambda m: (m["page"], m["tag"]))
    res = o / "result"
    src = pymupdf.open(pdf_of(o))
    doc = pymupdf.open()
    k = 72 / RENDER_DPI
    # page 1: the schedule the design created
    sp = doc.new_page(width=842, height=595)
    blue, orange, ink, grey = COL["window"], COL["door"], (0.1, 0.13, 0.18), (0.45, 0.48, 0.52)
    sp.insert_text((40, 48), "Takeoff from the design: window and door schedule", fontsize=17, color=ink)
    sp.insert_text((40, 68), f"{len(frames)} frames designed, {len(marks)} found on the plans and circled on the next pages. "
                   "Blue = window, orange = door.", fontsize=9.5, color=grey)
    cols = [("Tag", 40), ("Level", 85), ("Room", 140), ("Elevation", 255), ("Type", 320), ("W x H (mm)", 505),
            ("Sill", 580), ("Glass", 615), ("m2", 775)]
    y = 96
    sp.draw_rect(pymupdf.Rect(36, y - 12, 806, y + 5), color=None, fill=(0.93, 0.96, 0.97))
    for t, x in cols:
        sp.insert_text((x, y), t, fontsize=8.5, color=ink)
    total = 0.0
    nat = lambda t: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", t)]
    for i, f in enumerate(sorted(frames, key=lambda f: (0 if is_door(f["tag"]) else 1, nat(f["tag"])))):
        y += 15
        if i % 2:
            sp.draw_rect(pymupdf.Rect(36, y - 11, 806, y + 4), color=None, fill=(0.97, 0.98, 0.99))
        c = orange if f.get("kind") == "door" or is_door(f["tag"]) else blue
        name = PRODUCT_INFO.get(f["type"], (f["type"],))[0]
        area = f.get("area_total_m2") or f["w_mm"] * f["h_mm"] * f.get("qty", 1) / 1e6
        total += area
        vals = [f["tag"], f.get("level", ""), (f.get("room") or "")[:22], f.get("elevation", ""), name[:36],
                f"{f['w_mm']:,} x {f['h_mm']:,}", f"{f.get('sill_mm') or 0:,}", (f.get("glass") or "")[:36], f"{area:.2f}"]
        for (t, x), v in zip(cols, vals):
            sp.insert_text((x, y), str(v), fontsize=8.5, color=c if t == "Tag" else ink)
        if y > 540:
            break
    y += 20
    sp.insert_text((585, y), "Total", fontsize=9, color=ink)
    sp.insert_text((770, y), f"{total:.2f}", fontsize=9, color=ink)
    if missed:
        sp.insert_text((40, y), "Not found on the plans (their elevation is unread): " + ", ".join(missed), fontsize=8.5, color=COL["check"])
    sp.insert_text((40, 572), "Claude designs, marks and measures. A person checks and signs off. Sizes are nominal: check measure on site before ordering.",
                   fontsize=8, color=grey)
    # the plan pages, every designed frame circled and tagged on its wall
    pngs = []
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    for pg_n in sorted({m["page"] for m in marks}):
        doc.insert_pdf(src, from_page=pg_n - 1, to_page=pg_n - 1)
        pg = doc[-1]
        im = Image.open(pages[pg_n]["png"]).convert("RGB")
        dr = ImageDraw.Draw(im)
        for m in [m for m in marks if m["page"] == pg_n]:
            c = orange if m["f"].get("kind") == "door" or is_door(m["tag"]) else blue
            (ua, va), (ub, vb) = m["a"], m["b"]
            cx, cy = (ua + ub) / 2, (va + vb) / 2
            out_u, out_v = m["n"][0], -m["n"][1]           # outwards on the page (v grows down)
            lx, ly = cx + out_u * 56, cy + out_v * 56      # the tag sits outside the wall
            r = 27
            # on the PDF
            pg.draw_line((ua * k, va * k), (ub * k, vb * k), color=c, width=3.2)
            pg.draw_line((cx * k, cy * k), (lx * k, ly * k), color=c, width=0.8)
            pg.draw_circle((lx * k, ly * k), r * k, color=c, fill=(1, 1, 1), width=1.4)
            fs = 7.2 if len(m["tag"]) > 2 else 8.2
            tw = pymupdf.get_text_length(m["tag"], fontsize=fs)
            pg.insert_text((lx * k - tw / 2, ly * k + fs * 0.35), m["tag"], fontsize=fs, color=c)
            # on the picture
            dr.line([(ua, va), (ub, vb)], fill=tuple(int(v * 255) for v in c), width=9)
            dr.line([(cx, cy), (lx, ly)], fill=tuple(int(v * 255) for v in c), width=2)
            dr.ellipse([lx - r - 4, ly - r - 4, lx + r + 4, ly + r + 4], outline=tuple(int(v * 255) for v in c), fill=(255, 255, 255), width=4)
            ft = _font(19 if len(m["tag"]) > 2 else 22, True)
            tb = dr.textbbox((0, 0), m["tag"], font=ft)
            dr.text((lx - (tb[2] - tb[0]) / 2, ly - (tb[3] - tb[1]) / 2 - tb[1]), m["tag"], fill=tuple(int(v * 255) for v in c), font=ft)
        lvl = next((k2 for k2, v in page_of.items() if v == pg_n), "")
        pg.insert_text((30, 30), f"Takeoff from the design: {lvl} floor plan, {sum(1 for m in marks if m['page'] == pg_n)} frames circled",
                       fontsize=12, color=ink)
        xs = [v for m in marks if m["page"] == pg_n for v in (m["a"][0], m["b"][0])]
        ys = [v for m in marks if m["page"] == pg_n for v in (m["a"][1], m["b"][1])]
        sol = [v["box"] for v in M["src"]["volumes"] if not v.get("void")]
        bx0 = min(min(b[0] for b in sol), min(xs)) - 160
        by0 = min(min(b[1] for b in sol), min(ys)) - 160
        bx1 = max(max(b[2] for b in sol), max(xs)) + 160
        by1 = max(max(b[3] for b in sol), max(ys)) + 160
        crop = im.crop((max(0, int(bx0)), max(0, int(by0)), min(im.width, int(bx1)), min(im.height, int(by1))))
        pp = res / f"takeoff from the design - {lvl.lower()} plan.png"
        crop.save(pp)
        pngs.append(str(pp))
    pdf = res / "takeoff from the design - marked up.pdf"
    doc.save(pdf)
    if open_it:
        _open_file(pdf)
    return str(pdf), pngs, missed


CHECK_GUIDE = [  # (plain name, check prefix, what it means for someone outside the trade)
    ("Daylight (building code)", "Light", "Glass of at least a tenth of the floor area, so every living room and bedroom gets daylight."),
    ("Fresh air (building code)", "Ventilation", "The parts that open add up to a twentieth of the floor, so the room can air out."),
    ("Safety glass (AS 1288)", "Safety glass", "Glass in doors, near the floor or in wet areas must not break into sharp pieces."),
    ("Wind (AS 2047, AS 4055)", "Wind", "Each frame is strong enough for the wind at this site; big frames may need a heavier frame."),
    ("Child safety (building code)", "Fall protection", "Upstairs windows that open low down only open 125 mm, so a child can't fall out."),
    ("Bushfire (AS 3959)", "Bushfire", "In a bushfire area, frames and glass must suit the site's bushfire rating."),
]


def _design_visual(o: Path, frames, checks, questions, head, wind, assumed):
    """Step 3 shown back to the person: every designed frame drawn into the builder's elevation with its symbol,
    green when it passes, red when a check failed, amber when there is a question or an assumption.
    Page 1 is the summary; then one page per elevation. Writes result/design check.pdf and .png (page 1)."""
    from PIL import Image, ImageDraw
    res = o / "result"
    pages = {p["n"]: p for p in load(o / "read" / "pages.json")["pages"]}
    fails = [c for c in checks if c["result"] == "FAIL"]
    q_tags = {}
    for q in questions:
        if not q.get("answer") and ":" in q["key"] and not q["key"].startswith("inputs"):
            q_tags[q["key"].split(":", 1)[1]] = q["n"]
    def fail_for(f):
        return [c for c in fails if c["item"] == f["tag"] or c["item"] == f"{f['room']} ({f['level']})"]
    def state(f):
        if fail_for(f):
            return "missing"
        if f["tag"] in q_tags or f["tag"].rstrip("ab") in q_tags or "restrictor" in f["extras"]:
            return "confirm"
        return "found"
    COLS = {"found": GREEN, "missing": RED, "confirm": AMBER}
    W, H = 2480, 1754
    shots = []
    # page 1: the summary
    im = Image.new("RGB", (W, H * 2), "white"); d = ImageDraw.Draw(im)
    d.text((90, 60), "The design: every frame, checked against the rules", fill=INK, font=_font(60, True))
    d.text((90, 140), f"Heads on the {head:,} mm fixed line. Wind class {wind}. Green = passes, red = a check failed, "
                      f"amber = a question or something to confirm.", fill=MUTED, font=_font(28))
    n_ok = sum(state(f) == "found" for f in frames); n_bad = sum(state(f) == "missing" for f in frames)
    amb = [f for f in frames if state(f) == "confirm"]
    x = 90
    for txt, fg, bg in [(f"{len(frames)} frames designed", INK, (236, 236, 240)), (f"{n_ok} pass", GREEN, (232, 245, 236)),
                        (f"{len(fails)} check failed" if len(fails) == 1 else f"{len(fails)} checks failed", RED, (253, 232, 232)),
                        (f"{len(amb)} to confirm", AMBER, (253, 243, 224))]:
        w = int(d.textlength(txt, font=_font(30, True))) + 50
        d.rounded_rectangle([x, 200, x + w, 262], radius=14, fill=bg); d.text((x + 25, 212), txt, fill=fg, font=_font(30, True)); x += w + 20
    y = 300
    d.text((90, y), "FRAMES", fill=MUTED, font=_font(24, True)); y += 40
    hdr = ["", "Tag", "Room", "Product", "W x H", "Sill", "Glass", "Extras"]
    xs = [90, 140, 290, 720, 1180, 1420, 1540, 2000]
    for xx, hh in zip(xs, hdr):
        d.text((xx, y), hh, fill=MUTED, font=_font(22, True))
    y += 36
    for f in frames[:26]:
        st = state(f)
        _mark(d, 90, y - 2, st, 28)
        name = PRODUCT_INFO.get(f["type"], (f["type"],))[0]
        for xx, val in zip(xs[1:], [f["tag"], f["room"][:24], name, f"{f['w_mm']:,} x {f['h_mm']:,}", f"{f['sill_mm']:,}",
                                    f["glass"][:26], ", ".join(f["extras"])]):
            d.text((xx, y), str(val), fill=RED if st == "missing" else INK, font=_font(22))
        y += 36
    by = y + 30
    if fails or amb:
        rq = [f["tag"] for f in amb if "restrictor" in f["extras"] and f["tag"] not in q_tags]
        box_top = by
        yy = by + 24
        for c in fails[:3]:
            head_ = next((n_ for n_, k_, _ in CHECK_GUIDE if c["check"].startswith(k_)), c["check"])
            d.text((120, yy), f"Failed: {c['item'].replace('(Ground)', '(ground floor)').replace('(Upper)', '(upper floor)')}, {head_.lower()}", fill=RED, font=_font(28, True)); yy += 40
            for ln in _wrap(d, c.get("plain") or c["detail"], _font(24), W - 300):
                d.text((120, yy), ln, fill=INK, font=_font(24)); yy += 32
            if c.get("fix"):
                for i_, ln in enumerate(_wrap(d, "How to fix it: " + c["fix"], _font(24), W - 300)):
                    d.text((120, yy), ln, fill=INK, font=_font(24, i_ == 0 and False)); yy += 32
            yy += 10
        for q in questions:
            if not q.get("answer") and q["key"] != "inputs:heights":
                d.text((120, yy), f"Question {q['n']}: " + _wrap(d, q["question"], _font(24), W - 500)[0] + f"  Suggest: {q['guess']}",
                       fill=AMBER, font=_font(24, True)); yy += 36
        if rq:
            d.text((120, yy), f"To confirm: opening restrictors on {', '.join(rq)}", fill=AMBER, font=_font(26, True)); yy += 38
            d.text((120, yy), "These upstairs bedroom windows open low down with a big drop outside, so the code says they may only open "
                              f"{RULES['ncc']['restrictor_mm']} mm (a child can't fit through).", fill=INK, font=_font(24)); yy += 32
            d.text((120, yy), "I added a restrictor to each. Confirm the customer is happy with that, or raise the sill to 1.7 m.",
                   fill=INK, font=_font(24)); yy += 32
        d.rounded_rectangle([90, box_top, W - 90, yy + 20], radius=16, outline=RED if fails else AMBER, width=4)
        by = yy + 50
    # the checks every frame goes through, in plain words
    d.text((90, by), "THE CHECKS EVERY FRAME GOES THROUGH", fill=MUTED, font=_font(24, True)); by += 40
    for name, key, why in CHECK_GUIDE:
        cs = [c for c in checks if c["check"].startswith(key)]
        if not cs:
            continue
        nf = sum(c["result"] == "FAIL" for c in cs)
        res_txt = f"{nf} failed" if nf else ("added where needed" if key.startswith("Fall") else "all pass")
        _mark(d, 90, by - 2, "missing" if nf else ("confirm" if key.startswith("Fall") else "found"), 28)
        d.text((140, by), name, fill=INK, font=_font(24, True))
        d.text((620, by), why, fill=INK, font=_font(22))
        d.text((2080, by), res_txt, fill=RED if nf else MUTED, font=_font(22, True))
        by += 40
    im = im.crop((0, 0, W, max(H, by + 60)))
    im.save(res / "design check.png"); shots.append(im)
    # one page per elevation: the frames drawn into the builder's drawing
    for el in sorted({f.get("elevation") or "?" for f in frames if f.get("page") and f.get("box")}):
        fs = [f for f in frames if (f.get("elevation") or "?") == el and f.get("box")]
        pg = fs[0]["page"]
        src = Image.open(pages[pg]["png"]).convert("RGB")
        bx0 = max(0, min(f["box"][0] for f in fs) - 260); by0 = max(0, min(f["box"][1] for f in fs) - 260)
        bx1 = min(src.width, max(f["box"][2] for f in fs) + 260); by1 = min(src.height, max(f["box"][3] for f in fs) + 140)
        crop = src.crop((bx0, by0, bx1, by1))
        k = min((W - 180) / crop.width, (H - 300) / crop.height)
        crop = crop.resize((int(crop.width * k), int(crop.height * k)))
        pgim = Image.new("RGB", (W, H), "white"); pgim.paste(crop, (90, 200))
        e = ImageDraw.Draw(pgim, "RGBA")
        e.text((90, 60), f"{el} elevation: the frames as designed", fill=INK, font=_font(56, True))
        e.text((90, 135), "Drawn into the builder's own drawing with each product's symbol. Lines meet at the hinge side; arrows slide.",
               fill=MUTED, font=_font(28))
        placed = []
        for f in fs:
            st = state(f); col = COLS[st]
            x0 = 90 + (f["box"][0] - bx0) * k; y0 = 200 + (f["box"][1] - by0) * k
            x1 = 90 + (f["box"][2] - bx0) * k; y1 = 200 + (f["box"][3] - by0) * k
            e.rectangle([x0, y0, x1, y1], fill=col + (40,), outline=col, width=6)
            sc = (x1 - x0) / max(f["w_mm"], 1)
            for kind, (a0, b0, a1, b1) in _frame_lines({"type": f["type"], "w_mm": f["w_mm"], "h_mm": (y1 - y0) / sc, "sill_mm": 0}, 0, 0, sc):
                if kind != "frame":
                    e.line([(x0 + a0, y1 - b0), (x0 + a1, y1 - b1)], fill=(29, 78, 216) if kind == "sash" else (234, 88, 12), width=4)
            lab = f["tag"]
            tw = e.textlength(lab, font=_font(26, True)) + 18
            ly = y0 - 40 if not any(abs(py - (y0 - 40)) < 40 and px < x0 + tw and x0 < px2 for px, px2, py in placed) else y1 + 6
            placed.append((x0, x0 + tw, ly))
            e.rectangle([x0, ly, x0 + tw, ly + 36], fill=col)
            e.text((x0 + 9, ly + 2), lab, fill="white", font=_font(26, True))
        e.text((90, H - 70), "Green: passes every rule. Red: a check failed (see page 1). Amber: a question or a restrictor to confirm. "
                             "Draft until a person checks it.", fill=MUTED, font=_font(24))
        shots.append(pgim); pgim.save(res / f"design check {el.lower()}.png")
    pdf = res / "design check.pdf"
    shots[0].save(pdf, save_all=True, append_images=shots[1:])
    ic = {"found": "✅", "missing": "❌", "confirm": "⚠️"}
    md = ["| | Tag | Room | Product | W x H | Sill | Glass |", "|---|---|---|---|---|---|---|"]
    for f in frames:
        md.append(f"| {ic[state(f)]} | {f['tag']} | {f['room']} | {PRODUCT_INFO.get(f['type'], (f['type'],))[0]} | "
                  f"{f['w_mm']:,} x {f['h_mm']:,} | {f['sill_mm']:,} | {f['glass']} |")
    return pdf, "\n".join(md)


def _check_report(p, checks, assumed, wind, series, head):
    L = ["# Design checks", "", "Claude ran these checks. A person checks them and signs off; Claude never does.", "",
         f"Fixed line: window heads on {head} mm. Wind class {wind}: {series['series']}.", "",
         "| Item | Check | Result | Detail |", "|---|---|---|---|"]
    for c in checks:
        L.append(f"| {c['item']} | {c['check']} | {c['result']} | {c['detail']} |")
    L += ["", "## What was assumed", ""] + [f"- {x}" for x in assumed or ["nothing"]]
    L += ["", "Rules from the NCC Housing Provisions, AS 2047, AS 4055, AS 1288 and AS 3959 as simplified in data/rules.yaml. "
          "Check them against the current editions. The builder or designer supplies the wind class, BAL and energy values. "
          "Check measure on site before ordering."]
    Path(p).write_text("\n".join(L) + "\n")


def _frame_lines(f, x, y_floor, s):
    """Rectangles and dividers for one frame in drawing units (mm * s), y up from the floor."""
    t = RULES["range"]["types"][f["type"]]
    x0, y0 = x, y_floor + f["sill_mm"] * s
    x1, y1 = x0 + f["w_mm"] * s, y0 + f["h_mm"] * s
    lines = [("frame", (x0, y0, x1, y1))]
    ytop0 = y0
    if t.get("transom"):
        ytop0 = y1 - (y1 - y0) * t["top_share"]
        lines.append(("sash", (x0, ytop0, x1, ytop0)))
    n = t["lights"]
    for k in range(1, n):
        xm = x0 + (x1 - x0) * k / n
        lines.append(("sash", (xm, ytop0, xm, y1)))
    lw = (x1 - x0) / n
    for k in _opening_lights(f["type"], n, t["opening"]):
        lines += _notation(f["type"], x0 + k * lw, ytop0, x0 + (k + 1) * lw, y1, k, n)
    return lines


def _opening_lights(typ, n, opening):
    """Which lights open, counted from the left."""
    if opening <= 0:
        return []
    if opening >= n:
        return list(range(n))
    if n == 3 and opening == 2:
        return [0, 2]
    return [0] if typ.startswith("sliding") else [n - 1]


def _notation(typ, a0, b0, a1, b1, k, n):
    """The opening symbol drawn in one light (elevation from outside): lines meet at the hinge side,
    arrows show sliding, horizontal lines show louvres. y runs up."""
    w, h = a1 - a0, b1 - b0
    mx, my = (a0 + a1) / 2, (b0 + b1) / 2
    pad = min(w, h) * 0.08
    if typ in ("awning", "awning_bank"):                      # hinged at the top
        return [("open", (a0 + pad, b0 + pad, mx, b1 - pad)), ("open", (a1 - pad, b0 + pad, mx, b1 - pad))]
    if typ.startswith("casement") or typ == "hinged_door":    # hinged at the side: left light hinges left, else right
        hx = a0 + pad if (k < n / 2 or n == 1) else a1 - pad
        ox = a1 - pad if hx < mx else a0 + pad
        return [("open", (ox, b0 + pad, hx, my)), ("open", (ox, b1 - pad, hx, my))]
    if typ == "double_hung":
        return [("open", (mx, b0 + h * 0.2, mx, b1 - h * 0.2)), ("open", (mx, b1 - h * 0.2, mx - w * 0.08, b1 - h * 0.3)),
                ("open", (mx, b1 - h * 0.2, mx + w * 0.08, b1 - h * 0.3))]
    if typ == "louvre":
        return [("open", (a0 + pad, b0 + h * i / 8, a1 - pad, b0 + h * i / 8)) for i in range(1, 8)]
    if typ == "bifold_door":
        return [("open", (a0 + pad, b0 + pad, mx, b1 - pad)), ("open", (mx, b1 - pad, a1 - pad, b0 + pad))]
    if typ.startswith("sliding") or typ == "stacker_door":   # arrow across the sliding light
        d = 1 if k == 0 else -1
        ya = b0 + h * 0.45
        tip = mx + d * w * 0.3
        return [("open", (mx - d * w * 0.3, ya, tip, ya)), ("open", (tip, ya, tip - d * w * 0.1, ya + h * 0.05)),
                ("open", (tip, ya, tip - d * w * 0.1, ya - h * 0.05))]
    return []


def _elevation_drawings(o: Path, frames, head, path=None, rev="DRAFT", with_elevations=True):
    """One PDF page per elevation (frames drawn on the fixed line) plus one shop drawing per frame."""
    import pymupdf
    doc = pymupdf.open()
    by_el = {}
    for f in frames:
        by_el.setdefault(f.get("elevation") or "Elevation", []).append(f)
    for el, fs in (by_el.items() if with_elevations else []):
        pg = doc.new_page(width=1190, height=842)
        pg.insert_text((40, 50), f"{el} elevation: frames placed on the fixed lines (draft)", fontsize=16)
        levels = sorted({f["level"] for f in fs}, key=lambda l: min((g["page"] or 0, g["box"][1] if g.get("box") else 0) for g in fs if g["level"] == l))
        s = 0.06
        base = 760
        lvl_y = {}
        for i, lv in enumerate(sorted(levels, key=lambda l: 0 if "ground" in l.lower() else 1)):
            lvl_y[lv] = base - i * 3000 * s * 1.1
        for lv, yf in lvl_y.items():
            pg.draw_line((40, yf), (1150, yf), color=(0, 0, 0), width=1.2)
            pg.insert_text((44, yf - 4), f"{lv} floor", fontsize=8)
            yh = yf - head * s
            pg.draw_line((40, yh), (1150, yh), color=(0.9, 0.4, 0.1), width=0.8, dashes="[4 3] 0")
            pg.insert_text((44, yh - 4), f"head line {head}", fontsize=8, color=(0.9, 0.4, 0.1))
        xs = {}
        for f in fs:
            xs.setdefault(f["level"], []).append(f)
        for lv, row in xs.items():
            row.sort(key=lambda f: (f["box"][0] if f.get("box") else 0))
            x = 140
            for f in row:
                yf = lvl_y[lv]
                for kind, (a0, b0, a1, b1) in _frame_lines(f, x, 0, s):
                    ya, yb = yf - b0, yf - b1
                    if kind == "frame":
                        pg.draw_rect(pymupdf.Rect(a0, yb, a1, ya), color=(0.12, 0.39, 0.85), width=1.4)
                    else:
                        pg.draw_line((a0, ya), (a1, yb), color=(0.12, 0.39, 0.85), width=0.7)
                pg.insert_text((x, yf - (f["sill_mm"] + f["h_mm"]) * s - 6), f"{f['tag']} {f['w_mm']}x{f['h_mm']}", fontsize=7)
                x += f["w_mm"] * s + 40
        pg.insert_text((40, 820), "Draft by Claude from the builder's drawings. Not for construction until a person checks it.", fontsize=8)
    # the frames drawn into the builder's own elevation, at the drawing's scale
    pages = {p["n"]: p for p in load(o / "read" / "pages.json", {"pages": []})["pages"]}
    for n in (sorted({f["page"] for f in frames if f.get("page") and f.get("box")}) if with_elevations else []):
        fs = [f for f in frames if f.get("page") == n and f.get("box")]
        k = _mm_per_px(o, n)
        if not k or n not in pages:
            continue
        xs0 = min(f["box"][0] for f in fs) - 150
        ys0 = min(f["box"][1] for f in fs) - 150
        xs1 = max(f["box"][2] for f in fs) + 150
        ys1 = max(f["box"][3] for f in fs) + 150
        pg = doc.new_page(width=1190, height=842)
        pg.insert_text((40, 46), f"Frames drawn into the builder's {fs[0].get('elevation') or ''} elevation (draft)", fontsize=16)
        sc = min(1110 / (xs1 - xs0), 700 / (ys1 - ys0))
        R = pymupdf.Rect(40, 80, 40 + (xs1 - xs0) * sc, 80 + (ys1 - ys0) * sc)
        from PIL import Image
        im = Image.open(pages[n]["png"]).convert("RGB").crop((int(xs0), int(ys0), int(xs1), int(ys1)))
        im = Image.blend(im, Image.new("RGB", im.size, "white"), 0.45)
        tmp = o / "read" / f"_el{n}.png"
        im.save(tmp)
        pg.insert_image(R, filename=str(tmp))
        for f in fs:
            bx0, by0, bx1, by1 = f["box"]
            # head at the top of the drawn opening; size from the frame, at the drawing's scale
            X0 = R.x0 + (bx0 - xs0) * sc
            Y0 = R.y0 + (by0 - ys0) * sc
            fw, fh = f["w_mm"] / k * sc, f["h_mm"] / k * sc
            pg.draw_rect(pymupdf.Rect(X0, Y0, X0 + fw, Y0 + fh), color=(0.12, 0.39, 0.85), width=2)
            t = RULES["range"]["types"][f["type"]]
            if t.get("transom"):
                yt = Y0 + fh * t["top_share"]
                pg.draw_line((X0, yt), (X0 + fw, yt), color=(0.12, 0.39, 0.85), width=1)
            for j in range(1, t["lights"]):
                xm = X0 + fw * j / t["lights"]
                pg.draw_line((xm, Y0), (xm, Y0 + (fh * t["top_share"] if t.get("transom") else fh)), color=(0.12, 0.39, 0.85), width=1)
            pg.insert_text((X0, Y0 - 4), f"{f['tag']} {f['w_mm']}x{f['h_mm']}", fontsize=7, color=(0.12, 0.39, 0.85))
        pg.insert_text((40, 820), f"Blue: {CO_NAME} frames at true size on the builder's drawing. Grey: the builder's drawing. Draft until a person checks it.", fontsize=8)
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    for f in frames:
        pg = doc.new_page(width=842, height=595)
        t = RULES["range"]["types"][f["type"]]
        pg.insert_text((40, 46), f"Shop drawing {f['tag']}: {f['type'].replace('_', ' ')}", fontsize=15)
        pg.insert_text((40, 64), f"{f['series']}   {f['w_mm']} x {f['h_mm']} mm   qty {f['qty']}", fontsize=10)
        sc = min(330 / f["w_mm"], 380 / f["h_mm"])
        X, Y = 90, 500
        fw, fh = f["w_mm"] * sc, f["h_mm"] * sc
        pg.draw_rect(pymupdf.Rect(X, Y - fh, X + fw, Y), color=(0, 0, 0), width=2)
        pg.draw_rect(pymupdf.Rect(X + 5, Y - fh + 5, X + fw - 5, Y - 5), color=(0.4, 0.4, 0.4), width=0.5)
        top0 = Y - fh
        top1 = Y - fh * t["top_share"] if t.get("transom") else Y
        if t.get("transom"):
            pg.draw_line((X, top1), (X + fw, top1), color=(0, 0, 0), width=1.4)
            pg.insert_text((X + fw / 2 - 8, (top1 + Y) / 2), "FG", fontsize=8)
        n = t["lights"]
        for k in range(n):
            x0 = X + fw * k / n
            x1 = X + fw * (k + 1) / n
            if k:
                pg.draw_line((x0, top0), (x0, top1), color=(0, 0, 0), width=1.4)
            opens = k < t["opening"] if f["type"] not in ("awning_bank",) else k < 2
            ft = f["type"]
            dash = "[3 3] 0"
            if not opens or ft == "fixed":
                pg.insert_text(((x0 + x1) / 2 - 8, (top0 + top1) / 2), "FG", fontsize=8)
            elif "casement" in ft or ft == "hinged_door":
                hinge_left = (k % 2 == 0)
                hx = x0 if hinge_left else x1
                ox = x1 if hinge_left else x0
                pg.draw_line((ox, top0), (hx, (top0 + top1) / 2), color=(0.3, 0.3, 0.3), width=0.6, dashes=dash)
                pg.draw_line((hx, (top0 + top1) / 2), (ox, top1), color=(0.3, 0.3, 0.3), width=0.6, dashes=dash)
            elif "awning" in ft:
                pg.draw_line((x0, top1), ((x0 + x1) / 2, top0), color=(0.3, 0.3, 0.3), width=0.6, dashes=dash)
                pg.draw_line(((x0 + x1) / 2, top0), (x1, top1), color=(0.3, 0.3, 0.3), width=0.6, dashes=dash)
            else:  # sliding: an arrow
                ym = (top0 + top1) / 2
                pg.draw_line(((x0 + x1) / 2 - 14, ym), ((x0 + x1) / 2 + 14, ym), color=(0, 0, 0), width=0.8)
                pg.draw_line(((x0 + x1) / 2 + 8, ym - 4), ((x0 + x1) / 2 + 14, ym), color=(0, 0, 0), width=0.8)
                pg.draw_line(((x0 + x1) / 2 + 8, ym + 4), ((x0 + x1) / 2 + 14, ym), color=(0, 0, 0), width=0.8)
        # dimensions
        pg.draw_line((X, Y + 18), (X + fw, Y + 18), color=(0.3, 0.3, 0.3), width=0.6)
        for xx in (X, X + fw):
            pg.draw_line((xx, Y + 12), (xx, Y + 24), color=(0.3, 0.3, 0.3), width=0.6)
        pg.insert_text((X + fw / 2 - 14, Y + 34), f"{f['w_mm']}", fontsize=9)
        pg.draw_line((X - 18, Y), (X - 18, Y - fh), color=(0.3, 0.3, 0.3), width=0.6)
        for yy in (Y, Y - fh):
            pg.draw_line((X - 24, yy), (X - 12, yy), color=(0.3, 0.3, 0.3), width=0.6)
        pg.insert_text((X - 58, Y - fh / 2), f"{f['h_mm']}", fontsize=9)
        # cut and glass tables
        pieces, glass = _cut_frame({**f, "qty": 1}, job.get("colour") or "Black", job)
        agg = {}
        for p_ in pieces:
            k_ = (p_["member"], p_["profile"], p_["length"])
            agg[k_] = agg.get(k_, 0) + 1
        y = 110
        pg.insert_text((470, y), "Cut list (one frame)", fontsize=10)
        y += 14
        pg.insert_text((470, y), "Member            Profile      Length   Qty", fontsize=8)
        for (mem, prof, L), c in sorted(agg.items()):
            y += 12
            pg.insert_text((470, y), f"{mem:<17} {prof:<12} {L:<8} {c}", fontsize=8)
        y += 22
        pg.insert_text((470, y), "Glass (one frame)", fontsize=10)
        for g in glass:
            y += 12
            pg.insert_text((470, y), f"{g['w']} x {g['h']}  {g['spec']}", fontsize=8)
        y += 22
        info = [f"Room: {f.get('room') or '-'}", f"Glass spec: {f.get('glass') or job.get('glass') or 'Clear'}",
                f"Extras: {', '.join(f.get('extras', [])) or 'none'}",
                f"Sill {f.get('sill_mm')} / head {f.get('head_mm')}" if f.get("sill_mm") else "Sill: from the drawing",
                f"Colour: {job.get('colour') or 'Black'}"]
        if f.get("why_width"):
            info.append(f"Why this width: {f['why_width']}")
        for line in info:
            pg.insert_text((470, y), line, fontsize=8)
            y += 12
        # title block
        pg.draw_rect(pymupdf.Rect(470, 520, 802, 575), color=(0, 0, 0), width=0.8)
        pg.insert_text((478, 536), COMPANY, fontsize=10)
        pg.insert_text((478, 550), f"Job: {o.name}   Tag {f['tag']}   Rev {rev}", fontsize=8)
        pg.insert_text((478, 566), "Drawn by Claude. Checked by: ________   Approved: ________", fontsize=8)
        pg.insert_text((40, 580), "Check measure on site before ordering. Not for manufacture until a person approves it.", fontsize=7)
    for pg in doc:
        pg.insert_text((1000 if pg.rect.width > 1000 else 680, 30), f"Rev {rev}", fontsize=10)
    p = path or (o / "result" / "design drawings.pdf")
    doc.save(p)
    return str(p)


def _dxf(o: Path, frames, head, path=None, rev="DRAFT"):
    import ezdxf
    doc = ezdxf.new(units=4)  # mm
    for name, col in [(f"{LP}-FRAME", 5), (f"{LP}-SASH", 4), (f"{LP}-OPENING", 3), (f"{LP}-HEADLINE", 30), (f"{LP}-TEXT", 7), (f"{LP}-FLOOR", 8)]:
        doc.layers.add(name, color=col)
    msp = doc.modelspace()
    y_off = 0
    for el in sorted({f.get("elevation") or "Elevation" for f in frames}):
        fs = [f for f in frames if (f.get("elevation") or "Elevation") == el]
        lvls = sorted({f["level"] for f in fs}, key=lambda l: 0 if "ground" in l.lower() else 1)
        for i, lv in enumerate(lvls):
            yf = y_off + i * 3300
            msp.add_line((0, yf), (20000, yf), dxfattribs={"layer": f"{LP}-FLOOR"})
            msp.add_line((0, yf + head), (20000, yf + head), dxfattribs={"layer": f"{LP}-HEADLINE"})
            x = 1000
            for f in sorted([f for f in fs if f["level"] == lv], key=lambda f: f["box"][0] if f.get("box") else 0):
                for kind, (a0, b0, a1, b1) in _frame_lines(f, x, yf, 1):
                    if kind == "frame":
                        msp.add_lwpolyline([(a0, b0), (a1, b0), (a1, b1), (a0, b1)], close=True, dxfattribs={"layer": f"{LP}-FRAME"})
                    else:
                        msp.add_line((a0, b0), (a1, b1), dxfattribs={"layer": f"{LP}-OPENING" if kind == "open" else f"{LP}-SASH"})
                msp.add_text(f"{f['tag']} {f['w_mm']}x{f['h_mm']}", height=120,
                             dxfattribs={"layer": f"{LP}-TEXT"}).set_placement((x, yf + f["head_mm"] + 150))
                x += f["w_mm"] + 800
        msp.add_text(f"{el} ELEVATION (DRAFT)", height=250, dxfattribs={"layer": f"{LP}-TEXT"}).set_placement((0, y_off - 600))
        y_off += 3300 * len(lvls) + 3000
    p = path or (o / "result" / "design.dxf")
    doc.saveas(p)
    return str(p)


# ---------------------------------------------------------------- build: the three outputs
def _cut_frame(r, colour, job):
    """Every cut piece and glass pane for one schedule row (all of its qty)."""
    cut = _cut_rules(r["type"])
    t = RULES["range"]["types"][r["type"]]
    W, H, q = r["w_mm"], r["h_mm"], r["qty"]
    n, opening = t["lights"], t["opening"]
    pieces, panes = [], []

    def add(member, profile, length, count):
        pieces.extend([{"tag": r["tag"], "member": member, "profile": profile, "length": int(round(length))}] * (count * q))

    for m in cut["frame_members"]:
        add(m["name"], m["profile"], (W if m["along"] == "W" else H) - m["less"], m["count"])
    inner_w, inner_h = W - cut["sash_deduct_w"], H - cut["sash_deduct_h"]
    top_h = inner_h * t["top_share"] if t.get("transom") else inner_h
    if t.get("transom"):
        add("transom", cut["mullion"]["profile"], W - cut["mullion"]["less"], 1)
    if n > 1:
        add("mullion", cut["mullion"]["profile"], (H * t["top_share"] if t.get("transom") else H) - cut["mullion"]["less"], n - 1)
    light_w = inner_w / n
    for m in cut["sash_members"]:
        add(m["name"], m["profile"], light_w if m["along"] == "sash_w" else top_h, m["count"] * opening)
    spec = r.get("glass") or job.get("glass") or "Clear"
    face, bite = cut["sash_face_mm"], cut["glass_bite_mm"]
    for k in range(n):
        panes.append((light_w, top_h))
    if t.get("transom"):
        panes.append((inner_w, inner_h - top_h))
    glass = [{"tag": r["tag"], "w": int(round(pw - 2 * face + 2 * bite)), "h": int(round(ph - 2 * face + 2 * bite)),
              "qty": q, "spec": spec} for pw, ph in panes]
    return pieces, glass


def cmd_build(a):
    """From the final schedule (takeoff or design), write the three outputs for one revision:
    the DXF, the shop drawings PDF, and the cut list workbook with the total cost and supplier orders."""
    o = Path(a.out)
    sch = load(o / "result" / "schedule.final.json")
    if not sch:
        out({"status": "not_ready", "detail": "no final schedule: run takeoff or design first"})
        return
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    colour = a.colour or job.get("colour") or "Black"
    rev = a.rev or "DRAFT"
    rd = o / "result" / f"rev {rev}"
    if list(rd.glob("cut list*.xlsx")) and not a.again:
        out({"status": "rev_exists", "detail": f"revision {rev} is already built: use a new revision code, or --again to redo it"})
        return
    rd.mkdir(parents=True, exist_ok=True)
    rows = [r for r in sch["rows"] if r.get("type") and r.get("w_mm") and r.get("qty")]
    skipped = [r["tag"] for r in sch["rows"] if r not in rows]
    for r in rows:
        r.setdefault("sill_mm", 0)
        r["level"] = r.get("level") or "All frames"
        r["elevation"] = r.get("elevation") or "Schedule"
        r.setdefault("head_mm", r["sill_mm"] + r["h_mm"])
        r.setdefault("series", _wind(job.get("wind_class"))["series"])
    pieces, glass = [], []
    for r in rows:
        p_, g_ = _cut_frame(r, colour, job)
        pieces += p_
        glass += g_
    # nest each profile into stock lengths: longest first, first bar it fits
    stock, kerf = RULES["cut"]["stock_length_mm"], RULES["cut"]["saw_kerf_mm"]
    bars, too_long = {}, []
    for p in sorted(pieces, key=lambda p: -p["length"]):
        stock = _stock_for(p["profile"])
        if p["length"] > stock:
            too_long.append(p)
            continue
        lst = bars.setdefault(p["profile"], [])
        for b in lst:
            if b["left"] >= p["length"] + kerf:
                b["cuts"].append(p)
                b["left"] -= p["length"] + kerf
                break
        else:
            lst.append({"cuts": [p], "left": stock - p["length"] - kerf})
    stock = RULES["cut"]["stock_length_mm"]
    # costing (demo prices)
    cost_rows = []
    for r in rows:
        g_m2 = sum(g["w"] * g["h"] / 1e6 for g in glass if g["tag"] == r["tag"])
        prof_m = sum(p["length"] for p in pieces if p["tag"] == r["tag"]) / 1000 / r["qty"]
        spec = next((g["spec"] for g in glass if g["tag"] == r["tag"]), "Clear")
        each = (PRICES["per_frame_base"][r["type"]] + g_m2 * PRICES["per_m2_glass"].get(spec, PRICES["per_m2_glass"]["Clear"])
                + prof_m * PRICES["per_m_profile"] + PRICES["labour_per_frame"]
                + sum(PRICES["extras"].get(e, 0) for e in r.get("extras", [])))
        sell = each * (1 + PRICES["margin"])
        cost_rows.append([r["tag"], r["type"].replace("_", " "), r["w_mm"], r["h_mm"], r["qty"], spec,
                          ", ".join(r.get("extras", [])), round(each, 2), round(sell, 2), round(sell * r["qty"], 2)])
    total = round(sum(c[-1] for c in cost_rows), 2)
    cost = round(sum(c[-3] * c[4] for c in cost_rows), 2)
    orders = [[f"{prof} {colour}", f"{_stock_for(prof)} mm length", len(lst), "lengths"] for prof, lst in sorted(bars.items())]
    gsum = {}
    for g in glass:
        gsum[g["spec"]] = gsum.get(g["spec"], 0) + g["w"] * g["h"] / 1e6 * g["qty"]
    orders += [[f"Glass, {spec}", "cut to the Glass tab", round(m2, 2), "m2"] for spec, m2 in gsum.items()]
    for e in sorted({e for r in rows for e in r.get("extras", [])}):
        orders.append([e, "", sum(r["qty"] for r in rows if e in r.get("extras", [])), "each"])
    sup = RULES["cut"].get("suppliers") or {}
    if sup:                                  # who each line is ordered from, grouped by supplier
        def who(item):
            if item.startswith("Glass"):
                return RULES["cut"].get("glass_supplier", "")
            return sup.get(item.split(" ")[0], "")
        orders = sorted(([who(o[0])] + o for o in orders), key=lambda o: o[0])
    xlsx = rd / f"cut list rev {rev}.xlsx"
    _workbook(xlsx, rev, colour, cost_rows, total, cost, bars, stock, glass, orders, sch, too_long)
    # drawings
    head = sch.get("head_line_mm") or max((r["head_mm"] for r in rows), default=2100)
    pdf = _elevation_drawings(o, rows, head, rd / f"shop drawings rev {rev}.pdf", rev, with_elevations=sch.get("source") == "design")
    dxf = _dxf(o, rows, head, rd / f"frames rev {rev}.dxf", rev)
    dwg, dwg_note = _to_dwg(dxf)
    save(rd / "schedule.json", {**sch, "colour": colour, "total_ex_gst": total})
    save(rd / "quote-inputs.json", {"rev": rev, "rows": rows, "cost_rows": cost_rows, "total": total, "colour": colour,
                                    "sch": {k: sch.get(k) for k in ("wind_class", "series", "source")}})   # step 7 reads this
    waste = sum(b["left"] for lst in bars.values() for b in lst)
    used = sum(p["length"] for p in pieces)
    out({"status": "ok", "revision": rev, "frames": sum(r["qty"] for r in rows), "skipped_rows": skipped,
         "lengths": {k: len(v) for k, v in bars.items()}, "offcut_share": round(waste / max(1, waste + used), 3),
         "too_long_for_stock": [f"{p['tag']} {p['member']} {p['length']}" for p in too_long],
         "glass_panes": sum(g["qty"] for g in glass), "total_ex_gst": total, "total_inc_gst": round(total * 1.1, 2),
         "colour": colour, "dwg_note": dwg_note, "opened": _open_file(pdf) if getattr(a, "open", False) else False,
         "next": "ask: a 3D render of the design (step 6), a quote (step 7), or both?",
         "files": {"cut_list_xlsx": str(xlsx), "shop_drawings_pdf": pdf, "dxf": dxf, "dwg": dwg}})


def _to_dwg(dxf):
    """DWG only when a converter is installed (ODA File Converter). Otherwise the DXF opens in AutoCAD."""
    import shutil
    if shutil.which("ODAFileConverter"):
        try:
            from ezdxf.addons import odafc
            dwg = str(Path(dxf).with_suffix(".dwg"))
            odafc.convert(dxf, dwg)
            return dwg, None
        except Exception as e:  # noqa
            return None, f"DWG conversion failed ({e}); the DXF opens in AutoCAD"
    return None, "no DWG converter on this computer; the DXF opens in AutoCAD as it is"


def _workbook(path, rev, colour, cost_rows, total, cost, bars, stock, glass, orders, sch, too_long):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="1F3A5F")

    def sheet(ws, header, rows):
        ws.append(header)
        for c in ws[ws.max_row]:
            c.font = Font(bold=True, color="FFFFFF")
            c.fill = hdr_fill
        for r in rows:
            ws.append(r)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(10, min(46, max(len(str(c.value or "")) for c in col) + 2))

    ws = wb.active
    ws.title = "Total cost"
    ws.append([f"{COMPANY}: cut list and cost, revision {rev}"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Source: {'takeoff of the supplied design' if sch.get('source') == 'takeoff' else 'designed from the builder drawings'}. Colour {colour}. Demo prices, AUD."])
    ws.append([])
    sheet(ws, ["Tag", "Type", "W mm", "H mm", "Qty", "Glass", "Extras", "Cost each", "Sell each", "Sell total"], cost_rows)
    ws.append([])
    ws.append(["Cost (ex GST)", "", "", "", "", "", "", "", "", cost])
    ws.append(["Total ex GST", "", "", "", "", "", "", "", "", total])
    ws.append(["GST", "", "", "", "", "", "", "", "", round(total * 0.1, 2)])
    ws.append(["Total inc GST", "", "", "", "", "", "", "", "", round(total * 1.1, 2)])
    for r in ws.iter_rows(min_row=ws.max_row - 3):
        r[0].font = Font(bold=True)
        r[-1].font = Font(bold=True)
    ws.append([])
    ws.append(["Claude works the figures out. A person checks them and signs off. Check measure on site before ordering."])
    cl = wb.create_sheet("Cut list")
    rows = []
    for prof, lst in sorted(bars.items()):
        for i, b in enumerate(lst, start=1):
            for c in b["cuts"]:
                rows.append([prof, colour, f"{prof}-{i}", c["length"], c["tag"], c["member"], ""])
            rows.append([prof, colour, f"{prof}-{i}", "", "", "offcut", b["left"]])
    for p in too_long:
        rows.append([p["profile"], colour, "OVER STOCK", p["length"], p["tag"], p["member"], f"longer than {stock}"])
    sheet(cl, ["Profile", "Colour", "Length no.", "Cut mm", "Frame", "Member", "Offcut mm"], rows)
    gl = wb.create_sheet("Glass")
    sheet(gl, ["Frame", "Glass W mm", "Glass H mm", "Qty", "Spec", "Area m2"],
          [[g["tag"], g["w"], g["h"], g["qty"], g["spec"], round(g["w"] * g["h"] / 1e6 * g["qty"], 3)] for g in glass])
    so = wb.create_sheet("Supplier orders")
    sheet(so, (["Supplier"] if orders and len(orders[0]) == 5 else []) + ["Item", "Size", "Qty", "Unit"], orders)
    imgs = _product_images()
    if imgs:                                   # copy this job's pictures beside the workbook so the links travel with it
        import shutil
        pics = Path(path).parent / "product pictures"
        pics.mkdir(exist_ok=True)
        for typ in {r.get("type") for r in sch["rows"]} & set(imgs):
            shutil.copy(imgs[typ], pics / imgs[typ].name)
            imgs[typ] = pics / imgs[typ].name
    rel = lambda f: f"product pictures/{f.name}"
    sc = wb.create_sheet("Schedule")
    sheet(sc, ["Tag", "Kind", "Type", "W mm", "H mm", "Qty", "Room", "Glass", "Extras", "Notes", "Product picture"],
          [[r["tag"], r.get("kind"), r["type"], r["w_mm"], r["h_mm"], r["qty"], r.get("room", ""), r.get("glass", ""),
            ", ".join(r.get("extras", [])), r.get("notes", "") or "; ".join(r.get("flags", [])),
            imgs[r["type"]].name if r["type"] in imgs else ""] for r in sch["rows"]])
    for row in sc.iter_rows(min_row=2):                      # link each row to its product picture
        f = imgs.get(row[2].value)
        if f:
            row[10].hyperlink = rel(f)
            row[10].font = Font(color="1D4ED8", underline="single")
    if imgs:                                                 # the products on this job, with their pictures
        from openpyxl.drawing.image import Image as XLImage
        from PIL import Image
        import tempfile
        pr = wb.create_sheet("Products", 1)
        sheet(pr, ["Picture", "Product", "Code", "Frames on this job", "Picture file"], [])
        pr.column_dimensions["A"].width = 26
        tmp = Path(tempfile.mkdtemp())
        for i, typ in enumerate(dict.fromkeys(r["type"] for r in sch["rows"] if r.get("type")), start=2):
            name, code, _ = PRODUCT_INFO.get(typ, (typ, "?", ""))
            tags = ", ".join(r["tag"] for r in sch["rows"] if r.get("type") == typ)
            pr.append(["", name, code, tags, imgs[typ].name if typ in imgs else "no picture yet"])
            pr.row_dimensions[i].height = 135
            if typ in imgs:
                im = Image.open(imgs[typ]).convert("RGB"); im.thumbnail((175, 175))
                t = tmp / f"{typ}.png"; im.save(t)
                x = XLImage(str(t)); pr.add_image(x, f"A{i}")
                pr.cell(i, 5).hyperlink = rel(imgs[typ])
                pr.cell(i, 5).font = Font(color="1D4ED8", underline="single")
        wb.save(path)
        return
    wb.save(path)


# ---------------------------------------------------------------- product images, 3D render, quote
COLOUR_RGB = {"Black": (0.02, 0.02, 0.02), "Monument": (0.11, 0.11, 0.115), "Woodland Grey": (0.24, 0.25, 0.24),
              "Surfmist": (0.86, 0.86, 0.82), "White": (0.92, 0.92, 0.92), "Silver": (0.6, 0.62, 0.64)}
MM_PER_PX = 25.4 / 150 * 100        # page renders are 150 dpi, drawings 1:100
SIDE = {"North": "front", "South": "back", "East": "left", "West": "right"}
IMG_DIR = ROOT / "data" / "product-images"
IMG_CSV = ROOT / "data" / "product-images.csv"


def _blender():
    """How to run tools/blender_scene.py here: Blender itself, or a Python with Blender's module (bpy)."""
    import shutil
    if os.environ.get("HF_BLENDER"):
        return [os.environ["HF_BLENDER"], "-b", "--factory-startup", "-P"]
    if os.environ.get("HF_BPY_PYTHON"):
        return [os.environ["HF_BPY_PYTHON"]]
    for c in [shutil.which("blender"), "/Applications/Blender.app/Contents/MacOS/Blender",
              *sorted(Path("/Applications").glob("Blender*.app/Contents/MacOS/Blender"), reverse=True),
              *sorted(Path("C:/Program Files/Blender Foundation").glob("Blender*/blender.exe"), reverse=True)]:
        if c and Path(c).exists():
            return [str(c), "-b", "--factory-startup", "-P"]
    return None


def _run_blender(scene, path):
    import subprocess
    save(path, scene)
    cmd = _blender()
    if not cmd:
        return False, "Blender is not installed. It is free from blender.org; install it and run this again."
    r = subprocess.run(cmd + [str(ROOT / "tools" / "blender_scene.py"), "--", str(path)], capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        return False, (r.stderr or r.stdout)[-800:]
    return True, ""


def _frame3d(r, tag=None):
    t = RULES["range"]["types"][r["type"]]
    return {"tag": tag or r["tag"], "type": r["type"], "w": r["w_mm"] / 1000, "h": r["h_mm"] / 1000,
            "lights": t["lights"], "opening": t["opening"], "transom": bool(t.get("transom")), "top_share": t.get("top_share", 0.7),
            "obscure": "obsc" in (r.get("glass") or "").lower(), "door": PRODUCT_INFO.get(r["type"], ("", "", "window"))[2] == "door"}


def _product_images():
    """type -> image file, from data/product-images.csv (swap in your own product photos there)."""
    if not IMG_CSV.exists():
        return {}
    with open(IMG_CSV) as fh:
        return {row["type"]: IMG_DIR / row["image"] for row in csv.DictReader(fh) if (IMG_DIR / row["image"]).exists()}


def cmd_product_images(a):
    """Render one picture of every product in the range (demo pictures: a business swaps in its own photos),
    and write data/product-images.csv, which the cut list and the quote read."""
    sizes = {"door": (1800, 2100), "window": (1200, 1200)}
    frames = []
    for typ, t in RULES["range"]["types"].items():
        name, code, fam = PRODUCT_INFO.get(typ, (typ, "?", "window"))
        w, h = sizes[fam]
        if typ in ("stacker_door", "bifold_door"): w = 3000
        if typ in ("awning_bank", "sliding"): w = 1800
        if t.get("transom"): h = 1800
        w, h = max(t["min_w"], min(w, t["max_w"])), max(t["min_h"], min(h, t["max_h"]))
        frames.append(_frame3d({"type": typ, "w_mm": w, "h_mm": h, "tag": typ}))
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    ok, err = _run_blender({"mode": "products", "colour": COLOUR_RGB.get(a.colour, COLOUR_RGB["Black"]), "frames": frames,
                            "out": str(IMG_DIR), "size": [700, 700], "samples": a.samples}, IMG_DIR / "scene.json")
    if not ok:
        out({"status": "no_blender" if "not installed" in err else "error", "detail": err})
        return
    with open(IMG_CSV, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["type", "code", "name", "image"])
        for f in frames:
            n, c, _ = PRODUCT_INFO.get(f["type"], (f["type"], "?", ""))
            w.writerow([f["type"], c, n, f"{f['type']}.png"])
    out({"status": "ok", "images": len(frames), "folder": str(IMG_DIR), "csv": str(IMG_CSV)})


NORMAL = {"North": (0, 1), "South": (0, -1), "East": (1, 0), "West": (-1, 0)}
ROT = {(0, 1): math.pi, (0, -1): 0.0, (1, 0): math.pi / 2, (-1, 0): -math.pi / 2}
RIGHT = {(0, 1): (-1, 0), (0, -1): (1, 0), (1, 0): (0, 1), (-1, 0): (0, -1)}   # viewer's right, looking at that face


def _massing(o):
    """read/massing.json in metres: x east, y north, z up from the lowest ground. None if it was not read."""
    m = load(o / "read" / "massing.json", {})
    if not m.get("volumes"):
        return None
    s = MM_PER_PX / 1000
    sol = [v for v in m["volumes"] if not v.get("void")]
    U0, V0 = min(v["box"][0] for v in sol), max(v["box"][3] for v in sol)
    vols = []
    for v in m["volumes"]:
        u0, v0, u1, v1 = v["box"]
        vols.append({"name": v["name"], "x0": round((u0 - U0) * s, 3), "x1": round((u1 - U0) * s, 3),
                     "y0": round((V0 - v1) * s, 3), "y1": round((V0 - v0) * s, 3),
                     "z0": v.get("z0_mm", 0) / 1000, "z1": v["z1_mm"] / 1000, "wall": v.get("wall", "brick"),
                     "roof": v.get("roof"), "void": bool(v.get("void"))})
    return {"src": m, "vols": vols, "U0": U0, "V0": V0, "s": s,
            "levels": {k: val / 1000 for k, val in (m.get("levels") or {}).items()},
            "plan_levels": m.get("plan_levels", {}),
            "box": [min(v["x0"] for v in vols if not v["void"]), max(v["x1"] for v in vols if not v["void"]),
                    min(v["y0"] for v in vols if not v["void"]), max(v["y1"] for v in vols if not v["void"])]}


def _solid(M, x, y, z):
    inside = lambda v: v["x0"] < x < v["x1"] and v["y0"] < y < v["y1"] and v["z0"] <= z < v["z1"]
    return any(inside(v) for v in M["vols"] if not v["void"]) and not any(inside(v) for v in M["vols"] if v["void"])


def _faces(M):
    """Every side of every volume (and of every void, facing into it): (normal, plane, lo, hi, z0, z1)."""
    out = []
    for v in M["vols"]:
        g = -1 if v["void"] else 1
        out += [((0, g), v["y1"], v["x0"], v["x1"], v["z0"], v["z1"]), ((0, -g), v["y0"], v["x0"], v["x1"], v["z0"], v["z1"]),
                ((g, 0), v["x1"], v["y0"], v["y1"], v["z0"], v["z1"]), ((-g, 0), v["x0"], v["y0"], v["y1"], v["z0"], v["z1"])]
    return out


def _outside_wall(M, n, plane, t, z):
    """True where this face is a real outside wall at point t: building behind it, open air in front."""
    pt = lambda d: (plane + d * n[0], t) if n[0] else (t, plane + d * n[1])
    return _solid(M, *pt(-0.05), z) and not _solid(M, *pt(0.05), z)


def _put(n, plane, t_left, z, inset=0.05):
    """A frame's placement: its bottom corner on the viewer's left, a little back from the wall face."""
    r = RIGHT[n]
    if n[0]:
        loc = [plane - n[0] * inset, t_left, z]
    else:
        loc = [t_left, plane - n[1] * inset, z]
    return {"loc": [round(c, 3) for c in loc], "rot": ROT[n]}


def _place_on_elevation(M, r, z, w, h):
    el = M["src"].get("elevations", {}).get(r["elevation"])
    n = NORMAL.get(r["elevation"])
    if not el or not n or not r.get("box"):
        return None
    X0, X1, Y0, Y1 = M["box"]
    rt = RIGHT[n]
    left_end = {(0, 1): X1, (0, -1): X0, (1, 0): Y0, (-1, 0): Y1}[n]
    d = rt[0] + rt[1]
    along = (r["box"][0] - el["left_px"]) * M["s"]
    t_left = left_end + d * along
    tc, zc = t_left + d * w / 2, z + h / 2
    best = None
    for fn, plane, lo, hi, z0, z1 in _faces(M):
        if fn == n and lo <= tc <= hi and z0 <= zc < z1 and _outside_wall(M, n, plane, tc, zc):
            if best is None or plane * (n[0] + n[1]) > best * (n[0] + n[1]):
                best = plane
    return _put(n, best, t_left, z) if best is not None else None


def _place_on_plan(M, mark, z, w, h):
    """A takeoff has the frame's tag on the plan: put it on the nearest outside wall at that level."""
    u, v = (mark["box"][0] + mark["box"][2]) / 2, (mark["box"][1] + mark["box"][3]) / 2
    px, py = (u - M["U0"]) * M["s"], (M["V0"] - v) * M["s"]
    zc, best = z + h / 2, None
    bw, bh = mark["box"][2] - mark["box"][0], mark["box"][3] - mark["box"][1]
    upright = bh > bw * 1.3            # a tag written up the page sits on a wall that runs up the page
    flat = bw > bh * 1.3
    for n, plane, lo, hi, z0, z1 in _faces(M):
        if not (z0 <= zc < z1) or hi - lo < w - 0.01 or (upright and not n[0]) or (flat and not n[1]):
            continue
        along, across = (py, px) if n[0] else (px, py)
        c = min(0.3, (hi - lo - w) / 2)                                 # keep clear of the corners where there's room
        t = min(max(along, lo + w / 2 + c), hi - w / 2 - c)
        if not _outside_wall(M, n, plane, t, zc):
            continue
        dist = math.hypot(across - plane, along - t)
        if best is None or dist < best[0]:
            best = (dist, n, plane, t)
    if not best or best[0] > 3.0:
        return None
    _, n, plane, t = best
    rt = RIGHT[n]
    return _put(n, plane, t - (rt[0] + rt[1]) * w / 2, z)


def _views(M, elevations):
    """Three photo views, plus a straight-on view of each elevation the frames came from, lined up with the drawing."""
    X0, X1, Y0, Y1 = M["box"]
    xc, yc = (X0 + X1) / 2, (Y0 + Y1) / 2
    top = max(v["z1"] for v in M["vols"]) + 2.5
    views = [
        {"name": "front corner", "file": "3D render.png", "loc": [X0 - 11, Y1 + 13, 1.6], "target": [xc, yc, 1.6], "lens": 24, "fit": True, "fill": 0.84},
        {"name": "other corner", "file": "3D render corner.png", "loc": [X1 + 9, Y1 + 13, 1.6], "target": [xc, yc, 1.6], "lens": 24, "fit": True, "fill": 0.84},
        {"name": "from above", "file": "3D render above.png", "loc": [X0 - 16, Y1 + 16, 15], "target": [xc, yc, 1.5], "lens": 28},
    ]
    s = M["s"]
    for name in elevations:
        el, n = M["src"].get("elevations", {}).get(name), NORMAL.get(name)
        if not el or not n or "ground_px" not in el:
            continue
        rt = RIGHT[n]
        d = rt[0] + rt[1]
        left_end = {(0, 1): X1, (0, -1): X0, (1, 0): Y0, (-1, 0): Y1}[n]
        extent = (X1 - X0) if n[1] else (Y1 - Y0)
        wm, hm = extent + 4, top + 1.0 + 1.0
        tc = left_end + d * (extent / 2)
        zc = -1.0 + hm / 2
        far = 40
        loc = [tc, Y1 + far, zc] if n == (0, 1) else [tc, Y0 - far, zc] if n == (0, -1) else \
            [X1 + far, tc, zc] if n == (1, 0) else [X0 - far, tc, zc]
        tgt = [tc, yc, zc] if n[1] else [xc, tc, zc]
        px_w, px_h = int(round(wm / s)), int(round(hm / s))
        crop = [int(el["left_px"] - 2 / s), int(el["ground_px"] - (hm - 1.0) / s), 0, 0]
        crop[2], crop[3] = crop[0] + px_w, crop[1] + px_h
        views.append({"name": name, "file": f"3D {name.lower()} elevation.png", "loc": loc, "target": tgt,
                      "ortho_scale": max(wm, hm), "size": [px_w, px_h], "page": el["page"], "crop": crop, "elevation": name})
    return views


def _side_by_side(o, rd, vw):
    """The builder's elevation over the model seen from the same side, at the same scale."""
    from PIL import Image, ImageDraw
    page = o / "read" / "pages" / f"p{vw['page']:02d}.png"
    rimg = rd / "3D" / vw["file"]
    if not page.exists() or not rimg.exists():
        return None
    a = Image.open(page).convert("RGB").crop(vw["crop"])
    b = Image.open(rimg).convert("RGB").resize(a.size)
    pad, lab = 30, 60
    W, H = a.width + 2 * pad, 2 * (a.height + lab) + 3 * pad
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    f = _font(30, True)
    d.text((pad, pad), f"The builder's drawing: {vw['elevation']} elevation (page {vw['page']})", fill=(20, 30, 40), font=f)
    im.paste(a, (pad, pad + lab))
    y2 = pad + lab + a.height + pad
    d.text((pad, y2), f"The 3D model, seen straight on from the same side, same scale", fill=(20, 30, 40), font=f)
    im.paste(b, (pad, y2 + lab))
    p = rd / "3D" / f"3D vs drawing {vw['elevation'].lower()}.png"
    im.save(p)
    return p


def _open_blender(blend):
    """Open the model in the Blender app (not in the background), so it can be orbited and looked through."""
    import subprocess, sys
    cmd = _blender()
    try:
        if cmd and len(cmd) > 1:          # a Blender app was found
            subprocess.Popen([cmd[0], str(blend)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            return True
        if sys.platform == "darwin":
            return subprocess.run(["open", "-a", "Blender", str(blend)]).returncode == 0
    except Exception:
        return False
    return False


def cmd_render(a):
    """Step 6: build the design in 3D in Blender and render it. The building is built from read/massing.json
    (its real shape off the plans and elevations); each frame sits on the wall the drawings put it on, at its
    designed size, type and colour. Writes result/rev <code>/3D/: renders, side-by-sides and design.blend."""
    o = Path(a.out)
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    if a.rev:
        sch, rd = load(o / "result" / f"rev {a.rev}" / "schedule.json"), o / "result" / f"rev {a.rev}"
    else:
        sch, rd = load(o / "result" / "schedule.final.json"), o / "result"
    if not sch:
        out({"status": "not_ready", "detail": "build the revision first (step 5)"})
        return
    M = _massing(o)
    if not M:
        return _render_boxes(a, o, job, sch, rd)
    colour = sch.get("colour") or job.get("colour") or "Black"
    marks = {m["n"]: m for m in (load(o / "read" / "marks.json", {}) or {}).get("marks", [])}
    rows = [r for r in sch["rows"] if r.get("type") and r.get("w_mm")]
    frames, missed, sides = [], [], set()
    for r in rows:
        f = _frame3d(r)
        mk = next((marks[n] for n in (r.get("marks") or []) if n in marks), None)
        lvl = r.get("level") if r.get("level") in M["levels"] else \
            (M["plan_levels"].get(str(mk["page"])) if mk else None) or "Ground"
        z = M["levels"].get(lvl, 0.15) + (r.get("sill_mm") or 0) / 1000
        pl = _place_on_elevation(M, r, z, f["w"], f["h"]) if r.get("elevation") in NORMAL else None
        if pl:
            sides.add(r["elevation"])
        elif mk:
            pl = _place_on_plan(M, mk, z, f["w"], f["h"])
        if not pl:
            missed.append(r["tag"])
            continue
        frames.append({**f, **pl})
    for oo in M["src"].get("other_openings", []):      # a garage door and the like: not ours, but the model needs it
        w, h = (oo["box"][2] - oo["box"][0]) * M["s"], (oo["box"][3] - oo["box"][1]) * M["s"]
        pl = _place_on_elevation(M, {"elevation": oo["elevation"], "box": oo["box"]}, 0.0, w, h)
        if pl:
            frames.append({"tag": oo["name"], "panel": True, "w": round(w, 3), "h": round(h, 3),
                           "driveway": oo.get("driveway_mm", 0) / 1000, **pl})
    views = _views(M, sorted(sides))
    scene = {"mode": "massing", "colour": COLOUR_RGB.get(colour, COLOUR_RGB["Black"]), "frames": frames,
             "volumes": M["vols"], "views": views, "out": str(rd / "3D"), "size": [1600, 1000], "samples": a.samples, "exposure": -0.3}
    ok, err = _run_blender(scene, rd / "3D" / "scene.json")
    if not ok:
        out({"status": "no_blender" if "not installed" in err else "error", "detail": err,
             "files": {"scene": str(rd / "3D" / "scene.json")}})
        return
    compare = [str(p) for p in (_side_by_side(o, rd, v) for v in views if v.get("crop")) if p]
    png, blend = rd / "3D" / "3D render.png", rd / "3D" / "design.blend"
    opened = []
    if a.open:
        if _open_file(png): opened.append("render")
        for c in compare:
            _open_file(Path(c)); opened.append("side by side")
        if _open_blender(blend): opened.append("Blender")
    out({"status": "ok", "frames": len(frames), "not_placed": missed, "colour": colour,
         "building": [v["name"] for v in M["vols"]], "unsure": M["src"].get("unsure", []),
         "checked_against": [f"{v['elevation']} elevation, page {v['page']}" for v in views if v.get("crop")],
         "note": "" if not missed else "frames with no position on a drawing are left out of the 3D (they are still on the cut list)",
         "opened": opened,
         "files": {"render": str(png), "render_corner": str(rd / "3D" / "3D render corner.png"),
                   "render_above": str(rd / "3D" / "3D render above.png"), "side_by_side": compare, "blend": str(blend)}})


def _render_boxes(a, o, job, sch, rd):
    """No massing read: a plain box building with the frames along its walls (the first version of step 6)."""

    colour = sch.get("colour") or job.get("colour") or "Black"
    dr = load(o / "read" / "design-read.json", {})
    floors = {lv["name"]: lv.get("floor_above_ground_mm", 0) / 1000 for lv in dr.get("levels", [])} or {"Ground": 0.15}
    rows = [r for r in sch["rows"] if r.get("type") and r.get("w_mm")]
    placed = [r for r in rows if r.get("box") and r.get("elevation") in SIDE]
    # each elevation's left edge, so frames land at their measured distance along the wall
    left = {}
    for r in placed:
        left[r["elevation"]] = min(left.get(r["elevation"], 1e9), r["box"][0])
    margin = 1.5
    frames, auto_x = [], {}
    for r in rows:
        f = _frame3d(r)
        lvl = r.get("level") or "Ground"
        f["z"] = floors.get(lvl, 0.15 if lvl == "Ground" else 3.0) + (r.get("sill_mm") or 0) / 1000
        if r in placed:
            f["side"] = SIDE[r["elevation"]]
            f["x"] = margin + (r["box"][0] - left[r["elevation"]]) * MM_PER_PX / 1000
        else:                       # a takeoff has no elevation positions: space them along the front wall
            f["side"] = "front"
            f["x"] = auto_x.get(lvl, margin)
            auto_x[lvl] = f["x"] + f["w"] + 1.0
        for _ in range(max(1, r.get("qty", 1)) if r not in placed else 1):
            frames.append(dict(f))
            if r not in placed and r.get("qty", 1) > 1:
                f["x"] = auto_x[lvl]; auto_x[lvl] += f["w"] + 1.0
    along = lambda sides: max([f["x"] + f["w"] for f in frames if f["side"] in sides] + [8 - margin]) + margin
    width, depth = along(("front", "back")), max(along(("left", "right")), 9.0)
    lv_names = sorted({f["z"] > 2 for f in frames})
    z_up = max(floors.values()) if len(floors) > 1 else 3.0
    levels = [{"name": "Ground", "z0": 0.15, "z1": z_up}]
    if any(f["z"] >= z_up - 0.05 for f in frames):
        levels.append({"name": "Upper", "z0": z_up, "z1": z_up + 2.75})
    scene = {"mode": "house", "colour": COLOUR_RGB.get(colour, COLOUR_RGB["Black"]), "frames": frames,
             "house": {"width": round(width, 2), "depth": round(depth, 2), "levels": levels, "roof_z": levels[-1]["z1"]},
             "out": str(rd / "3D"), "size": [1600, 1000], "samples": a.samples, "exposure": -0.3}
    ok, err = _run_blender(scene, rd / "3D" / "scene.json")
    if not ok:
        out({"status": "no_blender" if "not installed" in err else "error", "detail": err,
             "files": {"scene": str(rd / "3D" / "scene.json")}})
        return
    png = rd / "3D" / "3D render.png"
    out({"status": "ok", "frames": len(frames), "placed_from_elevations": len(placed), "colour": colour,
         "note": "" if len(placed) == len(rows) else "frames without a measured position are spaced along the front wall",
         "opened": _open_file(png) if a.open else False,
         "files": {"render": str(png), "render_corner": str(rd / "3D" / "3D render corner.png"), "blend": str(rd / "3D" / "design.blend")}})


def _company():
    return RULES.get("quote_company") or {}


def _img64(p, max_px=360):
    import base64, io
    from PIL import Image
    im = Image.open(p).convert("RGB")
    im.thumbnail((max_px, max_px))
    b = io.BytesIO(); im.save(b, "JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()


def _logo():
    """The business's own logo (data/<quote_company.logo>) when it has one, otherwise the plain mark."""
    f = CO.get("logo")
    if f and (ROOT / "data" / f).exists():
        import base64
        p = ROOT / "data" / f
        mime = {".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(p.suffix.lower(), "image/png")
        return f'<img src="data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}" alt="" style="height:40px;width:auto">'
    return LOGO_SVG


LOGO_SVG = ('<svg viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="19" fill="#0f7f8a"/>'
            '<rect x="11" y="10" width="18" height="20" rx="1.5" fill="none" stroke="#fff" stroke-width="2.4"/>'
            '<path d="M20 10v20M11 21h18" stroke="#fff" stroke-width="2.2"/>'
            '<path d="M6 31c5-3 9-3 14 0s9 3 14 0" fill="none" stroke="#fff" stroke-width="1.8" opacity=".85"/></svg>')


def _quote(o, rd, rev, rows, cost_rows, total, colour, job, sch, mode="2d"):
    """The customer quote (optional to send), in the style of our other quoting demos: a cover with the house
    in 3D, the design page, every frame with its picture and price, then next steps and acceptance.
    HTML from data/quote-template.html, printed to PDF. Step 6 (render) runs it again with the 3D pictures."""
    import html as _h
    from datetime import date, timedelta
    C = _company()
    imgs = _product_images()
    e = lambda v: _h.escape(str(v or ""))
    who = str(job.get("builder") or "the customer")
    name = who.split("(")[0].strip()
    email = who.split("(")[1].rstrip(")") if "(" in who else ""
    qno = f"Q-{(job.get('job') or o.name).upper()}-{rev}"
    today = date.today()
    sell = {c[0]: c for c in cost_rows}
    project = job.get("project") or ""
    short = project.split(",")[0] or "your project"
    d3 = rd / "3D"
    hero_p = d3 / "3D render.png"
    side_p = next(iter(sorted(d3.glob("3D vs drawing *.png"))), None) if d3.exists() else None
    corner_p = d3 / "3D render corner.png"
    used = list(dict.fromkeys(r["type"] for r in rows if r["type"] in imgs))
    two_d = _two_d_pictures(o, rd)
    hero_style, proj_style = "", ""
    if mode == "3d" and hero_p.exists():
        hero = _img64(hero_p, 1800)
        proj = _img64(corner_p if corner_p.exists() else hero_p, 1600)
        label, cap = "Your design in 3D", f" Every frame at its designed size and in {colour}, on the house as your drawings show it."
        lead = ("Here is the design we have put together: each opening sized from your plans, checked against the building "
                "code, and shown on the house in the colour you picked.")
    elif two_d:                              # the 2D version: the design drawn on the builder's drawings
        cover = _trim_title(two_d[0]) if "design check" in two_d[0].name else two_d[0]
        hero = proj = _img64(cover, 1800)
        hero_style = "background-size:contain;background-repeat:no-repeat;background-color:#fff;background-position:center 30%"
        proj_style = "object-fit:contain;background:#fff;padding:3mm"
        label, cap = "Your design on the drawings", " Every frame drawn to size on your drawings; the shop drawings come with this quote."
        lead = ("Here is the design we have put together: each opening sized from your plans, checked against the building "
                "code, and drawn onto your drawings.")
        side_p = None
    else:                                    # nothing to show yet: the products take the cover
        hero = _img64(imgs[used[0]], 1200) if used else ""
        proj = hero
        label, cap = "The range", " Run step 6 to see your design on the house in 3D."
        lead = "Here is every window and door, sized from your drawings and checked against the building code."
    inset = (f'<div class="inset"><img src="{_img64(side_p, 900)}"><span>Checked against your drawing, side by side</span></div>'
             if side_p else "")
    rng = ""
    for t in used[:4]:
        n = sum(r["qty"] for r in rows if r["type"] == t)
        rng += (f'<figure><img src="{_img64(imgs[t], 500)}"><figcaption>{e(PRODUCT_INFO.get(t, (t,))[0])}'
                f'<span>{n} on this job</span></figcaption></figure>')
    lines = ""
    for r in rows:
        c = sell[r["tag"]]
        img = f'<img src="{_img64(imgs[r["type"]], 160)}">' if r["type"] in imgs else ""
        pname = PRODUCT_INFO.get(r["type"], (r["type"],))[0]
        extras = ", ".join(r.get("extras", []))
        lines += (f'<tr><td class="pic">{img}</td><td><b>{e(r["tag"])}</b><br><span>{e(r.get("room", ""))}</span></td>'
                  f'<td>{e(pname)}<br><span>{e(r.get("glass") or c[5])}{", " + e(extras) if extras else ""}</span></td>'
                  f'<td class="n">{r["w_mm"]:,} x {r["h_mm"]:,}</td><td class="n">{r["qty"]}</td><td class="n">${c[-1]:,.2f}</td></tr>')
    tick = lambda items, mark: "".join(f"<li><i>{mark}</i><span>{e(x)}</span></li>" for x in items)
    included = [f"{sum(r['qty'] for r in rows)} frames, made to the sizes in this quote", f"Powder coat in {colour}",
                "Glass as listed, safety glass wherever the code needs it", "Flyscreens on opening sashes" if job.get("flyscreens") else "Hardware and locks",
                "Shop drawings for you to approve", "Check measure on site", "Delivery to site, Sydney metro"]
    excluded = ["Installation (your builder or our install team, quoted separately)", "Making good, flashings and sealing to the wall",
                "Security screens" if not job.get("security_screens") else "Removal of old windows", "Changes after shop drawings are signed",
                "Wind rating, bushfire level and energy values (from your builder or designer)"]
    fill_in = lambda xs: [x.format(frames=sum(r["qty"] for r in rows), colour=colour) for x in xs]
    if C.get("included"):
        included = fill_in(C["included"])
    if C.get("excluded"):
        excluded = fill_in(C["excluded"])
    gst = round(total * 0.1, 2)
    dep = C.get("deposit_pct", 30)
    series = sch.get("series") or ""
    tpl = (ROOT / "data" / "quote-template.html").read_text()
    company = C.get("name", CO_NAME)
    raw = {"hero_bg": hero, "project_img": proj, "inset": inset, "range": rng, "lines": lines,
           "included": tick(included, "✓"), "excluded": tick(excluded, "✕"),
           "logo": f'<div class="mark">{_logo()}<div><b>{e(company)}</b><span>{e(C.get("logo_caption", "Windows and doors"))}</span></div></div>',
           "logo_mark": _logo(), "hero_style": hero_style, "project_img_style": proj_style, "flow_class": "flow" if len(rows) > 11 else ""}
    fill = {
        "company": company, "tagline": C.get("tagline", ""), "abn": C.get("abn", ""),
        "phone": C.get("phone", ""), "email": C.get("email", ""), "address": C.get("address", ""),
        "quote_no": qno, "rev": rev, "date": today.strftime("%-d %B %Y"),
        "valid": (today + timedelta(days=C.get("valid_days", 30))).strftime("%-d %B %Y"),
        "client": name, "client_first": name.split()[0] if name else "there", "client_email": email,
        "project": project, "project_short": short, "colour": colour, "lead": lead,
        "project_label": label, "project_caption": cap,
        "frames": sum(r["qty"] for r in rows), "wind": sch.get("wind_class") or job.get("wind_class") or "",
        "wind_text": f"Rated for your wind class ({sch.get('wind_class') or job.get('wind_class')})" if (sch.get("wind_class") or job.get("wind_class")) else "Rated for your site's wind class",
        "series": series, "series_text": f"{series} series" if series else "our standard series",
        "glass": job.get("glass") or "Clear",
        "sub": f"${total:,.2f}", "gst": f"${gst:,.2f}", "total": f"${total + gst:,.2f}",
        "deposit_pct": dep, "balance_pct": 100 - dep,
        "deposit": f"${(total + gst) * dep / 100:,.2f}", "balance": f"${(total + gst) * (100 - dep) / 100:,.2f}",
        "source": "your drawings and our design" if sch.get("source") == "design" else "your window and door schedule",
    }
    for k, v in raw.items():
        tpl = tpl.replace("{{" + k + "}}", v)
    for k, v in fill.items():
        tpl = tpl.replace("{{" + k + "}}", _h.escape(str(v)))
    htm = rd / f"quote {qno}.html"
    htm.write_text(tpl)
    pdf = rd / f"quote {qno}.pdf"
    return (str(pdf) if _html_pdf(htm, pdf) else None), str(htm)


def _trim_title(p):
    """Drop the heading band at the top of a design-check picture, so the drawing itself fills the cover."""
    from PIL import Image
    im = Image.open(p).convert("RGB")
    t = Path(p).with_name(Path(p).stem + " (cover).png")
    im.crop((0, int(im.height * 0.09), im.width, im.height)).save(t)
    return t


def _two_d_pictures(o, rd):
    """The 2D pictures for a quote without 3D: the design drawn on the builder's elevation (design) or the
    marked-up plan (takeoff), then the first shop drawing."""
    out_dir = rd / "quote pictures"
    pics = []
    elev = sorted((o / "result").glob("design check *.png"))
    srcs = [("cover", elev[0]) if elev else ("cover", o / "result" / "takeoff - marked up.pdf"),
            ("frames", next(iter(sorted(rd.glob("shop drawings rev *.pdf"))), None))]
    for name, src in srcs:
        if not src or not Path(src).exists():
            continue
        if str(src).endswith(".png"):
            pics.append(Path(src)); continue
        try:
            import pymupdf
            out_dir.mkdir(exist_ok=True)
            p = out_dir / f"{name}.png"
            doc = pymupdf.open(src)
            pg = doc[2] if (name == "cover" and doc.page_count > 2) else doc[0]   # mark-up: page 1 is the list, then the plans
            pg.get_pixmap(dpi=130).save(p)
            if name == "cover":
                from PIL import Image
                im = Image.open(p)
                im.crop((int(im.width * .13), int(im.height * .04), int(im.width * .95), int(im.height * .67))).save(p)
                pics.append(p)
                continue
            from PIL import Image, ImageOps
            im = Image.open(p).convert("RGB")
            bb = ImageOps.invert(im).point(lambda v: 255 if v > 40 else 0).getbbox()   # trim the empty paper
            if bb:
                m = 30
                im.crop((max(0, bb[0] - m), max(0, bb[1] - m), min(im.width, bb[2] + m), min(im.height, bb[3] + m))).save(p)
            pics.append(p)
        except Exception:
            pass
    return pics


def cmd_quote(a):
    """Step 7: the customer quote (optional to send). --with-3d puts the step 6 renders on it; without it,
    the design on the builder's drawings and the shop drawings. Nothing is sent: a person sends it."""
    o = Path(a.out)
    rd = o / "result" / f"rev {a.rev}" if a.rev else o / "result"
    qi = load(rd / "quote-inputs.json", {})
    if not qi:
        out({"status": "not_ready", "detail": "build the revision first (step 5)"})
        return
    job = yaml.safe_load((o / "job.yaml").read_text()) if (o / "job.yaml").exists() else {}
    note = ""
    mode = "3d" if a.with_3d else "2d"
    if mode == "3d" and not (rd / "3D" / "3D render.png").exists():
        mode, note = "2d", "no 3D yet: run step 6 (render) first, then make the quote again with --with-3d"
    pdf, htm = _quote(o, rd, qi["rev"], qi["rows"], qi["cost_rows"], qi["total"], qi["colour"], job, qi["sch"], mode)
    out({"status": "ok", "pictures": mode, "note": note, "total_inc_gst": round(qi["total"] * 1.1, 2),
         "opened": _open_file(Path(pdf)) if (a.open and pdf) else False, "files": {"quote_pdf": pdf, "quote_html": htm}})


def _html_pdf(htm, pdf):
    """Print the quote with headless Chrome (already on most computers), which honours the print CSS."""
    import glob, shutil, subprocess
    cands = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             "C:/Program Files/Google/Chrome/Application/chrome.exe", "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"]
    cands += [shutil.which(x) for x in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")]
    cands += sorted(glob.glob("/opt/pw-browsers/chromium*/chrome-linux*/chrome"))
    for c in cands:
        if c and Path(c).exists():
            r = subprocess.run([c, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                                f"--print-to-pdf={pdf}", Path(htm).resolve().as_uri()], capture_output=True, timeout=120)
            if Path(pdf).exists() and Path(pdf).stat().st_size > 1000:
                return True
    return False


# ---------------------------------------------------------------- compare two revisions
def cmd_compare(a):
    o = Path(a.out)
    A = load(o / "result" / f"rev {a.old}" / "schedule.json")
    B = load(o / "result" / f"rev {a.new}" / "schedule.json")
    if not A or not B:
        out({"status": "not_found", "detail": "build both revisions first"})
        return
    ra = {r["tag"]: r for r in A["rows"]}
    rb = {r["tag"]: r for r in B["rows"]}
    changes = []
    for t in sorted(set(ra) | set(rb)):
        if t not in rb:
            changes.append(f"{t} removed")
        elif t not in ra:
            changes.append(f"{t} added: {rb[t]['type']} {rb[t]['w_mm']} x {rb[t]['h_mm']}")
        else:
            for k in ("type", "w_mm", "h_mm", "qty", "glass", "series"):
                if ra[t].get(k) != rb[t].get(k):
                    changes.append(f"{t} {k}: {ra[t].get(k)} -> {rb[t].get(k)}")
            if ra[t].get("extras") != rb[t].get("extras"):
                changes.append(f"{t} extras: {', '.join(ra[t].get('extras', [])) or 'none'} -> {', '.join(rb[t].get('extras', [])) or 'none'}")
    for k in ("colour", "total_ex_gst"):
        if A.get(k) != B.get(k):
            changes.append(f"{k.replace('_', ' ')}: {A.get(k)} -> {B.get(k)}")
    out({"status": "ok", "from": a.old, "to": a.new, "changes": changes})


# ---------------------------------------------------------------- status
def cmd_status(a):
    o = Path(a.out)
    have = {
        "pages": (o / "read" / "pages.json").exists(), "sheets": (o / "read" / "sheets.json").exists(),
        "schedule": (o / "read" / "schedule.json").exists(), "tiles": (o / "read" / "tiles.json").exists(),
        "marks": (o / "read" / "marks.json").exists(), "design_read": (o / "read" / "design-read.json").exists(),
        "final_schedule": (o / "result" / "schedule.final.json").exists(),
        "revisions": sorted(p.name for p in (o / "result").glob("rev *")) if (o / "result").exists() else [],
    }
    q = load(o / "questions.json", {"questions": []})["questions"]
    out({"job": str(o), "have": have, "questions_open": sum(1 for x in q if not x["answer"])})


def main():
    ap = argparse.ArgumentParser(prog="frames")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("start"); s.add_argument("pdf"); s.add_argument("--out", required=True); s.set_defaults(f=cmd_start)
    s = sp.add_parser("crop"); s.add_argument("out"); s.add_argument("--page", type=int, required=True)
    s.add_argument("--box", type=float, nargs=4, required=True); s.add_argument("--dpi", type=int, default=400); s.set_defaults(f=cmd_crop)
    s = sp.add_parser("tiles"); s.add_argument("out"); s.add_argument("--page", type=int, nargs="*"); s.set_defaults(f=cmd_tiles)
    s = sp.add_parser("key"); s.add_argument("out"); s.set_defaults(f=cmd_key)
    s = sp.add_parser("merge"); s.add_argument("out"); s.set_defaults(f=cmd_merge)
    s = sp.add_parser("overlay"); s.add_argument("out"); s.set_defaults(f=cmd_overlay)
    s = sp.add_parser("takeoff"); s.add_argument("out"); s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_takeoff)
    s = sp.add_parser("answer"); s.add_argument("out"); s.add_argument("pairs", nargs="+"); s.set_defaults(f=cmd_answer)
    s = sp.add_parser("job-sheet"); s.add_argument("out"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_job_sheet)
    s = sp.add_parser("inputs"); s.add_argument("out"); s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_inputs)
    s = sp.add_parser("products"); s.add_argument("out", nargs="?", default="products"); s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_products)
    s = sp.add_parser("checklist"); s.add_argument("out"); s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_checklist)
    s = sp.add_parser("design"); s.add_argument("out"); s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_design)
    s = sp.add_parser("build"); s.add_argument("out"); s.add_argument("--rev"); s.add_argument("--colour")
    s.add_argument("--again", action="store_true"); s.add_argument("--open", action="store_true")
    s.add_argument("--no-quote", action="store_true", help="kept for old scripts; the quote is now step 7")
    s.set_defaults(f=cmd_build)
    s = sp.add_parser("quote"); s.add_argument("out"); s.add_argument("--rev"); s.add_argument("--with-3d", action="store_true")
    s.add_argument("--open", action="store_true"); s.set_defaults(f=cmd_quote)
    s = sp.add_parser("render"); s.add_argument("out"); s.add_argument("--rev"); s.add_argument("--open", action="store_true")
    s.add_argument("--samples", type=int, default=64); s.set_defaults(f=cmd_render)
    s = sp.add_parser("product-images"); s.add_argument("--colour", default="Black"); s.add_argument("--samples", type=int, default=48)
    s.set_defaults(f=cmd_product_images)
    s = sp.add_parser("compare"); s.add_argument("out"); s.add_argument("old"); s.add_argument("new"); s.set_defaults(f=cmd_compare)
    s = sp.add_parser("status"); s.add_argument("out"); s.set_defaults(f=cmd_status)
    a = ap.parse_args()
    try:
        a.f(a)
    except Exception as e:  # one line for the person; never a traceback
        out({"status": "failed", "detail": f"{type(e).__name__}: {e}"})
        sys.exit(1)


if __name__ == "__main__":
    main()
