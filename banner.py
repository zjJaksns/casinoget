"""Графика Liberal Gram: эмблема, брендовый баннер и персональный баннер профиля (Pillow)."""
import io
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

_here = Path(__file__).resolve()
FONTS = next((d / "assets" / "fonts" for d in (_here.parents[2], _here.parents[1])
              if (d / "assets" / "fonts").is_dir()), _here.parents[2] / "assets" / "fonts")
BRAND_DIR = FONTS.parent / "brand"

BG0, BG1 = (7, 6, 13), (22, 9, 48)
VIOLET, MAGENTA = (139, 92, 246), (236, 72, 153)
GOLD1, GOLD2 = (255, 226, 130), (232, 150, 30)
WHITE, MUTED = (246, 244, 255), (176, 166, 205)
GREEN, RED = (74, 222, 128), (251, 113, 133)


@lru_cache(maxsize=64)
def font(weight: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / f"Inter-{weight}.otf"), size)


# ───────────── примитивы ─────────────
def vgrad(size, c1, c2):
    w, h = size
    g = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGBA", size, c2 + (255,)), Image.new("RGBA", size, c1 + (255,)), g)


def hgrad(size, c1, c2):
    w, h = size
    g = Image.linear_gradient("L").rotate(90).transpose(Image.FLIP_LEFT_RIGHT).resize((w, h))
    return Image.composite(Image.new("RGBA", size, c2 + (255,)), Image.new("RGBA", size, c1 + (255,)), g)


def paint(img, fn):
    """Рисует полупрозрачное: ImageDraw на RGBA перезаписывает пиксели, поэтому рисуем на слое и смешиваем."""
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    fn(ImageDraw.Draw(layer))
    img.alpha_composite(layer)


def glow_blob(canvas, center, radius, color, alpha=150, blur=None):
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    x, y = center
    ImageDraw.Draw(layer).ellipse([x - radius, y - radius, x + radius, y + radius], fill=color + (alpha,))
    layer = layer.filter(ImageFilter.GaussianBlur(blur or radius * 0.6))
    return Image.alpha_composite(canvas, layer)


@lru_cache(maxsize=8)
def _bg(size, seed):
    w, h = size
    img = vgrad(size, BG0, BG1)
    img = glow_blob(img, (int(w * 0.78), int(h * 0.25)), int(h * 0.45), VIOLET, 120)
    img = glow_blob(img, (int(w * 0.12), int(h * 0.95)), int(h * 0.40), MAGENTA, 90)
    # лёгкие «звёзды»
    rnd = random.Random(seed)
    stars = [(rnd.randrange(w), rnd.randrange(h), rnd.choice((1, 1, 2)), rnd.randrange(30, 110))
             for _ in range(int(w * h / 14000))]

    def draw(d):
        for x, y, r, a in stars:
            d.ellipse([x - r, y - r, x + r, y + r], fill=(255, 255, 255, a))
    paint(img, draw)
    return img


def background(size, seed=7):
    return _bg(tuple(size), seed).copy()      # тяжёлый фон считается один раз


def gradient_text(img, xy, text, fnt, c1, c2, anchor="la"):
    mask = Image.new("L", img.size, 0)
    ImageDraw.Draw(mask).text(xy, text, font=fnt, fill=255, anchor=anchor)
    bbox = mask.getbbox()
    if not bbox:
        return
    grad = hgrad((bbox[2] - bbox[0], bbox[3] - bbox[1]), c1, c2)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.paste(grad, (bbox[0], bbox[1]))
    img.paste(layer, (0, 0), mask)


def glow_polyline(img, pts, color, width=8):
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(layer).line(pts, fill=color + (255,), width=width * 3, joint="curve")
    img.alpha_composite(layer.filter(ImageFilter.GaussianBlur(width * 2.2)))
    ImageDraw.Draw(img).line(pts, fill=color + (255,), width=width, joint="curve")


def crash_curve(img, x0, y0, x1, y1, color=MAGENTA, width=8, power=5.0):
    pts = []
    n = 120
    for i in range(n + 1):
        t = i / n
        k = (math.exp(power * t) - 1) / (math.exp(power) - 1)
        pts.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * k))
    glow_polyline(img, pts, color, width)
    r = width * 1.7
    ex, ey = pts[-1]
    d = ImageDraw.Draw(img)
    d.ellipse([ex - r, ey - r, ex + r, ey + r], fill=WHITE + (255,))


