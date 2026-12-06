#!/usr/bin/env python3
"""Draw a Blue Collar AI welcome card (PNG) from a card JSON file.

A landscape picture, 2400 x 1500 (16:10), the shape of a laptop screen, so it reads without zooming
when someone opens it in the community (Adam, 6 Dec 2026). Row 1: who they are beside how a job
runs. Row 2: what they're here for, biggest bottlenecks, still done by hand and tools. Then the
first thing to automate and ask me about.

    python3 welcome_card.py card.json welcome-card.png

Needs only Pillow, which Claude's code execution already has. The fonts (Barlow Condensed and
Space Grotesk, SIL Open Font Licence) and the Blue Collar AI mark ship in ../assets. The JSON
fields are described in references/welcome-card.md.
Missing optional fields are left off the card, never made up.

Look: the Blue Collar AI brand, light (Adam, 5 Dec 2026: "a light background ... really
readable"). Soft grey page #F5F6F8, white panels, navy ink #0A1424 for text, and Collar Blue
#1A5CF0 as the one blue (labels, numbers, tags, the top bar), as the design system says. Every text
colour meets WCAG AA (4.5:1); body text is 10:1 or better. Barlow Condensed only for capitals (the
headline, big numbers); Space Grotesk for everything in sentence case. Nothing a member reads is
under 26 px (about 16 px on a laptop). Square-cornered tags and chips. No yellow, no lime, no red.
Sizes and layout follow an independent design review against the design system (6 Dec 2026).
"""
import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W = 2400          # landscape, 16:10, so it fills a laptop screen without zooming
MIN_H = 1500
PAD = 72          # outer margin
INNER = W - 2 * PAD
GAP = 36          # between panels
IN = 40           # panel inner padding
LEFT = 760        # the "Hey, I'm" column beside the steps

BG = (245, 246, 248)       # page #F5F6F8
SURFACE = (255, 255, 255)  # white panels
SURFACE_2 = (247, 248, 250) # step boxes inside a panel #F7F8FA
BORDER = (213, 219, 228)   # #D5DBE4, hairlines
TINT = (238, 243, 253)     # #EEF3FD, behind the callout and the chips
EDGE = (185, 195, 211)     # #B9C3D3, the edge of a step box
BLUE = (26, 92, 240)       # Collar Blue #1A5CF0: ! marks, outlines, the top bar (5.1:1 on the page)
SKY = (26, 92, 240)        # blue text is Collar Blue #1A5CF0, as the design system says (5.5:1 on white, 5.1:1 on the page)
WHITE = (10, 20, 36)       # the text colour: Navy Ink #0A1424 (18:1 on white)
ON_BLUE = (255, 255, 255)  # text on a Collar Blue fill (5.5:1)
BODY = (46, 58, 77)        # #2E3A4D body text (11:1 on white)
FAINT = (85, 97, 117)      # #556175 small print (6.3:1 on white)

HERE = Path(__file__).resolve().parent
FALLBACK = {
    400: ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
    500: ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"],
    700: ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
    900: ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"],
}
_cache = {}


FONT_DIR = [HERE.parent / "assets" / "fonts", Path("assets/fonts"), Path(".")]


def _face(weight, size):
    """Barlow Condensed for headlines and big numbers, Space Grotesk for everything else."""
    if weight >= 900:
        return "BarlowCondensed-ExtraBold.ttf"
    if weight >= 700 and size >= 30:
        return "BarlowCondensed-Bold.ttf"
    return "SpaceGrotesk-VF.ttf"


def sg(weight, size):
    """Space Grotesk at any size: for sentence-case text, which never goes in the condensed face."""
    return font(weight, size, text_face=True)


def font(weight, size, text_face=False):
    key = (weight, size, text_face)
    if key in _cache:
        return _cache[key]
    name = "SpaceGrotesk-VF.ttf" if text_face else _face(weight, size)
    for d in FONT_DIR:
        if (d / name).exists():
            f = ImageFont.truetype(str(d / name), size)
            if name.startswith("SpaceGrotesk"):
                try:  # a variable font: set its weight (300 to 700)
                    f.set_variation_by_axes([min(weight, 700)])
                except Exception:
                    pass
            _cache[key] = f
            return f
    for p in FALLBACK.get(weight, FALLBACK[400]):
        if Path(p).exists():
            _cache[key] = ImageFont.truetype(p, size)
            return _cache[key]
    _cache[key] = ImageFont.load_default(size=size)
    return _cache[key]


