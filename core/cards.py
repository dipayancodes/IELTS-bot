"""Image cards in the server's look: pearl white, the red ribbon gradient, the logo and the orbit ring from the banner.

Every draw_* function takes plain data (no Discord objects) and returns PNG bytes, so they can run in a worker thread."""
from __future__ import annotations

import io
import math
import unicodedata
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

ASSETS = Path(__file__).resolve().parent.parent / "assets"
W = 1200
# Colours measured from the server's banner and emblem
BRIGHT, RED, DEEP = (228, 12, 12), (201, 4, 7), (143, 3, 3)
INK, GREY, SILVER, LINE = (21, 21, 21), (98, 98, 104), (200, 200, 204), (228, 228, 231)
WHITE, PEARL, BLUSH = (255, 255, 255), (246, 246, 248), (252, 236, 236)
SKILLS = ("Listening", "Reading", "Writing", "Speaking")


# ------------------------------------------------------------------ text
@lru_cache(maxsize=96)
def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(ASSETS / "fonts" / f"{name}.ttf"), size)


def _script(ch: str) -> str | None:
    """Which font file can draw this character. None = we have no font for it."""
    c = ord(ch)
    if c in (0x200C, 0x200D) or ch.isspace():
        return ""                                  # joins whatever is around it
    if 0x21 <= c <= 0x24F or 0x400 <= c <= 0x45F or 0x1E00 <= c <= 0x1EFF or c in (0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026):
        return "main"
    if 0x370 <= c <= 0x3FF:
        return "fb_greek"
    if 0x900 <= c <= 0x97F:
        return "fb_devanagari"
    if 0x980 <= c <= 0x9FF:
        return "fb_bengali"
    if 0x600 <= c <= 0x6FF:
        return "fb_arabic"
    return None


def clean_name(name: str, fallback: str = "Member") -> str:
    """Turn fancy Discord names into something drawable: styled letters become normal ones, emoji are dropped.
    If hardly anything is left (a script we have no font for), use the plain username."""
    s = unicodedata.normalize("NFKC", name or "")
    letters = [c for c in s if c.isalnum()]
    kept = "".join(c for c in s if _script(c) is not None)
    kept = " ".join(kept.split())
    good = [c for c in kept if c.isalnum()]
    return kept if good and len(good) * 2 >= len(letters) else fallback


def _runs(text: str) -> list[tuple[str, str]]:
    out: list[list[str]] = []
    for ch in text:
        k = _script(ch)
        if k is None:
            continue
        if out and (k == "" or k == out[-1][0]):
            out[-1][1] += ch
        else:
            out.append([k or "main", ch])
    return [(a, b) for a, b in out]


def _f(run: str, weight: str, size: int):
    return font(weight if run == "main" else run, size)


def width(text: str, weight: str, size: int) -> float:
    return sum(_f(k, weight, size).getlength(t) for k, t in _runs(text))


def fit(text: str, weight: str, size: int, room: float, smallest: int) -> tuple[str, int]:
    """Shrink the text to fit, then cut it with an ellipsis."""
    while size > smallest and width(text, weight, size) > room:
        size -= 2
    if width(text, weight, size) > room:
        while text and width(text + "…", weight, size) > room:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, size


def text(im: Image.Image, xy: tuple[float, float], s: str, weight: str = "semi", size: int = 28, fill=INK,
         align: str = "l", room: float | None = None, smallest: int = 22, halo: int = 0) -> float:
    """Draw on a baseline. align: l, m or r. Returns the width used."""
    s = str(s)
    if room:
        s, size = fit(s, weight, size, room, smallest)
    w = width(s, weight, size)
    x = xy[0] - (w if align == "r" else w / 2 if align == "m" else 0)
    d = ImageDraw.Draw(im)
    for k, t in _runs(s):
        f = _f(k, weight, size)
        d.text((x, xy[1]), t, font=f, fill=fill, anchor="ls", stroke_width=halo, stroke_fill=WHITE if halo else None)
        x += f.getlength(t)
    return w


# ------------------------------------------------------------------ shapes (antialiased)
def gradient(size: tuple[int, int], top=BRIGHT, bottom=DEEP, horizontal: bool = False) -> Image.Image:
    g = Image.linear_gradient("L")
    if horizontal:
        g = g.rotate(90)
    return ImageOps.colorize(g.resize(size), top, bottom)


