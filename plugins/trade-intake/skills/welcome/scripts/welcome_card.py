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
readable"). Soft grey page #F5F6F8, white panels, navy ink #0A1424 for text, Collar Blue #1A5CF0
only for small accents (the ! marks, outlines, a thin bar along the top) and Deep Blue #0F3FB4
for labels and numbers. Every text colour meets WCAG AA (4.5:1) on the colour it sits on; body
text is 10:1 or better. Barlow Condensed ALL CAPS headlines, Space Grotesk for the rest. No yellow,
no lime, no red.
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
TINT = (238, 243, 253)     # #EEF3FD, behind the callout
BLUE = (26, 92, 240)       # Collar Blue #1A5CF0: ! marks, outlines, the top bar (5.1:1 on the page)
SKY = (15, 63, 180)        # Deep Blue #0F3FB4: labels and numbers (8:1 on white)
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


def font(weight, size):
    key = (weight, size)
    if key in _cache:
        return _cache[key]
    name = _face(weight, size)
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
    """The Blue Collar AI mark (the blue app icon), s px square, from ../assets."""
    for d in (HERE.parent / "assets", Path("assets"), Path(".")):
        p = d / "blue-collar-ai-mark.png"
        if p.exists():
            base.alpha_composite(Image.open(p).convert("RGBA").resize((s, s), Image.LANCZOS), (int(x), int(y)))
            return
    ImageDraw.Draw(base).rounded_rectangle((x, y, x + s, y + s), radius=s // 4, fill=BLUE + (255,))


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
    """One landscape canvas. Row 1: who they are (left) and how a job runs (right). Row 2: goals,
    bottlenecks, and by-hand plus tools. Then the automate-first band and the footer."""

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
        return lines or [""]

    def para(self, x, y, s, f, width, fill=BODY, max_lines=None):
        lines = self.wrap(s, f, width)
        if max_lines and len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,;") + "…"
        for i, ln in enumerate(lines):
            self.text(x, y + i * line_h(f), ln, f, fill)
        return y + len(lines) * line_h(f)

    def pill(self, x, y, s, f, fg, bg=None, border=None, padx=22, track=0, padv=10):
        w = self.tw(s, f, track) + 2 * padx
        h = line_h(f) + 2 * padv
        self.d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=bg, outline=border, width=2)
        self.text(x + padx, y + padv, s, f, fg, track)
        return x + w, y + h

    def pills(self, x, y, items, f, width, **kw):
        cx, cy, row_h = x, y, line_h(f) + 16
        for s in items:
            w = self.tw(s, f) + 36
            if cx + w > x + width and cx > x:
                cx, cy = x, cy + row_h + 10
            cx, _ = self.pill(cx, cy, s, f, padx=18, padv=8, **kw)
            cx += 10
        return cy + row_h

    def label(self, x, y, s):
        """Deep Blue ALL CAPS section label with a Collar Blue bar on the left."""
        f = font(700, 24)
        self.d.rectangle((x, y + 2, x + 5, y + 28), fill=BLUE)
        self.text(x + 20, y, s.upper(), f, SKY, track=3)
        return y + 52

    def box(self, x, top, w, bottom, fill=SURFACE, outline=BORDER):
        self.bd.rounded_rectangle((x, top, x + w, bottom), radius=16, fill=fill, outline=outline, width=2)

    # ---- sections ---------------------------------------------------------------------------
    def topbar(self, c):
        y, s = 44, 72
        brand_mark(self.base, PAD, y, s)
        self.text(PAD + s + 22, y + 8, "BLUE COLLAR AI", font(900, 38), WHITE, track=2)
        self.text(PAD + s + 22, y + 50, "Member intro", font(400, 22), BODY)
        if c.get("joined"):
            f = font(700, 22)
            t = c["joined"].upper()
            w = self.tw(t, f, 2) + 44
            self.pill(W - PAD - w, y + 18, t, f, SKY, border=SKY, track=2)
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
        y += line_h(fh) - 24
        self.d.rectangle((x, y, x + 150, y + 10), fill=BLUE)
        y += 34
        if lw:  # keep the text below the logo tile
            y = max(y, top + 134 + 24)
        biz = " · ".join(v for v in [c.get("business"), c.get("trade")] if v)
        if biz:
            y = self.para(x, y, biz, font(500, 36), width, WHITE, max_lines=2)
        meta = " · ".join(v for v in [c.get("area"), c.get("team")] if v)
        if meta:
            y = self.para(x, y + 4, meta, font(400, 28), width, BODY, max_lines=2)
        if c.get("role"):
            _, y = self.pill(x, y + 18, c["role"].upper(), font(700, 23), ON_BLUE, bg=BLUE, track=2)
        if c.get("what_i_do"):
            y = self.para(x, y + 18, c["what_i_do"], font(400, 27), width, BODY, max_lines=3)
        return y + 10

    def sop(self, c, x0, top, width):
        steps = c.get("steps", [])[:8]
        if not steps:
            return top
        y = self.label(x0 + IN, top + 34, c.get("steps_title", "How my business runs"))
        n = len(steps)
        per = (n + 1) // 2 if n > 4 else n
        ag, bh, rg = 44, 150, 52
        bw = (width - 2 * IN - ag * (per - 1)) / per
        rows = [steps[i:i + per] for i in range(0, n, per)]
        for ri, row in enumerate(rows):
            ry = y + ri * (bh + rg)
            for i, s in enumerate(row):
                idx = ri * per + i
                x = x0 + IN + i * (bw + ag)
                hot = bool(s.get("pain"))
                self.d.rounded_rectangle((x, ry, x + bw, ry + bh), radius=12, fill=SURFACE_2,
                                         outline=BLUE if hot else BORDER, width=3 if hot else 2)
                self.text(x + 20, ry + 16, f"{idx + 1:02d}", font(700, 24), SKY if hot else FAINT, track=2)
                ty = self.para(x + 20, ry + 50, s["step"], font(700, 30), bw - 40, WHITE, max_lines=2)
                who = " · ".join(v for v in [s.get("who"), s.get("tool")] if v)
                if who:
                    self.para(x + 20, ty + 4, who, font(400, 23), bw - 40, BODY, max_lines=2)
                if hot:
                    cx, cy = x + bw - 34, ry + 32
                    self.d.ellipse((cx - 17, cy - 17, cx + 17, cy + 17), fill=BLUE)
                    fb = font(900, 26)
                    self.text(cx - self.tw("!", fb) / 2, cy - 17, "!", fb, ON_BLUE)
                if i < len(row) - 1:
                    ax, ay = x + bw + 8, ry + bh / 2
                    self.d.line((ax, ay, ax + ag - 18, ay), fill=FAINT, width=3)
                    self.d.polygon([(ax + ag - 12, ay), (ax + ag - 24, ay - 9), (ax + ag - 24, ay + 9)], fill=FAINT)
            if ri < len(rows) - 1:
                lx = x0 + IN + (len(row) - 1) * (bw + ag) + bw / 2
                fx = x0 + IN + bw / 2
                y1, y2 = ry + bh + 8, ry + bh + rg - 4
                mid = (y1 + y2) / 2
                for seg in ((lx, y1, lx, mid), (fx, mid, lx, mid), (fx, mid, fx, y2 - 12)):
                    self.d.line(seg, fill=FAINT, width=3)
                self.d.polygon([(fx, y2 - 2), (fx - 9, y2 - 14), (fx + 9, y2 - 14)], fill=FAINT)
        y += len(rows) * bh + (len(rows) - 1) * rg + 24
        self.d.ellipse((x0 + IN, y + 2, x0 + IN + 28, y + 30), fill=BLUE)
        self.text(x0 + IN + 9, y + 1, "!", font(900, 22), ON_BLUE)
        self.text(x0 + IN + 42, y + 1, "Where it slows down or still runs by hand", font(400, 24), BODY)
        y += 66
        self.box(x0, top, width, y)
        return y

    def goals(self, c, x, top, width):
        y = self.label(x + IN, top + 34, "What I'm here for")
        for i, g in enumerate(c.get("goals", [])[:3]):
            self.text(x + IN, y - 6, f"0{i + 1}", font(900, 48), SKY)
            y = self.para(x + IN + 76, y, g, font(500, 29), width - 2 * IN - 76, WHITE, max_lines=2) + 22
        return y + 12

    def bottlenecks(self, c, x, top, width):
        y = self.label(x + IN, top + 34, "Biggest bottlenecks")
        fh = font(900, 42)
        for b in c.get("bottlenecks", [])[:3]:
            hrs = b.get("hours")
            hs = f"{hrs}h/wk" if hrs not in (None, "", "not given") else ""
            hw = self.tw(hs, fh) if hs else 0
            self.d.rectangle((x + IN, y + 10, x + IN + 13, y + 23), fill=BLUE)
            yb = self.para(x + IN + 34, y, b["what"], font(700, 31), width - 2 * IN - 54 - hw, WHITE, max_lines=2)
            if hs:
                self.text(x + width - IN - hw, y - 8, hs, fh, SKY)
            if b.get("why"):
                yb = self.para(x + IN + 34, yb + 2, b["why"], font(400, 23), width - 2 * IN - 34, BODY, max_lines=2)
            y = yb + 18
        if c.get("hours_lost_total"):
            self.d.line((x + IN, y, x + width - IN, y), fill=BORDER, width=2)
            y += 20
            big = f"{c['hours_lost_total']} HOURS"
            fb = font(900, 50)
            self.text(x + IN, y, big, fb, SKY)
            self.para(x + IN + self.tw(big, fb) + 22, y + 14, "a week on work a computer could help with",
                      font(400, 24), width - 2 * IN - self.tw(big, fb) - 22, BODY, max_lines=2)
            y += line_h(fb)
        return y + 20

    def chips(self, c, x, top, width):
        manual, tools = c.get("manual", [])[:6], c.get("tools", [])[:8]
        f = font(500, 24)
        y = top
        if manual:
            y = self.label(x + IN, y + 34, "Still done by hand")
            y = self.pills(x + IN, y, manual, f, width - 2 * IN, fg=WHITE, border=BORDER)
        if tools:
            y = self.label(x + IN, y + (24 if manual else 34), "Tools I use")
            y = self.pills(x + IN, y, tools, f, width - 2 * IN, fg=BODY, border=BORDER)
        return y + 34

    def callout(self, c, top):
        rows = [(lab, c[k]) for lab, k in (("First thing I want to automate", "automate_first"),
                                            ("Ask me about", "ask_me_about")) if c.get(k)]
        if not rows:
            return top - GAP
        gap = 60
        cw = (INNER - 2 * IN - gap * (len(rows) - 1)) / len(rows)
        ends = []
        for i, (lab, val) in enumerate(rows):
            x = PAD + IN + i * (cw + gap)
            if i:
                self.d.line((x - gap / 2, top + 30, x - gap / 2, top + 150), fill=BORDER, width=2)
            self.text(x, top + 32, lab.upper(), font(700, 22), SKY, track=3)
            # Space Grotesk semibold: plainer and easier to read than the condensed headline face
            ends.append(self.para(x, top + 70, val, font(600, 30), cw, WHITE, max_lines=2))
        bottom = max(ends) + 32
        self.box(PAD, top, INNER, bottom, fill=TINT, outline=BLUE)
        return bottom

    def footer(self, y):
        f = font(700, 22)
        self.text(PAD, y, "BLUE COLLAR AI", f, WHITE, track=4)
        x = PAD + self.tw("BLUE COLLAR AI", f, 4) + 14
        self.d.rectangle((x, y + 9, x + 10, y + 19), fill=BLUE)
        url = "skool.com/blue-collar-ai"
        fu = font(400, 22)
        self.text(W - PAD - self.tw(url, fu), y, url, fu, FAINT)


