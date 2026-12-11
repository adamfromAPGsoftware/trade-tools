"""The frames setup: from a frame maker's own range, cut list and prices to their own frames skill.

    uv run --with openpyxl --with pyyaml python frames_setup.py pack  SETUP_DIR
    uv run --with openpyxl --with pyyaml python frames_setup.py check SETUP_DIR
    uv run --with openpyxl --with pyyaml python frames_setup.py build SETUP_DIR [--out DIR]

`pack` writes the setup pack: Product range.xlsx, Cut list.xlsx, Price list.xlsx, setup.yaml and the
Pictures and Jobs folders, filled with the Harbourline Frames example rows to show the shape.
`check` reads them back and lists, in plain words, what is missing or does not add up.
`build` copies the frames engine (../assets/frames-engine), writes the business's own data into it,
names it after the business and zips it, ready to install.

Every command prints one JSON object. The code turns the workbooks into the engine's rules; Claude
never types a number into the engine's files by hand.
"""
import argparse
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import yaml
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill

HERE = Path(__file__).resolve().parent
ENGINE = HERE.parent / "assets" / "frames-engine"
DEF_RULES = yaml.safe_load((ENGINE / "data" / "rules.yaml").read_text())
DEF_PRICES = yaml.safe_load((ENGINE / "data" / "prices.yaml").read_text())

FILES = {"range": "Product range.xlsx", "cut": "Cut list.xlsx", "prices": "Price list.xlsx", "setup": "setup.yaml"}
USES = [  # room use the drawing reader gives an opening, and what it means
    ("bench", "a window over a kitchen or laundry bench"), ("deck", "a door out to a deck or the yard"),
    ("entry", "the front door"), ("bedroom_upper", "a bedroom window upstairs"),
    ("bedroom_ground", "a bedroom window on the ground floor"), ("living", "living, dining and family rooms"),
    ("wet", "bathroom, ensuite, WC and laundry"), ("stair", "a stair window"), ("default", "anything else")]
# the Harbourline drawing codes, written the way a person would (checked top to bottom)
EXAMPLE_CODES = [
    ("door leaf, hinged, swing, entry", "hinged_door"), ("stack", "stacker_door"), ("bi-fold, bifold", "bifold_door"),
    ("SD, sliding door", "sliding_door"), ("CW CW over FG, casement pair over fixed", "casement_pair_over_fixed"),
    ("CW over FG, casement over fixed", "casement_over_fixed"), ("SW over FG, sliding over fixed", "sliding_over_fixed"),
    ("AW AW FG, awning bank", "awning_bank"), ("CW CW, casement pair", "casement_pair"), ("CW, casement", "casement"),
    ("AW, awning", "awning"), ("SW, sliding window, slider", "sliding"), ("double hung, DH", "double_hung"),
    ("louvre, louver", "louvre"), ("FG, fixed", "fixed")]
HEAD = PatternFill("solid", fgColor="1F3A5F")
EXAMPLE = PatternFill("solid", fgColor="FFF4CC")


def out(d):
    print(json.dumps(d, indent=1, default=str))


def slug(name):
    s = re.sub(r"\b(pty|ltd|limited|p/l)\b\.?", "", (name or "").lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:40] or "my"


# ---------------------------------------------------------------- pack: the templates
def _sheet(wb, title, header, rows, note=None, widths=None, example=True):
    ws = wb.create_sheet(title)
    r0 = 1
    if note:
        ws.cell(1, 1, note).font = Font(italic=True, color="7A5C00")
        r0 = 3
    for j, h in enumerate(header, 1):
        c = ws.cell(r0, j, h)
        c.font, c.fill, c.alignment = Font(bold=True, color="FFFFFF"), HEAD, Alignment(wrap_text=True, vertical="top")
    for i, row in enumerate(rows, r0 + 1):
        for j, v in enumerate(row, 1):
            c = ws.cell(i, j, v)
            if example:
                c.fill = EXAMPLE
    for j, w in enumerate(widths or [22] * len(header), 1):
        ws.column_dimensions[ws.cell(r0, j).column_letter].width = w
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    return ws


def _readme(wb, title, lines):
    ws = wb.active
    ws.title = "Read me"
    ws.column_dimensions["A"].width = 110
    ws.cell(1, 1, title).font = Font(bold=True, size=14)
    for i, t in enumerate(lines, 3):
        ws.cell(i, 1, t).alignment = Alignment(wrap_text=True)


EX_NOTE = "Yellow rows are the Harbourline Frames example (a made-up company). Replace them with yours; delete rows you don't need."