def _mask(size: tuple[int, int], draw, s: int = 4) -> Image.Image:
    m = Image.new("L", (size[0] * s, size[1] * s))
    draw(ImageDraw.Draw(m), s)
    return m.resize(size, Image.LANCZOS)


def box(im: Image.Image, xy, r: int, fill=None, outline=None, line: int = 0) -> None:
    x0, y0, x1, y1 = (round(v) for v in xy)
    size = (x1 - x0, y1 - y0)
    if size[0] <= 0 or size[1] <= 0:
        return
    full = _mask(size, lambda d, s: d.rounded_rectangle((0, 0, size[0] * s - 1, size[1] * s - 1), r * s, fill=255))

    def lay(paint, m):
        im.paste(paint if isinstance(paint, Image.Image) else Image.new("RGB", size, paint), (x0, y0), m)
    if outline:
        lay(outline, full)
        inner = _mask(size, lambda d, s: d.rounded_rectangle((line * s, line * s, (size[0] - line) * s - 1, (size[1] - line) * s - 1),
                                                            max(r - line, 0) * s, fill=255))
        lay(fill or WHITE, inner)
    else:
        lay(fill, full)


def disc(im: Image.Image, cx: float, cy: float, r: float, fill, outline=None, line: int = 0) -> None:
    box(im, (cx - r, cy - r, cx + r, cy + r), round(r), fill, outline, line)


def shadow(im: Image.Image, xy, r: int, blur: int = 14, dy: int = 8, strength: int = 38) -> None:
    x0, y0, x1, y1 = (round(v) for v in xy)
    p = blur * 3
    m = Image.new("L", (x1 - x0 + 2 * p, y1 - y0 + 2 * p))
    ImageDraw.Draw(m).rounded_rectangle((p, p, p + x1 - x0, p + y1 - y0), r, fill=strength)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    im.paste(Image.new("RGB", m.size, (60, 20, 20)), (x0 - p, y0 - p + dy), m)


def _bez(p0, p1, p2, p3, n: int = 120):
    for k in range(n + 1):
        t = k / n
        a, b, c, e = (1 - t) ** 3, 3 * t * (1 - t) ** 2, 3 * t * t * (1 - t), t ** 3
        yield a * p0[0] + b * p1[0] + c * p2[0] + e * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + e * p3[1]


def _blob(im: Image.Image, pts, paint) -> None:
    s = 3
    m = Image.new("L", (im.width * s, im.height * s))
    ImageDraw.Draw(m).polygon([(x * s, y * s) for x, y in pts], fill=255)
    m = m.resize(im.size, Image.LANCZOS)
    im.paste(paint if isinstance(paint, Image.Image) else Image.new("RGB", im.size, paint), (0, 0), m)


@lru_cache(maxsize=12)
def _asset(name: str, size: int | None = None) -> Image.Image:
    im = Image.open(ASSETS / f"{name}.png")
    im.load()
    if size:
        im = im.resize((size, round(size * im.height / im.width)), Image.LANCZOS)
    return im


@lru_cache(maxsize=8)
def _background(h: int) -> Image.Image:
    """Pearl sheet, dotted world map, and the banner's ribbon corners."""
    im = gradient((W, h), (255, 255, 255), (240, 240, 243))
    mp = _asset("map", 1080)
    im.paste(Image.new("RGB", mp.size, (214, 214, 219)), (150, round(h / 2 - mp.height / 2) - 10), mp.point(lambda v: v * 0.55))
    red = gradient((W, h), BRIGHT, DEEP, horizontal=True)
    # top-left: silver ribbon, white gap, red sheet with a darker fold
    _blob(im, [(0, 0), (452, 0), *_bez((452, 0), (250, 26), (96, 78), (0, 236))], (222, 222, 226))
    _blob(im, [(0, 0), (404, 0), *_bez((404, 0), (214, 22), (78, 66), (0, 204))], WHITE)
    _blob(im, [(0, 0), (356, 0), *_bez((356, 0), (188, 16), (60, 52), (0, 168))], red)
    _blob(im, [(0, 0), (204, 0), *_bez((204, 0), (116, 20), (40, 34), (0, 104))], DEEP)
    # bottom-right: the same ribbon, turned round
    r = lambda pts: [(W - x, h - y) for x, y in pts]
    flip = red.transpose(Image.FLIP_LEFT_RIGHT)
    _blob(im, r([(0, 0), (520, 0), *_bez((520, 0), (300, 14), (90, 34), (0, 132))]), (222, 222, 226))
    _blob(im, r([(0, 0), (470, 0), *_bez((470, 0), (260, 10), (76, 26), (0, 108))]), WHITE)
    _blob(im, r([(0, 0), (420, 0), *_bez((420, 0), (230, 8), (60, 20), (0, 84))]), flip)
    _blob(im, r([(0, 0), (230, 0), *_bez((230, 0), (130, 8), (36, 14), (0, 46))]), DEEP)
    return im