def render(card, out):
    c = Card()
    top = c.topbar(card)
    has_steps = bool(card.get("steps"))
    hero_w = LEFT if has_steps else INNER
    y_hero = c.hero(card, PAD, top, hero_w)
    y_sop = c.sop(card, PAD + LEFT + GAP, top, INNER - LEFT - GAP) if has_steps else top

    # Row 2: only the panels that have something in them, sharing the width by weight.
    panels = [(c.goals, 0.27, bool(card.get("goals"))),
              (c.bottlenecks, 0.40, bool(card.get("bottlenecks"))),
              (c.chips, 0.33, bool(card.get("manual") or card.get("tools")))]
    panels = [(fn, wt) for fn, wt, on in panels if on]
    y = max(y_hero, y_sop) + GAP
    if panels:
        avail = INNER - GAP * (len(panels) - 1)
        total = sum(wt for _, wt in panels)
        x, spans, bottom = PAD, [], y
        for fn, wt in panels:
            w = avail * wt / total
            bottom = max(bottom, fn(card, x, y, w))
            spans.append((x, w))
            x += w + GAP
        for x, w in spans:
            c.box(x, y, w, bottom)
        y = bottom + GAP
    y = c.callout(card, y)

    # At least 16:10, so it fills a laptop screen; the footer sits on the bottom edge.
    h = max(MIN_H, y + 30 + 22 + 50)
    c.footer(h - 50 - 22)
    img = Image.alpha_composite(c.base, c.ov).crop((0, 0, W, h)).convert("RGB")
    img.save(out, "PNG", optimize=True)
    return img.size


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: welcome_card.py card.json out.png")
    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    size = render(data, sys.argv[2])
    print(f"wrote {sys.argv[2]} ({size[0]}x{size[1]})")
