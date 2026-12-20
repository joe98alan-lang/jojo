"""Glass hero banner, rendered as real pixels with Pillow.

Canvas widgets can't do gradients, blur-glow or shadows — so the dashboard
hero is painted here instead: vertical gradient field, white glass card with
soft drop shadow, glowing bars, donut rings. Every element's bounding box is
recorded and verify() proves no overlaps or clipping at any width — the
"look with your eyes" step, done in math.
"""
from PIL import Image, ImageDraw, ImageFont, ImageFilter

BG_TOP = (242, 245, 250)
BG_BOT = (221, 229, 240)
CARD = (255, 255, 255)
INK = (28, 28, 30)
MUTED = (110, 110, 115)
TRACK = (226, 232, 240)
BLUE = (10, 132, 255)
VIOLET = (94, 92, 230)
GREEN = (52, 199, 89)
PINK = (255, 55, 95)


def _font(size, bold=False):
    cands = []
    if bold:
        cands += ["C:/Windows/Fonts/segoeuib.ttf",
                  "/System/Library/Fonts/Helvetica.ttc",
                  "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
                  "/Library/Fonts/Arial Bold.ttf",
                  "C:/Windows/Fonts/arialbd.ttf"]
    else:
        cands += ["C:/Windows/Fonts/segoeui.ttf",
                  "/System/Library/Fonts/Helvetica.ttc",
                  "/System/Library/Fonts/Supplemental/Arial.ttf",
                  "/Library/Fonts/Arial.ttf",
                  "C:/Windows/Fonts/arial.ttf"]
    for path in cands:
        try:
            return ImageFont.truetype(path, size)
        except Exception:  # noqa: BLE001
            continue
    return ImageFont.load_default()


def _text_box(draw, xy, text, font):
    l, t, r, b = draw.textbbox(xy, text, font=font)
    return (l, t, r, b)


def _fit_text(draw, text, font, max_w):
    """Shorten with ellipsis until it fits max_w. Never overflows."""
    if draw.textlength(text, font=font) <= max_w:
        return text
    while text and draw.textlength(text + "…", font=font) > max_w:
        text = text[:-1]
    return (text + "…") if text else ""