def canvas(h: int, logo: int = 168) -> Image.Image:
    im = _background(h).copy()
    lg = _asset("logo", logo)
    im.paste(lg, (W - logo - 40, 26), lg)
    return im


def _orbit(im: Image.Image, cx: float, cy: float, r: float, front: bool) -> None:
    """The ring that circles the globe in the banner, here circling the member's picture."""
    a, b, tilt = r * 1.30, r * 0.44, math.radians(-15)
    outer, inner = [], []
    lo, hi = (0, 180) if front else (180, 360)
    for deg in range(lo, hi + 1, 2):
        t = math.radians(deg)
        thick = (0.035 + 0.075 * max(0.0, math.sin(t))) * r if front else 0.035 * r
        for pts, k in ((outer, thick / 2), (inner, -thick / 2)):
            x, y = (a + k) * math.cos(t), (b + k) * math.sin(t)
            pts.append((cx + x * math.cos(tilt) - y * math.sin(tilt), cy + 0.30 * r + x * math.sin(tilt) + y * math.cos(tilt)))
    _blob(im, outer + inner[::-1], gradient(im.size, BRIGHT, DEEP, horizontal=True) if front else (214, 120, 120))


def picture(im: Image.Image, avatar: bytes | None, name: str, cx: float, cy: float, r: int, ring: int = 6, orbit: bool = False) -> None:
    if orbit:
        shadow(im, (cx - r, cy - r, cx + r, cy + r), r)
        _orbit(im, cx, cy, r, False)
    disc(im, cx, cy, r, WHITE)
    q = r - ring
    if ring:
        disc(im, cx, cy, r, gradient((2 * r, 2 * r)))
        disc(im, cx, cy, r - max(2, ring // 2), WHITE)
    face = None
    if avatar:
        try:
            src = Image.open(io.BytesIO(avatar)).convert("RGBA")
            flat = Image.new("RGBA", src.size, WHITE + (255,))
            face = ImageOps.fit(Image.alpha_composite(flat, src).convert("RGB"), (2 * q, 2 * q), Image.LANCZOS)
        except Exception:
            face = None
    if face is None:
        face = gradient((2 * q, 2 * q))
        first = next((c for c in name if c.isalnum()), "?").upper()
        text(face, (q, q + q * 0.36), first, "black", max(12, round(q * 1.0)), WHITE, "m")
    disc(im, cx, cy, q, face)
    if orbit:
        _orbit(im, cx, cy, r, True)


def bar(im: Image.Image, x0: float, y0: float, x1: float, frac: float, h: int = 26) -> None:
    box(im, (x0, y0, x1, y0 + h), h // 2, LINE)
    frac = min(1.0, max(0.0, frac))
    if frac > 0:
        w = max(h, round((x1 - x0) * frac))
        box(im, (x0, y0, x0 + w, y0 + h), h // 2, gradient((w, h), DEEP, BRIGHT, horizontal=True))


def icon(im: Image.Image, skill: str, cx: float, cy: float, r: int, on: bool = True) -> None:
    """The emblem's skill icons: red when they matter, silver when they don't."""
    disc(im, cx, cy, r, WHITE, gradient((2 * r, 2 * r)) if on else SILVER, 4 if on else 3)
    m = _asset(f"icon_{skill.lower()}", round(r * 1.66))
    im.paste(gradient(m.size, RED, DEEP) if on else Image.new("RGB", m.size, (176, 176, 182)), (round(cx - m.width / 2), round(cy - m.height / 2)), m)


def stats(im: Image.Image, x0: float, x1: float, y: float, items: list[tuple[str, str]], size: int = 46) -> None:
    """A row of figures with their names underneath, split by thin red lines like the skills row in the logo."""
    n = len(items)
    step = (x1 - x0) / n
    for k, (label, value) in enumerate(items):
        x = x0 + k * step
        if k:
            box(im, (x - 22, y - 38, x - 20, y + 34), 1, (226, 130, 130))
        text(im, (x, y), value, "black", size, INK, room=step - 40, smallest=24)
        text(im, (x, y + 36), label, "semi", 24, GREY, room=step - 36, smallest=18)


def png(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG", compress_level=6)
    return b.getvalue()


def _head(im: Image.Image, d: dict, y: float = 118) -> None:
    text(im, (372, y), d["name"], "black", 60, INK, room=W - 372 - 236, smallest=34)
    text(im, (372, y + 48), d["sub"], "bold", 32, RED, room=W - 372 - 236, smallest=22)


# ------------------------------------------------------------------ cards
def draw_rank(d: dict) -> bytes:
    im = canvas(470)
    picture(im, d["avatar"], d["name"], 196, 226, 112, orbit=True)
    _head(im, d)
    stats(im, 372, 1140, 268, d["stats"])
    y = 372
    text(im, (372, y - 16), d["bar_left"], "bold", 26, INK)
    text(im, (1140, y - 16), d["bar_right"], "semi", 24, GREY, "r")
    bar(im, 372, y, 1140, d["frac"], 28)
    return png(im)


def draw_stat(d: dict) -> bytes:
    """Picture, name, headline and up to three figures; optionally a progress bar or a row of seven day marks."""
    extra = d.get("bar") or d.get("days") is not None
    im = canvas(470 if extra else 400)
    picture(im, d["avatar"], d["name"], 196, 226 if extra else 200, 112, orbit=True)
    _head(im, d)
    stats(im, 372, 1140, 268, d["stats"])
    if d.get("bar"):
        left, right, frac = d["bar"]
        text(im, (372, 356), left, "bold", 26, INK)
        text(im, (1140, 356), right, "semi", 24, GREY, "r")
        bar(im, 372, 372, 1140, frac, 28)
    elif d.get("days") is not None:
        for k in range(7):
            cx, on = 396 + k * 72, k < d["days"]
            disc(im, cx, 372, 24, gradient((48, 48)) if on else WHITE, None if on else SILVER, 0 if on else 3)
            if on:
                m = _mask((48, 48), lambda q, s: q.line([(14 * s, 25 * s), (21 * s, 32 * s), (34 * s, 17 * s)], fill=255, width=5 * s, joint="curve"))
                im.paste(Image.new("RGB", (48, 48), WHITE), (cx - 24, 348), m)
        text(im, (396 + 7 * 72 - 20, 381), d["days_note"], "semi", 24, GREY, room=230, smallest=18)
    return png(im)


def draw_profile(d: dict) -> bytes:
    im = canvas(740)
    picture(im, d["avatar"], d["name"], 196, 226, 112, orbit=True)
    _head(im, d)
    stats(im, 372, 1140, 268, d["stats"])
    x0, y0, x1, y1 = 56, 392, W - 56, 664
    shadow(im, (x0, y0, x1, y1), 34)
    box(im, (x0, y0, x1, y1), 34, WHITE, gradient((x1 - x0, y1 - y0)), 4)
    if not d["has"]:
        text(im, (W / 2, 520), d["empty"][0], "black", 38, INK, "m", room=980)
        text(im, (W / 2, 570), d["empty"][1], "semi", 27, GREY, "m", room=980)
        return png(im)
    for k, (label, value) in enumerate(d["facts"]):
        y = y0 + 66 + k * 74
        text(im, (x0 + 44, y), label, "semi", 25, GREY)
        text(im, (x0 + 210, y + 2), value, "black", 34, RED if k == 1 else INK, room=276, smallest=22)
        if k < len(d["facts"]) - 1:
            box(im, (x0 + 44, y + 26, x0 + 486, y + 28), 1, LINE)
    box(im, (584, y0 + 40, 586, y1 - 40), 1, (226, 130, 130))
    for k, s in enumerate(SKILLS):
        cx, on = 658 + k * 128, s == d["weak"]
        icon(im, s, cx, y0 + 116, 56 if on else 48, on)
        text(im, (cx, y0 + 204), s, "bold" if on else "semi", 23, INK if on else GREY, "m")
        if on:
            box(im, (cx - 46, y0 + 218, cx + 46, y0 + 250), 16, gradient((92, 32), BRIGHT, DEEP))
            text(im, (cx, y0 + 241), "Focus", "bold", 20, WHITE, "m")
    return png(im)


def draw_userinfo(d: dict) -> bytes:
    # lay the role chips out first, so the card is only as tall as it needs to be
    rows: list[list[tuple[str, tuple, float]]] = [[]]
    x = 0.0
    for name, colour in d["roles"]:
        name, _ = fit(name, "semi", 23, 330, 23)
        w = width(name, "semi", 23) + 58
        if x + w > 1010 and rows[-1]:
            rows.append([])
            x = 0.0
        rows[-1].append((name, colour, w))
        x += w + 12
    hidden = d["more_roles"] + sum(len(r) for r in rows[3:])
    rows = rows[:3]
    y0 = 520
    y1 = y0 + 78 + 54 * len(rows) + 14
    im = canvas(y1 + 76)
    picture(im, d["avatar"], d["name"], 196, 226, 112, orbit=True)
    _head(im, d)
    stats(im, 372, 1140, 268, d["stats"])
    stats(im, 78, 1140, 440, d["stats2"], 36)
    shadow(im, (56, y0, W - 56, y1), 30)
    box(im, (56, y0, W - 56, y1), 30, WHITE, gradient((W - 112, y1 - y0)), 4)
    text(im, (92, y0 + 50), "Roles", "black", 28, INK)
    if hidden > 0:
        text(im, (W - 92, y0 + 50), f"and {hidden} more", "semi", 23, GREY, "r")
    if not d["roles"]:
        text(im, (92, y0 + 104), "No roles", "semi", 24, GREY)
    for r, row in enumerate(rows):
        x = 92.0
        for name, colour, w in row:
            y = y0 + 72 + r * 54
            box(im, (x, y, x + w, y + 42), 21, PEARL, LINE, 2)
            disc(im, x + 24, y + 21, 8, colour)
            text(im, (x + 42, y + 29), name, "semi", 23, INK)
            x += w + 12
    return png(im)


def draw_board(d: dict) -> bytes:
    """Podium for the first three, then a list. rows: [{name, avatar, value, note, score}]"""
    rows = d["rows"]
    rest = rows[3:10]
    top = 196
    podium_h = 316
    h = top + podium_h + (26 + 74 * len(rest) if rest else 0) + 92
    im = canvas(h, 150)
    text(im, (372, 106), d["title"], "black", 52, INK, room=590, smallest=34)
    text(im, (372, 150), d["sub"], "semi", 26, GREY, room=590, smallest=20)
    if not rows:
        text(im, (W / 2, top + 150), d["empty"], "bold", 32, GREY, "m", room=1000)
        return png(im)
    slots = {0: (W / 2, 0, 74), 1: (W / 2 - 366, 40, 60), 2: (W / 2 + 366, 40, 60)}
    for k in (1, 2, 0):
        if k >= len(rows):
            continue
        r = rows[k]
        cx, drop, rad = slots[k]
        xy = (cx - 172, top + drop, cx + 172, top + podium_h)
        shadow(im, xy, 30)
        if k == 0:
            box(im, xy, 30, gradient((344, podium_h), BRIGHT, DEEP))
        else:
            box(im, xy, 30, WHITE, gradient((344, podium_h - drop)), 4)
        ay = top + drop + rad + 24
        picture(im, r["avatar"], r["name"], cx, ay, rad, 5)
        if k == 0:
            disc(im, cx, ay + rad, 24, WHITE)
            text(im, (cx, ay + rad + 10), "1", "black", 28, RED, "m")
        else:
            disc(im, cx, ay + rad, 21, gradient((42, 42)))
            text(im, (cx, ay + rad + 9), str(k + 1), "black", 25, WHITE, "m")
        ink, soft = (WHITE, (255, 214, 214)) if k == 0 else (INK, GREY)
        by = ay + rad + (64 if k == 0 else 58)
        text(im, (cx, by), r["name"], "black", 30, ink, "m", room=300, smallest=20)
        text(im, (cx, by + 34), f"{r['value']} · {r['note']}" if r["note"] else r["value"], "bold", 23, soft, "m", room=308, smallest=17)
    best = max(r["score"] for r in rows) or 1
    y = top + podium_h + 26
    for k, r in enumerate(rest, 4):
        box(im, (62, y, W - 62, y + 64), 20, WHITE, LINE, 2)
        text(im, (104, y + 42), str(k), "black", 28, RED, "m")
        picture(im, r["avatar"], r["name"], 166, y + 32, 25, 0)
        text(im, (210, y + 42), r["name"], "bold", 27, INK, room=380, smallest=19)
        bar(im, 620, y + 26, 850, r["score"] / best, 12)
        text(im, (W - 92, y + 42), f"{r['value']} · {r['note']}" if r["note"] else r["value"], "bold", 24, INK, "r", room=236, smallest=17)
        y += 74
    return png(im)


def draw_band(d: dict) -> bytes:
    im = canvas(520)
    text(im, (372, 112), "Your overall band", "black", 50, INK, room=590)
    text(im, (372, 156), d["note"], "semi", 26, GREY, room=590, smallest=20)
    shadow(im, (56, 216, W - 56, 448), 34)
    box(im, (56, 216, W - 56, 448), 34, WHITE, gradient((W - 112, 232)), 4)
    box(im, (56, 216, 330, 448), 34, gradient((274, 232), BRIGHT, DEEP))
    text(im, (193, 366), d["overall"], "black", 104, WHITE, "m")
    text(im, (193, 414), "overall", "bold", 27, (255, 214, 214), "m")
    for k, (s, v) in enumerate(zip(SKILLS, d["scores"])):
        cx = 432 + k * 200
        icon(im, s, cx, 288, 46)
        text(im, (cx, 382), v, "black", 42, INK, "m")
        text(im, (cx, 418), s, "semi", 24, GREY, "m")
    return png(im)


def draw_progress(d: dict) -> bytes:
    im = canvas(800)
    picture(im, d["avatar"], d["name"], 196, 176, 92, orbit=True)
    _head(im, d, 104)
    x0, y0, x1, y1 = 56, 306, W - 56, 560
    shadow(im, (x0, y0, x1, y1), 30)
    box(im, (x0, y0, x1, y1), 30, WHITE, gradient((x1 - x0, y1 - y0)), 4)
    vals = d["line"]
    lo = max(0, math.floor(min(vals)) - (0 if min(vals) % 1 else 1))
    hi = min(9, math.ceil(max(vals)) + (0 if max(vals) % 1 else 1))
    hi = max(hi, lo + 2)
    gx0, gx1, gy0, gy1 = x0 + 96, x1 - 60, y0 + 48, y1 - 40
    Y = lambda v: gy1 - (v - lo) / (hi - lo) * (gy1 - gy0)
    for v in range(lo, hi + 1):
        box(im, (gx0 - 16, Y(v), gx1 + 16, Y(v) + 2), 1, LINE)
        text(im, (gx0 - 34, Y(v) + 9), str(v), "semi", 23, GREY, "r")
    n = len(vals)
    pts = [(gx0 + (gx1 - gx0) * (k / (n - 1) if n > 1 else 0.5), Y(v)) for k, v in enumerate(vals)]
    if n > 1:
        area = _mask(im.size, lambda q, s: q.polygon([(x * s, y * s) for x, y in [(pts[0][0], gy1), *pts, (pts[-1][0], gy1)]], fill=34), 2)
        im.paste(Image.new("RGB", im.size, BRIGHT), (0, 0), area)
        line = _mask(im.size, lambda q, s: q.line([(x * s, y * s) for x, y in pts], fill=255, width=6 * s, joint="curve"), 2)
        im.paste(Image.new("RGB", im.size, RED), (0, 0), line)
    for k, ((x, y), v) in enumerate(zip(pts, vals)):
        last = k == n - 1
        disc(im, x, y, 11 if last else 8, RED if last else WHITE, None if last else RED, 0 if last else 4)
        if last or n <= 8:
            text(im, (x, y - 20), f"{v:g}", "black" if last else "bold", 28 if last else 22, RED if last else INK, "m", halo=5)
    for k, (s, now, change) in enumerate(d["skills"]):
        x = 116 + k * 268
        icon(im, s, x, 650, 48, now is not None)
        text(im, (x + 64, 648), f"{now:g}" if now is not None else "–", "black", 42, INK)
        text(im, (x + 64, 682), s, "semi", 23, GREY)
        if change:
            up = change > 0
            w = width(f"{now:g}", "black", 42)
            text(im, (x + 64 + w + 12, 646), f"{change:+g}", "bold", 24, RED if up else GREY)
    return png(im)


DRAW = {"rank": draw_rank, "stat": draw_stat, "profile": draw_profile, "userinfo": draw_userinfo, "board": draw_board,
        "band": draw_band, "progress": draw_progress}