def rounded(img, box, radius, fill, outline=None, width=2):
    paint(img, lambda d: d.rounded_rectangle(box, radius, fill=fill, outline=outline, width=width))


# ───────────── эмблема ─────────────
@lru_cache(maxsize=16)
def emblem(size=800):
    S = size * 2
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    cx, cy, R = S // 2, int(S * 0.565), int(S * 0.31)

    img = glow_blob(img, (cx, cy), int(R * 1.05), VIOLET, 190, blur=S * 0.035)

    ring = vgrad((2 * R, 2 * R), GOLD1, GOLD2)
    m = Image.new("L", (2 * R, 2 * R), 0)
    ImageDraw.Draw(m).ellipse([0, 0, 2 * R - 1, 2 * R - 1], fill=255)
    img.paste(ring, (cx - R, cy - R), m)

    d = ImageDraw.Draw(img)
    r1 = int(R * 0.86)
    d.ellipse([cx - r1, cy - r1, cx + r1, cy + r1], fill=(13, 10, 28, 255))
    r2 = int(R * 0.78)
    d.ellipse([cx - r2, cy - r2, cx + r2, cy + r2], outline=VIOLET + (255,), width=max(3, S // 220))

    gradient_text(img, (cx, cy + int(R * 0.03)), "LG", font("Black", int(R * 0.98)), WHITE, GOLD1, anchor="mm")

    # корона
    w, h, base = int(R * 1.05), int(R * 0.55), cy - int(R * 0.97)
    pts = [(cx - w // 2, base), (cx - w // 2, base - h), (cx - w // 4, base - int(h * 0.45)),
           (cx, base - int(h * 1.12)), (cx + w // 4, base - int(h * 0.45)), (cx + w // 2, base - h),
           (cx + w // 2, base)]
    crown = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(crown).polygon(pts, fill=(255, 255, 255, 255))
    cm = crown.split()[3]
    cg = vgrad((S, S), GOLD1, GOLD2)
    img.paste(cg, (0, 0), cm)
    d = ImageDraw.Draw(img)
    rr = int(R * 0.07)
    for px, py in ((pts[1]), (pts[3]), (pts[5])):
        d.ellipse([px - rr, py - rr, px + rr, py + rr], fill=WHITE + (255,))
    d.rounded_rectangle([cx - w // 2, base - int(R * 0.02), cx + w // 2, base + int(R * 0.09)],
                        radius=int(R * 0.04), fill=GOLD2 + (255,))
    return img.resize((size, size), Image.LANCZOS)


def watermark(img, x, y, scale=1.0):
    em = emblem(int(90 * scale))
    img.alpha_composite(em, (x, y))
    d = ImageDraw.Draw(img)
    d.text((x + int(98 * scale), y + int(44 * scale)), "LIBERAL GRAM", font=font("ExtraBold", int(24 * scale)),
           fill=WHITE + (255,), anchor="lm")


# ───────────── бренд: аватар и баннер ─────────────
def make_avatar(size=1024):
    img = background((size, size), seed=3)
    img = glow_blob(img, (size // 2, size // 2), int(size * 0.34), VIOLET, 130, blur=size * 0.08)
    sf = ImageFont.truetype(str(FONTS / "DejaVuSans-Bold.ttf"), int(size * 0.12))

    def suits(d):
        for ch, (x, y) in {"♠": (0.09, 0.09), "♦": (0.83, 0.10), "♣": (0.09, 0.84), "♥": (0.83, 0.83)}.items():
            d.text((size * x, size * y), ch, font=sf, fill=(255, 255, 255, 26))
    paint(img, suits)
    img.alpha_composite(emblem(int(size * 0.92)), (int(size * 0.04), int(size * 0.04)))
    return img.convert("RGB")


def make_banner(w=1280, h=720):
    img = background((w, h), seed=11)
    crash_curve(img, -20, h - 70, w - 60, 95, MAGENTA, width=7, power=5.2)
    # затемнение под текст слева
    img.alpha_composite(emblem(470), (48, 120))

    d = ImageDraw.Draw(img)
    x = 560
    gradient_text(img, (x, 150), "LIBERAL", font("Black", 150), WHITE, (214, 190, 255))
    gradient_text(img, (x, 295), "GRAM", font("Black", 150), GOLD1, GOLD2)
    d.text((x + 4, 478), "Крипто-казино в Telegram", font=font("SemiBold", 40), fill=MUTED + (255,))

    px = x + 4
    for label, c in (("КРАШ", MAGENTA), ("МИНЫ", VIOLET), ("КОСТИ", GOLD2)):
        f = font("Bold", 28)
        tw = d.textlength(label, font=f)
        rounded(img, (px, 548, px + tw + 48, 604), 28, c + (48,), outline=c + (255,), width=2)
        d.text((px + 24, 576), label, font=f, fill=WHITE + (255,), anchor="lm")
        px += int(tw) + 48 + 16

    d.text((x + 4, 664), "Provably fair  ·  18+  ·  Играйте ответственно", font=font("Regular", 24),
           fill=(140, 132, 170, 255))
    d.text((w - 70, 64), "x1000", font=font("Black", 64), fill=WHITE + (255,), anchor="rm")
    return img.convert("RGB")


# ───────────── баннер профиля ─────────────
def _circle_avatar(photo: Image.Image | None, name: str, d_size: int):
    if photo is None:
        base = vgrad((d_size, d_size), VIOLET, MAGENTA)
        ch = (name.strip()[:1] or "?").upper()
        ImageDraw.Draw(base).text((d_size // 2, d_size // 2), ch, font=font("Black", int(d_size * 0.5)),
                                  fill=WHITE + (255,), anchor="mm")
    else:
        photo = photo.convert("RGBA")
        s = min(photo.size)
        photo = photo.crop(((photo.width - s) // 2, (photo.height - s) // 2,
                            (photo.width + s) // 2, (photo.height + s) // 2)).resize((d_size, d_size), Image.LANCZOS)
        base = photo
    m = Image.new("L", (d_size * 2, d_size * 2), 0)
    ImageDraw.Draw(m).ellipse([0, 0, d_size * 2 - 1, d_size * 2 - 1], fill=255)
    m = m.resize((d_size, d_size), Image.LANCZOS)
    out = Image.new("RGBA", (d_size, d_size), (0, 0, 0, 0))
    out.paste(base, (0, 0), m)
    return out


def _icon(img, kind, cx, cy, color=MUTED):
    d = ImageDraw.Draw(img)
    c = color + (255,)
    if kind == "bets":                     # кубик
        d.rounded_rectangle([cx - 17, cy - 17, cx + 17, cy + 17], 7, outline=c, width=3)
        for dx, dy in ((-7, -7), (0, 0), (7, 7)):
            d.ellipse([cx + dx - 3, cy + dy - 3, cx + dx + 3, cy + dy + 3], fill=c)
    elif kind == "profit":                 # график
        d.line([(cx - 17, cy + 10), (cx - 6, cy - 2), (cx + 3, cy + 5), (cx + 17, cy - 12)], fill=c, width=4, joint="curve")
        d.polygon([(cx + 17, cy - 17), (cx + 20, cy - 6), (cx + 9, cy - 9)], fill=c)
    elif kind == "dep":                    # стрелка вниз
        d.line([(cx - 12, cy - 12), (cx + 10, cy + 10)], fill=c, width=4)
        d.line([(cx - 12, cy + 12), (cx + 14, cy + 12), (cx + 14, cy - 14)], fill=c, width=4)
        d.polygon([(cx + 14, cy + 12), (cx + 2, cy + 12), (cx + 14, cy)], fill=c)
    else:                                  # стрелка вверх-вправо
        d.line([(cx - 12, cy + 12), (cx + 10, cy - 10)], fill=c, width=4)
        d.line([(cx - 14, cy - 12), (cx - 14, cy - 12)], fill=c, width=4)
        d.polygon([(cx + 14, cy - 14), (cx + 14, cy + 2), (cx - 2, cy - 14)], fill=c)


def make_profile_banner(name: str, username: str | None, photo: Image.Image | None, turnover: float,
                        bets: int, profit: float, deposits: float, withdrawals: float,
                        cur: str = "gram", premium: bool = False, w=1280, h=720) -> Image.Image:
    img = background((w, h), seed=21)
    d = ImageDraw.Draw(img)

    # аватар слева
    D = 250
    ax, ay = 190, 250
    ring = vgrad((D + 36, D + 36), GOLD1, GOLD2)
    m = Image.new("L", ((D + 36) * 2, (D + 36) * 2), 0)
    ImageDraw.Draw(m).ellipse([0, 0, (D + 36) * 2 - 1, (D + 36) * 2 - 1], fill=255)
    m = m.resize((D + 36, D + 36), Image.LANCZOS)
    img = glow_blob(img, (ax, ay), 170, VIOLET, 140, blur=40)
    img.paste(ring, (ax - (D + 36) // 2, ay - (D + 36) // 2), m)
    d = ImageDraw.Draw(img)
    d.ellipse([ax - D // 2 - 8, ay - D // 2 - 8, ax + D // 2 + 8, ay + D // 2 + 8], fill=(13, 10, 28, 255))
    img.alpha_composite(_circle_avatar(photo, name, D), (ax - D // 2, ay - D // 2))
    # корона над аватаром
    cw, ch, cb = 110, 62, ay - D // 2 - 22
    pts = [(ax - cw // 2, cb), (ax - cw // 2, cb - ch), (ax - cw // 4, cb - int(ch * .45)), (ax, cb - int(ch * 1.1)),
           (ax + cw // 4, cb - int(ch * .45)), (ax + cw // 2, cb - ch), (ax + cw // 2, cb)]
    cm = Image.new("L", img.size, 0)
    ImageDraw.Draw(cm).polygon(pts, fill=255)
    img.paste(vgrad(img.size, GOLD1, GOLD2), (0, 0), cm)
    d = ImageDraw.Draw(img)

    short = name if len(name) <= 22 else name[:21] + "…"
    d.text((ax, 470), short, font=font("Bold", 38), fill=WHITE + (255,), anchor="mm")
    if username:
        d.text((ax, 522), f"@{username}", font=font("SemiBold", 32), fill=MUTED + (255,), anchor="mm")
    if premium:
        rounded(img, (ax - 78, 560, ax + 78, 604), 22, GOLD2 + (50,), outline=GOLD2 + (255,), width=2)
        d.text((ax, 582), "★ Premium", font=font("Bold", 24), fill=GOLD1 + (255,), anchor="mm")

    # оборот
    gx = 470
    d.text((gx + 275, 112), "ОБОРОТ", font=font("SemiBold", 30), fill=MUTED + (255,), anchor="mm")
    gradient_text(img, (gx + 275, 195), f"{turnover:,.2f}".replace(",", " "), font("Black", 104), WHITE, (200, 175, 255), anchor="mm")
    d.text((gx + 275, 268), cur.upper(), font=font("Bold", 30), fill=GOLD1 + (255,), anchor="mm")

    # карточки 2x2
    cards = [("bets", "Ставок", f"{bets}", WHITE), ("profit", "Профит", f"{profit:+.2f}", GREEN if profit >= 0 else RED),
             ("dep", "Пополнений", f"{deposits:.2f}", WHITE), ("out", "Выводов", f"{withdrawals:.2f}", WHITE)]
    cw_, chh, gap = 360, 150, 14
    for i, (ic, label, val, col) in enumerate(cards):
        x = gx - 20 + (i % 2) * (cw_ + gap)
        y = 322 + (i // 2) * (chh + gap)
        rounded(img, (x, y, x + cw_, y + chh), 26, (255, 255, 255, 14), outline=(255, 255, 255, 38), width=2)
        _icon(img, ic, x + 44, y + 42)
        d.text((x + 78, y + 42), label, font=font("SemiBold", 28), fill=MUTED + (255,), anchor="lm")
        d.text((x + 26, y + 102), val, font=font("ExtraBold", 48), fill=col + (255,), anchor="lm")

    watermark(img, gx - 20, h - 74, 0.7)
    return img.convert("RGB")


def to_png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()