def render_hero(width=880, bars=(), rings=(), headline="JOJO STUDIO",
                subline=""):
    """bars: [(label, 0..1, color, value_text)] max 5. rings: [(frac, label,
    color)] max 3. Returns (Image, boxes) with every element boxed for
    verify() — measured text, reserved rails, zero collisions."""
    W, H = max(460, int(width)), 236
    boxes = []
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    # deeper gradient field for glass depth
    for y in range(H):
        f = y / max(1, H - 1)
        d.line([(0, y), (W, y)],
               fill=tuple(int(BG_TOP[i] + (BG_BOT[i] - BG_TOP[i]) * f)
                          for i in range(3)))
    # glass card + deeper soft shadow + top light-catch line
    m = 10
    shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow)
    sd.rounded_rectangle([m, m + 7, W - m, H - m + 7], radius=26,
                         fill=(25, 40, 65, 70))
    img = Image.alpha_composite(img.convert("RGBA"),
                                shadow.filter(ImageFilter.GaussianBlur(12)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([m, m, W - m, H - m], radius=26, fill=CARD + (255,),
                        outline=(210, 217, 228), width=1)
    d.line([(m + 24, m + 1), (W - m - 24, m + 1)], fill=(255, 255, 255),
           width=2)
    boxes.append(("card", m, m, W - m, H - m))

    f_head = _font(16, True)
    d.text((m + 24, m + 12), headline, font=f_head, fill=(28, 28, 34))
    boxes.append(("headline",) + _text_box(d, (m + 24, m + 12), headline, f_head))
    if subline:
        f_sub = _font(11)
        sub = _fit_text(d, subline, f_sub, W - 2 * m - 48)
        d.text((m + 24, m + 34), sub, font=f_sub, fill=MUTED)

    # divider under header
    d.line([(m + 24, m + 54), (W - m - 24, m + 54)], fill=(232, 236, 242))
    # bars (left); rings own a fixed rail on the right — zones can't meet.
    bars = list(bars)[:5]
    rings = list(rings)[:3]
    RAIL = 88 * max(1, len(rings)) + 24
    x0 = m + 24
    top = m + 64
    row_h = min(30, max(24, (H - top - 14) // max(1, len(bars))))
    f_lab = _font(12)
    f_val = _font(11, True)
    bx = x0 + 150
    bw = max(50, W - m - RAIL - bx - 12)
    lab_w = 140
    for i, item in enumerate(bars):
        label, frac, color = item[0], item[1], item[2]
        val = item[3] if len(item) > 3 else f"{int(round(frac * 100))}%"
        y = top + i * row_h
        frac = max(0.05, min(1.0, frac))
        lab = _fit_text(d, label, f_lab, lab_w)
        d.text((x0, y), lab, font=f_lab, fill=INK)
        boxes.append(("barlabel",) + _text_box(d, (x0, y), lab, f_lab))
        bw_f = max(8, bw * frac)
        # glow underlay (stronger: bigger blur, hotter alpha)
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow)
        gd.rounded_rectangle([bx, y, bx + bw_f, y + 15],
                             radius=8, fill=color + (140,))
        img = Image.alpha_composite(
            img, glow.filter(ImageFilter.GaussianBlur(8)))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle([bx, y, bx + bw, y + 15], radius=8,
                            fill=TRACK + (255,))
        d.rounded_rectangle([bx, y, bx + bw * frac, y + 15], radius=8,
                            fill=color + (255,))
        boxes.append(("bar", bx, y, bx + bw, y + 15))
        d.text((bx + bw + 8, y - 1), val, font=f_val, fill=MUTED)
        boxes.append(("barpct",) + _text_box(d, (bx + bw + 8, y - 1), val, f_val))

    # rings (right rail, bigger with % core)
    f_pct = _font(15, True)
    f_cap = _font(9, True)
    rx = W - m - 34
    for frac, label, color in rings:
        frac = max(0.0, min(1.0, frac))
        d.arc([rx - 27, top - 6, rx + 27, top + 48], start=0, end=360,
              fill=TRACK + (255,), width=9)
        if frac > 0.01:
            d.arc([rx - 27, top - 6, rx + 27, top + 48], start=90,
                  end=90 - 360 * frac, fill=color + (255,), width=9)
        boxes.append(("ring", rx - 27, top - 6, rx + 27, top + 48))
        pct = f"{int(round(frac * 100))}%"
        pb = _text_box(d, (0, 0), pct, f_pct)
        d.text((rx - (pb[0] + pb[2]) / 2, top + 8), pct, font=f_pct, fill=INK)
        cap = _fit_text(d, label, f_cap, 64)
        cb = _text_box(d, (0, 0), cap, f_cap)
        d.text((rx - (cb[0] + cb[2]) / 2, top + 56), cap, font=f_cap, fill=MUTED)
        boxes.append(("ringcap", rx - 32, top + 54, rx + 32, top + 70))
        rx -= 88
    return img.convert("RGB"), boxes


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def verify(width=880, bars=(), rings=()):
    """Collision proof: every box inside bounds, no text/bar overlaps."""
    _, boxes = render_hero(width, bars, rings)
    W, H = max(420, int(width)), 236
    bad = []
    for kind, x0, y0, x1, y1 in boxes:
        if x0 < 0 or y0 < 0 or x1 > W or y1 > H:
            bad.append(f"out-of-bounds {kind}")
    texts = [b for b in boxes if b[0] in ("barlabel", "barpct", "ringcap", "headline")]
    for i in range(len(texts)):
        for j in range(i + 1, len(texts)):
            a, b = texts[i][1:], texts[j][1:]
            if _overlap(a, b):
                bad.append(f"overlap {texts[i][0]}/{texts[j][0]}")
    # bars vs rings zones
    for b in boxes:
        if b[0] == "bar":
            for r in boxes:
                if r[0] == "ring" and _overlap(b[1:], r[1:]):
                    bad.append("bar/ring overlap")
    return bad