def brand_mark(base, x, y, s):
    """The Blue Collar AI mark, s px square, from ../assets: the navy tile with the blue collar,
    the design system's default on light backgrounds (the all-blue tile is the fallback)."""
    for name in ("blue-collar-ai-mark-navy.png", "blue-collar-ai-mark.png"):
        for d in (HERE.parent / "assets", Path("assets"), Path(".")):
            p = d / name
            if p.exists():
                base.alpha_composite(Image.open(p).convert("RGBA").resize((s, s), Image.LANCZOS), (int(x), int(y)))
                return
    ImageDraw.Draw(base).rounded_rectangle((x, y, x + s, y + s), radius=s // 4, fill=WHITE + (255,))


def hazard(img, y, h, w, pitch, a, b):
    """The blue site-tape stripe: Collar Blue and Navy Ink bands at 45 degrees, full width."""
    d = ImageDraw.Draw(img)
    d.rectangle((0, y, w, y + h), fill=a)
    x = -h
    while x < w + h:
        d.polygon([(x, y + h), (x + h, y), (x + h + pitch / 2, y), (x + pitch / 2, y + h)], fill=b)
        x += pitch


def line_h(f):
    a, d = f.getmetrics()
    return int((a + d) * 1.16)


class Card:
    """One landscape canvas on the design system's grid. Row 1: who they are (left, 760 wide) and
    how a job runs (right). Row 2 on the same split: biggest bottlenecks under the name, then what
    they're here for with the first thing to automate, then by hand and tools."""

    def __init__(self):
        self.base = Image.new("RGBA", (W, 4000), BG + (255,))
        ImageDraw.Draw(self.base).rectangle((0, 0, W, 12), fill=BLUE + (255,))
        self.bd = ImageDraw.Draw(self.base)
        self.ov = Image.new("RGBA", (W, 4000), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.ov)

    # ---- primitives -------------------------------------------------------------------------
    def tw(self, s, f, track=0):
        return self.d.textlength(s, font=f) + track * max(len(s) - 1, 0)

    def text(self, x, y, s, f, fill=WHITE, track=0):
        if not track:
            self.d.text((x, y), s, font=f, fill=fill)
            return
        for ch in s:
            self.d.text((x, y), ch, font=f, fill=fill)
            x += self.d.textlength(ch, font=f) + track

    def wrap(self, s, f, width):
        words, lines, cur = str(s).split(), [], ""
        for w in words:
            trial = (cur + " " + w).strip()
            if self.tw(trial, f) <= width or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)
        # no single word left alone on the last line: pull one down from the line above
        if len(lines) > 1 and " " not in lines[-1]:
            prev = lines[-2].split()
            if len(prev) > 2 and self.tw(prev[-1] + " " + lines[-1], f) <= width:
                lines[-2], lines[-1] = " ".join(prev[:-1]), prev[-1] + " " + lines[-1]
        return lines or [""]

    def lines(self, s, f, width, max_lines=None):
        out = self.wrap(s, f, width)
        if max_lines and len(out) > max_lines:
            out = out[:max_lines]
            out[-1] = out[-1].rstrip(".,;") + "…"
        return out

    def para(self, x, y, s, f, width, fill=BODY, max_lines=None):
        out = self.lines(s, f, width, max_lines)
        for i, ln in enumerate(out):
            self.text(x, y + i * line_h(f), ln, f, fill)
        return y + len(out) * line_h(f)

    def tag(self, x, y, s, f, fg, bg=None, border=None, padx=16, padv=8, track=0):
        """A box with 7 px corners (the design system's chips are square-cornered, never pills)."""
        w = self.tw(s, f, track) + 2 * padx
        h = line_h(f) + 2 * padv
        self.d.rounded_rectangle((x, y, x + w, y + h), radius=7, fill=bg, outline=border, width=2 if border else 0)
        self.text(x + padx, y + padv, s, f, fg, track)
        return x + w, y + h

    def chips(self, x, y, items, width):
        f = sg(500, 27)
        cx, cy = x, y
        h = line_h(f) + 20
        for s in items:
            w = self.tw(s, f) + 36
            if cx + w > x + width and cx > x:
                cx, cy = x, cy + h + 10
            self.tag(cx, cy, s, f, WHITE, bg=TINT, padx=18, padv=10)
            cx += w + 10
        return cy + h

    def label(self, x, y, s):
        """Section label: Collar Blue capitals, lightly tracked."""
        self.text(x, y, s.upper(), sg(700, 25), SKY, track=1.5)
        return y + 50

    def square(self, x, y):
        self.d.rectangle((x, y, x + 12, y + 12), fill=BLUE)

    def box(self, x, top, w, bottom, fill=SURFACE, outline=BORDER):
        self.bd.rounded_rectangle((x, top, x + w, bottom), radius=16, fill=fill, outline=outline, width=2)

    # ---- sections ---------------------------------------------------------------------------
    def topbar(self, c):
        y, s = 44, 72
        brand_mark(self.base, PAD, y, s)
        self.text(PAD + s + 22, y + 6, "BLUE COLLAR AI", font(900, 38), WHITE, track=2)
        self.text(PAD + s + 22, y + 48, "Member intro · skool.com/blue-collar-ai", sg(400, 26), BODY)
        if c.get("joined"):
            f = sg(600, 24)
            w = self.tw(c["joined"], f) + 32
            self.tag(W - PAD - w, y + 16, c["joined"], f, SKY, border=BLUE)
        return y + s + 30

    def logo(self, c, right, y):
        """Their company logo in a white tile, top right of the hero; returns the tile's width.
        Only when the business name is shown. A file that won't open is skipped, never faked."""
        path = c.get("logo")
        if not path or not c.get("business"):
            return 0
        try:
            im = Image.open(path).convert("RGBA")
        except Exception:
            return 0
        bbox = im.getbbox()  # trim empty transparent edges
        if bbox:
            im = im.crop(bbox)
        th, pad = 140, 16
        tw = int(min(300, max(th, (th - 2 * pad) * im.width / max(im.height, 1) + 2 * pad)))
        x0 = right - tw
        self.bd.rounded_rectangle((x0, y, right, y + th), radius=16, fill=SURFACE, outline=BORDER, width=2)
        im.thumbnail((tw - 2 * pad, th - 2 * pad), Image.LANCZOS)
        self.base.alpha_composite(im, (int(x0 + (tw - im.width) / 2), int(y + (th - im.height) / 2)))
        return tw

    def hero(self, c, x, y, width):
        top = y
        lw = self.logo(c, x + width, y - 6)
        fh = font(900, 112)
        head = f"HEY, I'M {c['name'].upper()}"
        while self.tw(head, fh) > width - (lw + 28 if lw else 0) and fh.size > 60:
            fh = font(900, fh.size - 6)
        self.text(x - 4, y - 14, head, fh, WHITE)
        y += line_h(fh) - 6
        if lw:  # keep the text below the logo tile
            y = max(y, top + 134 + 22)
        if c.get("business"):
            y = self.para(x, y, c["business"], sg(700, 40), width, WHITE, max_lines=2)
        if c.get("trade"):
            y = self.para(x, y + 2, c["trade"], sg(500, 34), width, BODY, max_lines=2)
        meta = " · ".join(v for v in [c.get("area"), c.get("team")] if v)
        if meta:
            y = self.para(x, y + 6, meta, sg(400, 28), width, BODY, max_lines=2)
        if c.get("role"):
            _, y = self.tag(x, y + 18, c["role"], sg(600, 26), ON_BLUE, bg=BLUE, padx=18, padv=10)
        if c.get("what_i_do"):
            y = self.para(x, y + 18, c["what_i_do"], sg(400, 27), width, BODY, max_lines=3)
        return y + 10

    def sop(self, c, x0, top, width):
        steps = c.get("steps", [])[:8]
        if not steps:
            return top
        y = self.label(x0 + IN, top + 34, c.get("steps_title", "How my business runs"))
        n = len(steps)
        per = (n + 1) // 2 if n > 4 else n
        ag, rg = 44, 52
        bw = (width - 2 * IN - ag * (per - 1)) / per
        ft, fw, fn = sg(700, 27), sg(400, 26), sg(700, 22)
        tl = [self.lines(s["step"], ft, bw - 40, 2) for s in steps]
        wl = [self.who_tool(s, fw, bw - 40) for s in steps]
        bh = 54 + max(len(a) for a in tl) * line_h(ft) + 6 + max(len(b) for b in wl) * line_h(fw) + 22
        rows = [list(range(i, min(i + per, n))) for i in range(0, n, per)]
        for ri, row in enumerate(rows):
            ry = y + ri * (bh + rg)
            for i, idx in enumerate(row):
                s = steps[idx]
                x = x0 + IN + i * (bw + ag)
                self.d.rounded_rectangle((x, ry, x + bw, ry + bh), radius=12, fill=SURFACE, outline=EDGE, width=2)
                self.text(x + 20, ry + 16, f"{idx + 1:02d}", fn, FAINT, track=2)
                if s.get("pain"):  # one plain mark on a slow step, not a blue box
                    fp = sg(700, 22)
                    pw = self.tw("Slow step", fp) + 28
                    self.tag(x + bw - 12 - pw, ry + 12, "Slow step", fp, ON_BLUE, bg=BLUE, padx=14, padv=5)
                ty = ry + 54
                for j, ln in enumerate(tl[idx]):
                    self.text(x + 20, ty + j * line_h(ft), ln, ft, WHITE)
                ty += len(tl[idx]) * line_h(ft) + 6
                for j, ln in enumerate(wl[idx]):
                    self.text(x + 20, ty + j * line_h(fw), ln, fw, BODY)
                if i < len(row) - 1:
                    ax, ay = x + bw + 6, ry + bh / 2
                    self.d.line((ax, ay, ax + ag - 22, ay), fill=FAINT, width=3)
                    self.d.polygon([(ax + ag - 12, ay), (ax + ag - 26, ay - 10), (ax + ag - 26, ay + 10)], fill=FAINT)
            if ri < len(rows) - 1:
                lx = x0 + IN + (len(row) - 1) * (bw + ag) + bw / 2
                fx = x0 + IN + bw / 2
                y1, y2 = ry + bh + 10, ry + bh + rg - 4
                mid = (y1 + y2) / 2
                for seg in ((lx, y1, lx, mid), (fx, mid, lx, mid), (fx, mid, fx, y2 - 14)):
                    self.d.line(seg, fill=FAINT, width=3)
                self.d.polygon([(fx, y2), (fx - 10, y2 - 16), (fx + 10, y2 - 16)], fill=FAINT)
        y += len(rows) * bh + (len(rows) - 1) * rg + 32
        self.box(x0, top, width, y)
        return y

    def who_tool(self, s, f, width):
        both = " · ".join(v for v in [s.get("who"), s.get("tool")] if v)
        if self.tw(both, f) <= width:
            return [both]
        out = []
        for v in (s.get("who"), s.get("tool")):
            if v:
                out.append(self.lines(v, f, width, 1)[0])
        return out[:2]

    def bottlenecks(self, c, x, top, width):
        y = self.label(x + IN, top + 34, "Biggest bottlenecks")
        if c.get("hours_lost_total"):  # the one big number: what all this costs them a week
            fb = font(900, 120)
            num = str(c["hours_lost_total"])
            self.text(x + IN - 2, y - 30, num, fb, SKY)
            nx = x + IN + self.tw(num, fb) + 22
            self.text(nx, y + 6, "HOURS A WEEK", sg(700, 26), WHITE, track=1.5)
            self.para(nx, y + 44, "on work a computer could help with", sg(400, 26),
                      x + width - IN - nx, BODY, max_lines=2)
            y += 104
            self.d.line((x + IN, y, x + width - IN, y), fill=BORDER, width=2)
            y += 22
        fh = font(900, 42)
        for i, b in enumerate(c.get("bottlenecks", [])[:3]):
            hrs = b.get("hours")
            hs = f"{hrs}h/wk" if hrs not in (None, "", "not given") else ""
            hw = self.tw(hs, fh) if hs else 0
            ft = sg(700, 32 if i == 0 else 29)
            self.square(x + IN, y + 14)
            yb = self.para(x + IN + 30, y, b["what"], ft, width - 2 * IN - 50 - hw, WHITE, max_lines=2)
            if hs:
                self.text(x + width - IN - hw, y - 8, hs, fh, SKY)
            if b.get("why"):
                yb = self.para(x + IN + 30, yb + 2, b["why"], sg(400, 26), width - 2 * IN - 30, BODY, max_lines=2)
            y = yb + 16
        return y + 12

    def goals(self, c, x, top, width):
        y = self.label(x + IN, top + 34, "What I'm here for")
        for g in c.get("goals", [])[:3]:
            self.square(x + IN, y + 13)
            y = self.para(x + IN + 30, y, g, sg(500, 28), width - 2 * IN - 30, WHITE, max_lines=2) + 18
        return y + 16

    def callout(self, c, x, top, width):
        rows = [(lab, c[k]) for lab, k in (("First thing I want to automate", "automate_first"),
                                            ("Ask me about", "ask_me_about")) if c.get(k)]
        y = top + 28
        for i, (lab, val) in enumerate(rows):
            if i:
                self.d.line((x + IN, y - 4, x + width - IN, y - 4), fill=BORDER, width=2)
                y += 14
            self.text(x + IN, y, lab.upper(), sg(700, 24), SKY, track=1.5)
            # Space Grotesk semibold: plain and easy to read
            y = self.para(x + IN, y + 36, val, sg(600, 28), width - 2 * IN, WHITE, max_lines=3) + 20
        return y + 8

    def tools(self, c, x, top, width):
        manual, tools = c.get("manual", [])[:6], c.get("tools", [])[:8]
        y = top
        if manual:
            y = self.label(x + IN, y + 34, "Still done by hand")
            y = self.chips(x + IN, y, manual, width - 2 * IN)
        if tools:
            y = self.label(x + IN, y + (30 if manual else 34), "Tools I use")
            y = self.chips(x + IN, y, tools, width - 2 * IN)
        return y + 36