def pack_range(path):
    R = DEF_RULES
    csv = {l.split(",")[0]: l.strip().split(",") for l in (ENGINE / "data" / "product-images.csv").read_text().splitlines()[1:]}
    wb = Workbook()
    _readme(wb, "Product range: the products Claude designs and quotes with", [
        "One row per product you make. Claude only ever designs with the products on this sheet.",
        "Products: the sizes you make each product in, how many lights (panes across) it has and how many open,",
        "  roughly what share of the frame opens (for fresh air) and what share is glass (for daylight).",
        "  'Fixed light below' is for products with a fixed pane under the opening ones; 'Top share' is the top's share of the height.",
        "  Picture: the file name of its photo in the Pictures folder (lesson 8).",
        "Drawing codes: the words or codes builders' schedules use for each product. Checked top to bottom, so put the longer",
        "  ones first (CW CW over FG before CW). Separate alternatives with commas.",
        "Colours: the colours you offer. Wind classes and Series: which frame series each wind class needs.",
        "Rooms: the sill height and the products to try, in order, for each kind of room when Claude designs from builder drawings.",
        "Settings: the size step you make to, the widest sliding door panel, your usual head lines and door height.",
        EX_NOTE])
    prod = []
    for k, t in R["range"]["types"].items():
        c = csv.get(k, [k, "", k.replace("_", " ").capitalize(), ""])
        prod.append([k, c[2], c[1], "door" if "door" in k else "window", t["min_w"], t["max_w"], t["min_h"], t["max_h"],
                     t["lights"], t["opening"], round(t["opens"] * 100), round(t["glass"] * 100),
                     "yes" if t.get("transom") else "no", round(t["top_share"] * 100) if t.get("transom") else None, c[3]])
    _sheet(wb, "Products", ["Product key", "Name", "Drawing code", "Window or door", "Min width (mm)", "Max width (mm)",
                            "Min height (mm)", "Max height (mm)", "Lights across", "Lights that open", "Share that opens (%)",
                            "Glass share (%)", "Fixed light below", "Top share (%)", "Picture"], prod, EX_NOTE,
           [24, 24, 14, 10, 10, 10, 10, 10, 9, 9, 10, 10, 10, 9, 26])
    _sheet(wb, "Drawing codes", ["If the schedule says (any of these)", "It is our (product key)"],
           [list(r) for r in EXAMPLE_CODES], EX_NOTE, [44, 28])
    _sheet(wb, "Colours", ["Colour"], [[c] for c in R["colours"]], EX_NOTE, [28])
    _sheet(wb, "Wind classes", ["Wind class", "Series", "Max frame area (m2)"],
           [[k, v["series"], v["max_area_m2"]] for k, v in R["wind_series"].items()], EX_NOTE, [12, 24, 18])
    _sheet(wb, "Series", ["Series (lightest first)", "Max frame area (m2)"],
           [[s, R["design"]["series_max_area_m2"][s]] for s in R["design"]["series_order"]], EX_NOTE, [26, 18])
    d = R["design"]
    _sheet(wb, "Rooms", ["Room use", "What it means", "Sill height (mm)", "Products to try, in order"],
           [[u, m, d["sill_by_use"].get(u), ", ".join(d["type_by_use"].get(u, []))] for u, m in USES], EX_NOTE, [16, 40, 14, 50])
    _sheet(wb, "Settings", ["Setting", "Value", "Notes"], [
        ["Size step (mm)", R["range"]["step_mm"], "you make to the nearest this many mm"],
        ["Widest sliding door panel (mm)", R["range"]["sliding_door_max_panel_w"], "wider than two of these becomes a stacker"],
        ["Head lines we use (mm)", ", ".join(str(x) for x in d["standard_head_lines_mm"]), "a measured head line snaps to the nearest"],
        ["Door frame height (mm)", d["door_height_mm"], "used only when the drawings show none, and listed as assumed"]],
        EX_NOTE, [32, 18, 50])
    wb.save(path)


def pack_cut(path):
    c = DEF_RULES["cut"]
    wb = Workbook()
    _readme(wb, "Cut list: how every frame is cut", [
        "Start from the cut list of your last job that went to the factory. Every part you cut for a product is one row.",
        "Product: 'All' for parts every product has, or a product key from Product range.xlsx for parts only that product has.",
        "  Rows for one product replace the 'All' rows of the same part type for that product.",
        "Part type: frame (head, sill, jambs), mullion (between lights; also used for the transom over a fixed light), or sash.",
        "Cut off: W or H (the frame's width or height), or sash W / sash H (the sash, worked out from the Settings tab).",
        "Less (mm): what comes off that length. How many: per frame (for sash parts, per opening sash).",
        "Settings: your stock length, saw cut and the sash and glass deductions. Stock lengths: only profiles that come in another length.",
        EX_NOTE])
    rows = [["All", "frame", m["name"], m["profile"], m["along"], m["less"], m["count"], None] for m in c["frame_members"]]
    rows.append(["All", "mullion", "mullion", c["mullion"]["profile"], c["mullion"]["along"], c["mullion"]["less"], 1, None])
    rows += [["All", "sash", m["name"], m["profile"], "sash W" if m["along"] == "sash_w" else "sash H", m["less"], m["count"], None]
             for m in c["sash_members"]]
    _sheet(wb, "Parts", ["Product", "Part type", "Part", "Profile code", "Cut off", "Less (mm)", "How many", "Supplier"],
           rows, EX_NOTE, [26, 12, 20, 16, 10, 10, 10, 24])
    _sheet(wb, "Settings", ["Setting", "Value", "Notes"], [
        ["Stock length (mm)", c["stock_length_mm"], "the length your profiles come in"],
        ["Saw cut (mm)", c["saw_kerf_mm"], "lost to each cut"],
        ["Sash: frame width less (mm)", c["sash_deduct_w"], "frame width less this, split between the lights, is the sash width"],
        ["Sash: frame height less (mm)", c["sash_deduct_h"], "frame height less this is the sash height"],
        ["Glass bite each side (mm)", c["glass_bite_mm"], "glass is the sash opening plus this each side"],
        ["Sash face (mm)", c["sash_face_mm"], "the face width of the sash"],
        ["Glass supplier", None, "who you order glass from"]], EX_NOTE, [32, 14, 60])
    _sheet(wb, "Stock lengths", ["Profile code", "Stock length (mm)"], [], "Only profiles that come in a length other than the Settings one.",
           [18, 18], example=False)
    wb.save(path)