def render(card, out):
    c = Card()
    top = c.topbar(card)
    has_steps = bool(card.get("steps"))
    rx, rw = PAD + LEFT + GAP, INNER - LEFT - GAP
    y_hero = c.hero(card, PAD, top, LEFT if has_steps else INNER)
    y_sop = c.sop(card, rx, top, rw) if has_steps else top
    y = max(y_hero, y_sop) + GAP

    # Row 2, on row 1's split: bottlenecks under the name; goals (+ automate first) and tools on the right.
    has_b = bool(card.get("bottlenecks") or card.get("hours_lost_total"))
    has_g = bool(card.get("goals"))
    has_c = bool(card.get("automate_first") or card.get("ask_me_about"))
    has_t = bool(card.get("manual") or card.get("tools"))
    cols = []  # (x, width, [(draw, fill, outline)])
    left = [(c.bottlenecks, SURFACE, BORDER)] if has_b else []
    mid = ([(c.goals, SURFACE, BORDER)] if has_g else []) + ([(c.callout, TINT, BLUE)] if has_c else [])
    right = [(c.tools, SURFACE, BORDER)] if has_t else []
    if left:
        cols.append((PAD, LEFT, left))
        rest_x, rest_w = rx, rw
    else:
        rest_x, rest_w = PAD, INNER
    groups = [g for g in (mid, right) if g]
    if groups:
        gw = (rest_w - GAP * (len(groups) - 1)) / len(groups) if len(groups) > 1 else rest_w
        if len(groups) == 2:
            gw = (rest_w - GAP) * 0.507
            cols.append((rest_x, gw, mid))
            cols.append((rest_x + gw + GAP, rest_w - GAP - gw, right))
        else:
            cols.append((rest_x, gw, groups[0]))
    bottom = y
    drawn = []
    for x, w, stack in cols:
        cy = y
        spans = []
        for draw, fill, outline in stack:
            end = draw(card, x, cy, w)
            spans.append([cy, end, fill, outline])
            cy = end + GAP
        drawn.append((x, w, spans))
        bottom = max(bottom, cy - GAP)
    for x, w, spans in drawn:
        spans[-1][1] = bottom  # the last panel in each column runs to the shared bottom edge
        for top_, end, fill, outline in spans:
            c.box(x, top_, w, end, fill=fill, outline=outline)

    # At least 16:10, so it fills a laptop screen.
    h = max(MIN_H, bottom + PAD)
    img = Image.alpha_composite(c.base, c.ov).crop((0, 0, W, h)).convert("RGB")
    img.save(out, "PNG", optimize=True)
    return img.size


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: welcome_card.py card.json out.png")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    size = render(data, sys.argv[2])
    print(f"wrote {sys.argv[2]} ({size[0]}x{size[1]})")