def pack_prices(path):
    P = DEF_PRICES
    wb = Workbook()
    _readme(wb, "Price list: what each frame costs you, and your margin", [
        "All prices are your cost, ex GST. The margin goes on top. Claude never prices anything that is not on this list.",
        "Frames: a base price per frame for each product (hardware, assembly, anything not glass or profile).",
        "Glass: dollars per square metre for each glass you sell. The names here are the glass options on every quote.",
        "Extras: flyscreens, restrictors, security screens and the like, per frame.",
        "Other: profile per metre, labour per frame and your margin.", EX_NOTE])
    _sheet(wb, "Frames", ["Product key", "Price per frame ($)"], [[k, v] for k, v in P["per_frame_base"].items()], EX_NOTE, [28, 18])
    _sheet(wb, "Glass", ["Glass", "$ per m2"], [[k, v] for k, v in P["per_m2_glass"].items()], EX_NOTE, [34, 12])
    _sheet(wb, "Extras", ["Extra", "$ each"], [[k, v] for k, v in P["extras"].items()], EX_NOTE, [24, 12])
    _sheet(wb, "Other", ["Item", "Value"], [["Profile ($ per metre)", P["per_m_profile"]], ["Labour per frame ($)", P["labour_per_frame"]],
                                            ["Margin (%)", round(P["margin"] * 100)]], EX_NOTE, [26, 12])
    wb.save(path)


def example_setup():
    C = DEF_RULES["quote_company"]
    return {
        "business": {"name": C["name"], "tagline": C["tagline"], "abn": C["abn"], "phone": C["phone"], "email": C["email"],
                     "address": C["address"], "logo": None, "layer_prefix": "HF", "valid_days": C["valid_days"],
                     "deposit_pct": C["deposit_pct"], "included": None, "excluded": None, "terms": None},
        "checklist": {"materials": ["Aluminium", "Thermally broken aluminium", "Timber", "uPVC"],
                      "glass": ["Clear", "Low-E", "Double glazed", "Laminated", "Toughened"],
                      "flyscreens": True, "security_screens": False, "extra_questions": []},
        "rfi": {"from": None, "sign_off": None, "reply_days": 5},
        "standards": {},
        "tests": [],
    }


SETUP_HEAD = """# Your frames setup. Claude fills this in from your answers; you can edit it too.
# business: what goes on your quote. layer_prefix: the start of your CAD layer names (2 to 4 letters).
#   included / excluded / terms: leave empty to use the standard wording, or give your own lines.
#   In included and excluded, {frames} and {colour} are filled in per job.
# checklist: the options on every job sheet, and your own questions before a design (key + ask).
# rfi: who it is from and how it is signed off, and how many days the builder has to reply.
# standards: leave empty to use the NCC and AS 1288 figures the engine ships with. Only add what you change.
# tests: your example jobs (lesson 11) and the total you quoted, to check the skill against.
"""


def cmd_pack(a):
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    made, kept = [], []
    for key, fn in (("range", pack_range), ("cut", pack_cut), ("prices", pack_prices)):
        p = d / FILES[key]
        if p.exists() and not a.force:
            kept.append(p.name)
            continue
        fn(p)
        made.append(p.name)
    p = d / FILES["setup"]
    if not p.exists() or a.force:
        p.write_text(SETUP_HEAD + yaml.safe_dump(example_setup(), sort_keys=False, allow_unicode=True))
        made.append(p.name)
    else:
        kept.append(p.name)
    for sub in ("Pictures", "Jobs/Job 1", "Jobs/Job 2", "Jobs/Job 1 revision"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    ex = d / "Pictures" / "Harbourline example pictures"   # the example rows' pictures, to show what a product picture is
    if not ex.exists():
        shutil.copytree(ENGINE / "data" / "product-images", ex)
    out({"status": "ok", "setup_dir": str(d), "made": made, "kept_existing": kept,
         "folders": ["Pictures", "Jobs/Job 1", "Jobs/Job 2", "Jobs/Job 1 revision"],
         "next": "fill one file per lesson, then run check"})


# ---------------------------------------------------------------- reading the setup back
def _rows(wb, title):
    """Rows under the header of a tab, as dicts, skipping blank rows. The header is the first row whose
    first cell is not an italic note."""
    if title not in wb.sheetnames:
        return None
    ws = wb[title]
    vals = list(ws.iter_rows(values_only=True))
    h = next(i for i, r in enumerate(vals) if r and r[0] and not str(r[0]).startswith(("Yellow rows", "Only profiles")))
    header = [str(x).strip() if x is not None else "" for x in vals[h]]
    out_ = []
    for n, r in enumerate(vals[h + 1:], h + 2):
        if not r or all(v is None or str(v).strip() == "" for v in r):
            continue
        row = {header[i]: (v.strip() if isinstance(v, str) else v) for i, v in enumerate(r) if i < len(header)}
        row["_row"] = n
        out_.append(row)
    return out_


def _num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return int(v) if float(v).is_integer() else float(v)
    s = str(v).replace(",", "").replace("$", "").replace("%", "").replace("mm", "").strip()
    try:
        f = float(s)
    except ValueError:
        return None
    return int(f) if f.is_integer() else f


def _key(v):
    return re.sub(r"[^a-z0-9]+", "_", str(v or "").strip().lower()).strip("_")


def _pattern(alts):
    """Plain alternatives ('SD, sliding door') to the engine's pattern. A code in capitals must match
    as a whole word; words match at the start of a word."""
    parts = []
    for a in [x.strip() for x in str(alts).split(",") if x.strip()]:
        esc = r"\s+".join(re.escape(w) for w in a.split())
        esc = esc.replace(r"\-", "-?") if "-" in a else esc
        is_code = a.upper() == a and any(ch.isalpha() for ch in a)
        parts.append(r"\b" + esc + (r"\b" if is_code else ""))
    return "|".join(parts)


class Problems(list):
    def add(self, level, where, text):
        self.append({"level": level, "where": where, "problem": text})


def read_setup(d: Path):
    """The setup folder as the engine's rules and prices, plus every problem found on the way."""
    pr = Problems()
    for k in ("range", "cut", "prices", "setup"):
        if not (d / FILES[k]).exists():
            pr.add("error", FILES[k], "missing: run pack first")
    if any(p["level"] == "error" for p in pr):
        return None, None, None, pr
    setup = yaml.safe_load((d / FILES["setup"]).read_text()) or {}
    wr, wc, wp = (load_workbook(d / FILES[k], data_only=True) for k in ("range", "cut", "prices"))
    rules = json.loads(json.dumps(DEF_RULES))  # the engine's own standards stay unless the setup changes them
    prices = json.loads(json.dumps(DEF_PRICES))

    # ---- products
    types, info = {}, {}
    where = f"{FILES['range']} › Products"
    for r in _rows(wr, "Products") or []:
        k = _key(r.get("Product key") or r.get("Name"))
        if not k:
            continue
        if k in types:
            pr.add("error", f"{where} row {r['_row']}", f"{k} is listed twice")
        t = {"min_w": _num(r.get("Min width (mm)")), "max_w": _num(r.get("Max width (mm)")),
             "min_h": _num(r.get("Min height (mm)")), "max_h": _num(r.get("Max height (mm)")),
             "lights": _num(r.get("Lights across")) or 1, "opening": _num(r.get("Lights that open")) or 0}
        miss = [n for n, v in (("min width", t["min_w"]), ("max width", t["max_w"]), ("min height", t["min_h"]),
                               ("max height", t["max_h"])) if v is None]
        if miss:
            pr.add("error", f"{where} row {r['_row']}", f"{k}: no {', '.join(miss)}")
            continue
        if t["min_w"] > t["max_w"] or t["min_h"] > t["max_h"]:
            pr.add("error", f"{where} row {r['_row']}", f"{k}: a minimum is bigger than its maximum")
        if t["opening"] > t["lights"]:
            pr.add("error", f"{where} row {r['_row']}", f"{k}: more lights open ({t['opening']}) than it has ({t['lights']})")
        opens, glass = _num(r.get("Share that opens (%)")), _num(r.get("Glass share (%)"))
        if opens is None or glass is None:
            pr.add("error", f"{where} row {r['_row']}", f"{k}: needs the share that opens and the glass share")
            continue
        t["opens"], t["glass"] = round(opens / 100, 4), round(glass / 100, 4)
        if str(r.get("Fixed light below") or "").lower().startswith("y"):
            t["transom"] = True
            t["top_share"] = round((_num(r.get("Top share (%)")) or 70) / 100, 4)
        fam = str(r.get("Window or door") or "").lower()
        t["name"] = r.get("Name") or k.replace("_", " ").capitalize()
        t["code"] = str(r.get("Drawing code") or "")
        t["family"] = "door" if fam.startswith("d") else "window"
        types[k] = t
        info[k] = {"picture": r.get("Picture"), "row": r["_row"]}
    if not types:
        pr.add("error", where, "no products")
    rules["range"]["types"] = types

    codes = []
    for r in _rows(wr, "Drawing codes") or []:
        alts, k = r.get("If the schedule says (any of these)"), _key(r.get("It is our (product key)"))
        if not alts:
            continue
        if k not in types:
            pr.add("error", f"{FILES['range']} › Drawing codes row {r['_row']}", f"'{alts}' points to {k or 'nothing'}, which is not on the Products tab")
            continue
        codes.append({"match": _pattern(alts), "type": k})
    if not codes:
        pr.add("warning", f"{FILES['range']} › Drawing codes", "no drawing codes: every schedule row will be asked")
    rules["range"]["code_patterns"] = codes
    for k, t in types.items():
        if not any(c["type"] == k for c in codes):
            pr.add("warning", f"{FILES['range']} › Drawing codes", f"nothing on a schedule maps to {k}")

    cols = [r["Colour"] for r in _rows(wr, "Colours") or [] if r.get("Colour")]
    if not cols:
        pr.add("error", f"{FILES['range']} › Colours", "no colours")
    rules["colours"] = cols

    series = [(r.get("Series (lightest first)"), _num(r.get("Max frame area (m2)"))) for r in _rows(wr, "Series") or []
              if r.get("Series (lightest first)")]
    rules["design"]["series_order"] = [s for s, _ in series]
    rules["design"]["series_max_area_m2"] = {s: m for s, m in series}
    ws_ = {}
    for r in _rows(wr, "Wind classes") or []:
        wc_, s = str(r.get("Wind class") or "").strip().upper(), r.get("Series")
        if not wc_:
            continue
        if s not in rules["design"]["series_order"]:
            pr.add("error", f"{FILES['range']} › Wind classes row {r['_row']}", f"{wc_} needs {s}, which is not on the Series tab")
        ws_[wc_] = {"series": s, "max_area_m2": _num(r.get("Max frame area (m2)"))}
    if not ws_:
        pr.add("error", f"{FILES['range']} › Wind classes", "no wind classes")
    rules["wind_series"] = ws_

    sill, tbu = {}, {}
    for r in _rows(wr, "Rooms") or []:
        u = _key(r.get("Room use"))
        if not u:
            continue
        if _num(r.get("Sill height (mm)")) is not None:
            sill[u] = _num(r.get("Sill height (mm)"))
        ts = [_key(x) for x in str(r.get("Products to try, in order") or "").split(",") if x.strip()]
        bad = [x for x in ts if x not in types]
        if bad:
            pr.add("error", f"{FILES['range']} › Rooms row {r['_row']}", f"{u}: {', '.join(bad)} not on the Products tab")
        if ts:
            tbu[u] = [x for x in ts if x in types]
    for u, _ in USES:
        door_use = u in ("deck", "entry")
        if u not in tbu or (u not in sill and not door_use):
            pr.add("error" if u == "default" else "warning", f"{FILES['range']} › Rooms",
                   f"{u}: needs " + ("products to try" if door_use else "a sill height and products to try"))
    rules["design"]["sill_by_use"], rules["design"]["type_by_use"] = sill, tbu

    st = {r.get("Setting"): r.get("Value") for r in _rows(wr, "Settings") or []}
    rules["range"]["step_mm"] = _num(st.get("Size step (mm)")) or 10
    rules["range"]["sliding_door_max_panel_w"] = _num(st.get("Widest sliding door panel (mm)")) or 1500
    hl = [_num(x) for x in str(st.get("Head lines we use (mm)") or "").replace(";", ",").split(",") if _num(x)]
    rules["design"]["standard_head_lines_mm"] = hl or DEF_RULES["design"]["standard_head_lines_mm"]
    rules["design"]["door_height_mm"] = _num(st.get("Door frame height (mm)")) or DEF_RULES["design"]["door_height_mm"]

    # ---- cut list
    cw = f"{FILES['cut']} › Parts"
    groups = {}
    sup = {}
    for r in _rows(wc, "Parts") or []:
        prod = str(r.get("Product") or "All").strip()
        pk = "all" if prod.lower() == "all" else _key(prod)
        if pk != "all" and pk not in types:
            pr.add("error", f"{cw} row {r['_row']}", f"product {prod} is not on the Products tab")
            continue
        kind = str(r.get("Part type") or "").strip().lower()
        along = str(r.get("Cut off") or "").strip().lower().replace(" ", "")
        along = {"w": "W", "width": "W", "h": "H", "height": "H", "sashw": "sash_w", "sashwidth": "sash_w",
                 "sashh": "sash_h", "sashheight": "sash_h"}.get(along)
        prof = str(r.get("Profile code") or "").strip()
        if kind not in ("frame", "mullion", "sash") or not along or not prof:
            pr.add("error", f"{cw} row {r['_row']}", "needs a part type (frame, mullion or sash), a profile code and what it is cut off (W, H, sash W or sash H)")
            continue
        if kind == "sash" and along in ("W", "H"):
            along = "sash_w" if along == "W" else "sash_h"
        m = {"name": r.get("Part") or kind, "profile": prof, "along": along, "less": _num(r.get("Less (mm)")) or 0,
             "count": _num(r.get("How many")) or 1}
        groups.setdefault(pk, {}).setdefault(kind, []).append(m)
        if r.get("Supplier"):
            sup[prof] = r["Supplier"]
    cut = rules["cut"]
    base = groups.get("all", {})
    if not base.get("frame"):
        pr.add("error", cw, "no frame parts for All products")

    def pack_group(g, fallback):
        d_ = {}
        if g.get("frame"):
            d_["frame_members"] = [{k: m[k] for k in ("name", "profile", "along", "less", "count")} for m in g["frame"]]
        if g.get("mullion"):
            m = g["mullion"][0]
            d_["mullion"] = {"profile": m["profile"], "along": "H", "less": m["less"]}
        if g.get("sash"):
            d_["sash_members"] = [{k: m[k] for k in ("name", "profile", "along", "less", "count")} for m in g["sash"]]
        return d_
    cut.update(pack_group(base, {}))
    if not base.get("mullion"):
        cut.pop("mullion", None)
    if not base.get("sash"):
        cut["sash_members"] = []
    by_type = {k: pack_group(g, base) for k, g in groups.items() if k != "all"}
    if by_type:
        cut["by_type"] = by_type
    else:
        cut.pop("by_type", None)
    for k, t in types.items():
        c = {**cut, **by_type.get(k, {})}
        if (t["lights"] > 1 or t.get("transom")) and not c.get("mullion"):
            pr.add("error", cw, f"{k} has more than one light, so it needs a mullion part")
        if t["opening"] and not c.get("sash_members"):
            pr.add("error", cw, f"{k} opens, so it needs sash parts")
    cs = {r.get("Setting"): r.get("Value") for r in _rows(wc, "Settings") or []}
    for lab, key in (("Stock length (mm)", "stock_length_mm"), ("Saw cut (mm)", "saw_kerf_mm"),
                     ("Sash: frame width less (mm)", "sash_deduct_w"), ("Sash: frame height less (mm)", "sash_deduct_h"),
                     ("Glass bite each side (mm)", "glass_bite_mm"), ("Sash face (mm)", "sash_face_mm")):
        v = _num(cs.get(lab))
        if v is None:
            pr.add("error", f"{FILES['cut']} › Settings", f"no {lab.lower()}")
        else:
            cut[key] = v
    sbp = {str(r.get("Profile code")).strip(): _num(r.get("Stock length (mm)")) for r in _rows(wc, "Stock lengths") or []
           if r.get("Profile code") and _num(r.get("Stock length (mm)"))}
    if sbp:
        cut["stock_by_profile"] = sbp
    if sup:
        cut["suppliers"] = sup
    if cs.get("Glass supplier"):
        cut["glass_supplier"] = cs["Glass supplier"]

    # ---- prices
    pw = FILES["prices"]
    base_p = {}
    for r in _rows(wp, "Frames") or []:
        k = _key(r.get("Product key"))
        if k and _num(r.get("Price per frame ($)")) is not None:
            if k not in types:
                pr.add("warning", f"{pw} › Frames row {r['_row']}", f"{k} is not on the Products tab, so it is never used")
            base_p[k] = _num(r.get("Price per frame ($)"))
    for k in types:
        if k not in base_p:
            pr.add("error", f"{pw} › Frames", f"no price for {k}")
    glass = {r["Glass"]: _num(r.get("$ per m2")) for r in _rows(wp, "Glass") or [] if r.get("Glass") and _num(r.get("$ per m2")) is not None}
    if "Clear" not in glass:
        pr.add("error", f"{pw} › Glass", "needs a 'Clear' row: it is the price used when no glass is named")
    for g in (rules["glass"]["door_or_side_panel"], rules["glass"]["wet_area_glass"]):
        if g not in glass:
            pr.add("warning", f"{pw} › Glass", f"the safety glass checks ask for '{g}', which has no price, so it is priced as Clear")
    extras = {_key(r.get("Extra")): _num(r.get("$ each")) for r in _rows(wp, "Extras") or [] if r.get("Extra")}
    oth = {r.get("Item"): _num(r.get("Value")) for r in _rows(wp, "Other") or []}
    for lab in ("Profile ($ per metre)", "Labour per frame ($)", "Margin (%)"):
        if oth.get(lab) is None:
            pr.add("error", f"{pw} › Other", f"no {lab.lower()}")
    prices.update({"per_frame_base": base_p, "per_m2_glass": glass, "extras": extras,
                   "per_m_profile": oth.get("Profile ($ per metre)") or 0, "labour_per_frame": oth.get("Labour per frame ($)") or 0,
                   "margin": round((oth.get("Margin (%)") or 0) / 100, 4)})
    prices["colour_extra"] = {c: 0 for c in cols}

    # ---- business, checklist, RFI, standards
    b = setup.get("business") or {}
    if not b.get("name"):
        pr.add("error", f"{FILES['setup']} › business", "no business name")
    q = {k: b.get(k) for k in ("name", "tagline", "abn", "phone", "email", "address", "valid_days", "deposit_pct") if b.get(k) is not None}
    for k in ("included", "excluded"):
        if b.get(k):
            q[k] = list(b[k])
    if b.get("logo"):
        if (d / b["logo"]).exists():
            q["logo"] = "logo" + Path(b["logo"]).suffix.lower()
        else:
            pr.add("warning", f"{FILES['setup']} › business.logo", f"{b['logo']} not found in the setup folder")
    rules["quote_company"] = q
    rules["company"] = b.get("name") or "My frames"
    lp = re.sub(r"[^A-Z0-9]", "", str(b.get("layer_prefix") or "").upper())[:4]
    rules["layer_prefix"] = lp or "".join(w[0] for w in (b.get("name") or "FR").split()[:3]).upper()
    ck = setup.get("checklist") or {}
    for g in ck.get("glass") or []:
        if g not in glass:
            pr.add("error", f"{FILES['setup']} › checklist.glass", f"'{g}' is offered on the job sheet but has no price on the Glass tab")
    rules["checklist"] = {k: v for k, v in ck.items() if v not in (None, [])}
    rules["rfi"] = {k: v for k, v in (setup.get("rfi") or {}).items() if v not in (None, "")}
    for sec, vals in (setup.get("standards") or {}).items():
        if isinstance(vals, dict) and isinstance(rules.get(sec), dict):
            rules[sec].update(vals)

    # ---- pictures
    pics = {}
    for k, v in info.items():
        f = v["picture"]
        hit = [p for p in (d / "Pictures" / f, d / "Pictures" / "Harbourline example pictures" / f) if p.exists()] if f else []
        if hit:
            pics[k] = hit[0]
        elif f:
            pr.add("warning", f"{FILES['range']} › Products row {v['row']}", f"{k}: picture {f} is not in the Pictures folder")
        if k not in pics and not (ENGINE / "data" / "product-images" / f"{k}.png").exists():
            pr.add("warning", f"{FILES['range']} › Products row {v['row']}", f"{k}: no picture yet (lesson 8)")

    # ---- still the example?
    ex = DEF_RULES["quote_company"]["name"]
    if (b.get("name") or "") == ex:
        pr.add("warning", FILES["setup"], f"the business is still the {ex} example")
    if base_p == DEF_PRICES["per_frame_base"]:
        pr.add("warning", pw, "the frame prices are still the Harbourline example")
    if cut["frame_members"] == DEF_RULES["cut"]["frame_members"]:
        pr.add("warning", FILES["cut"], "the frame parts are still the Harbourline example")
    return rules, prices, {"pictures": pics, "setup": setup}, pr


def cmd_check(a):
    d = Path(a.dir)
    rules, prices, extra, pr = read_setup(d)
    errs = [p for p in pr if p["level"] == "error"]
    summary = None
    if rules:
        summary = {"business": rules["company"], "products": len(rules["range"]["types"]),
                   "doors": sum(1 for t in rules["range"]["types"].values() if t["family"] == "door"),
                   "drawing_codes": len(rules["range"]["code_patterns"]), "colours": len(rules["colours"]),
                   "wind_classes": list(rules["wind_series"]), "frame_parts": len(rules["cut"]["frame_members"]),
                   "products_with_own_parts": sorted((rules["cut"].get("by_type") or {})),
                   "glass_options": len(prices["per_m2_glass"]), "margin_pct": round(prices["margin"] * 100, 2),
                   "pictures": len(extra["pictures"])}
    out({"status": "ready" if not errs else "fix", "errors": len(errs), "warnings": len(pr) - len(errs),
         "problems": pr, "summary": summary,
         "next": "build" if not errs else "fix each error (where says the file, tab and row), then check again"})


# ---------------------------------------------------------------- build: the business's own skill
README = """# {name}: window and door frames

Your own frames skill, built by /map-takeoffs from your product range, cut list and prices.
It does a **takeoff** when the customer sent a design, a **design** when they sent builder drawings, and
**revisions** of either. Every run ends with a DXF for AutoCAD, shop drawings and a cut list workbook with
the total cost and your supplier orders.

## Install (Claude Code)

You need [uv](https://docs.astral.sh/uv/): in a terminal, `brew install uv`.

```
/plugin marketplace add <the full path of this folder>
/plugin install {plugin}@{market}
```

Restart Claude Code, then type `/{plugin}:frames` or say "do a takeoff of these drawings".

## Change it

- `data/rules.yaml`: your range, drawing codes, wind classes, rooms and cut rules.
- `data/prices.yaml`: your prices and margin.
- Easier: change the setup workbooks and run `/map-takeoffs` again, which rebuilds this folder.

The checks are simplified from the NCC Housing Provisions, AS 2047, AS 4055, AS 1288 and AS 3959.
Check them against the current editions before relying on them. A person checks every drawing and quote.
"""


def cmd_build(a):
    d = Path(a.dir)
    rules, prices, extra, pr = read_setup(d)
    errs = [p for p in pr if p["level"] == "error"]
    if errs and not a.force:
        out({"status": "fix", "errors": errs, "next": "fix these, then build again"})
        return
    name = rules["company"]
    base = re.sub(r"-(frames|windows|windows-and-doors|glass|aluminium)$", "", slug(name)) or slug(name)
    plugin = f"{base}-frames"
    market = f"{base}-skills"
    dest = Path(a.out or d / "Your skill") / plugin
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(ENGINE, dest, ignore=shutil.ignore_patterns(".venv", "jobs", "__pycache__", ".DS_Store"))
    data = dest / "data"
    (data / "rules.yaml").write_text(f"# {name}: built by /map-takeoffs from the setup pack. Rebuild rather than edit.\n"
                                     + yaml.safe_dump(rules, sort_keys=False, allow_unicode=True, width=120))
    (data / "prices.yaml").write_text(f"# {name}: prices ex GST, from Price list.xlsx.\n"
                                      + yaml.safe_dump(prices, sort_keys=False, allow_unicode=True, width=120))
    # pictures: the business's own photos; a product with none keeps the engine's line drawing if it has one
    imgs = data / "product-images"
    keep = {}
    for k in rules["range"]["types"]:
        if k in extra["pictures"]:
            src = extra["pictures"][k]
            dst = imgs / f"{k}{src.suffix.lower()}"
            shutil.copy(src, dst)
            keep[k] = dst.name
        elif (imgs / f"{k}.png").exists():
            keep[k] = f"{k}.png"
    for f in imgs.iterdir():
        if f.name not in keep.values():
            f.unlink()
    lines = ["type,code,name,image"] + [f"{k},{t['code']},{t['name']},{keep[k]}" for k, t in rules["range"]["types"].items() if k in keep]
    (data / "product-images.csv").write_text("\n".join(lines) + "\n")
    logo = extra["setup"].get("business", {}).get("logo")
    if logo and (d / logo).exists():
        shutil.copy(d / logo, data / rules["quote_company"]["logo"])
    # the quote: no demo banner; the business's own terms when it gave them
    qt = data / "quote-template.html"
    t = qt.read_text()
    t = re.sub(r'\s*<div class="demo">.*?</div>', "", t, count=1)
    t = re.sub(r"\s*<p>Demo terms only:.*?</p>", "", t, count=1)
    terms = (extra["setup"].get("business") or {}).get("terms")
    if terms:
        import html
        body = "\n".join(f"    <p>{html.escape(str(x))}</p>" for x in terms)
        t = re.sub(r'(<div class="terms">).*?(\n  </div>)', lambda m: m.group(1) + "\n" + body + m.group(2), t, count=1, flags=re.S)
    qt.write_text(t)
    # names
    sk = dest / "skills" / "frames" / "SKILL.md"
    sk.write_text(sk.read_text().replace("{{BUSINESS}}", name))
    (dest / ".claude-plugin").mkdir(exist_ok=True)
    (dest / ".claude-plugin" / "plugin.json").write_text(json.dumps(
        {"name": plugin, "version": "1.0.0", "author": {"name": name},
         "description": f"Window and door frames for {name}: takeoff, design and revisions from building drawings, "
                        "ending in a DXF, shop drawings and a cut list with the total cost and supplier orders."}, indent=2) + "\n")
    (dest / ".claude-plugin" / "marketplace.json").write_text(json.dumps(
        {"$schema": "https://anthropic.com/claude-code/marketplace.schema.json", "name": market,
         "description": f"{name}'s own skills.", "owner": {"name": name},
         "plugins": [{"name": plugin, "source": "./", "version": "1.0.0", "category": "productivity",
                      "description": f"Window and door frames for {name}."}]}, indent=2) + "\n")
    pp = dest / "pyproject.toml"
    pp.write_text(re.sub(r'^name = ".*"', f'name = "{plugin}"', pp.read_text(), count=1, flags=re.M)
                  .replace("(Harbourline Frames demo)", f"({name})"))
    (dest / "README.md").write_text(README.format(name=name, plugin=plugin, market=market))
    (dest / ".gitignore").write_text(".venv/\n__pycache__/\njobs/\n")
    z = dest.parent / f"{plugin}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(dest.rglob("*")):
            if f.is_file():
                zf.write(f, f.relative_to(dest.parent))
    out({"status": "ok", "business": name, "plugin": plugin, "marketplace": market, "folder": str(dest), "zip": str(z),
         "warnings": [p for p in pr if p["level"] == "warning"], "built_with_errors": errs if errs else None,
         "install": [f"/plugin marketplace add {dest}", f"/plugin install {plugin}@{market}"],
         "command": f"/{plugin}:frames",
         "next": "show the product toolkit (products), then run it on Job 1"})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("pack"); s.add_argument("dir"); s.add_argument("--force", action="store_true"); s.set_defaults(f=cmd_pack)
    s = sp.add_parser("check"); s.add_argument("dir"); s.set_defaults(f=cmd_check)
    s = sp.add_parser("build"); s.add_argument("dir"); s.add_argument("--out"); s.add_argument("--force", action="store_true")
    s.set_defaults(f=cmd_build)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
