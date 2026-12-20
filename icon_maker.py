"""Generate YT Automation Studio desktop icons (PNG previews + Windows .ico)."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

SIZE = 512
ASSETS = Path(__file__).resolve().parent / "assets"
_bundled = ASSETS / "fonts" / "Anton-Regular.ttf"
FONT = str(_bundled) if _bundled.exists() else "C:/Windows/Fonts/Anton-Regular.ttf"


def base(accent):
    img = Image.new("RGB", (SIZE, SIZE), (12, 12, 16))
    d = ImageDraw.Draw(img)
    # subtle diagonal sheen
    for i in range(SIZE):
        v = 12 + int(10 * (1 - abs(i - SIZE / 2) / (SIZE / 2)))
        d.line([(i, 0), (i - 120, SIZE)], fill=(v, v, v + 6))
    return img, d


def play_button(d, accent):
    # red/neon rounded square + white play triangle
    m, s = 96, SIZE - 192
    d.rounded_rectangle([m, m, m + s, m + s], radius=72, fill=accent)
    cx, cy = SIZE // 2, SIZE // 2 - 20
    tri = [(cx - 52, cy - 78), (cx - 52, cy + 78), (cx + 78, cy)]
    d.polygon(tri, fill="white")


def make(accent, name, word="JOJO"):
    img, d = base(accent)
    play_button(d, accent)
    label_text(d, word, SIZE - 128)
    img.save(str(ASSETS / f"{name}.png"))
    return img


def label_text(d, text, y, size=64, color="white"):
    try:
        f = ImageFont.truetype(FONT, size)
    except Exception:
        f = ImageFont.load_default()
    bb = d.textbbox((0, 0), text, font=f)
    d.text(((SIZE - (bb[2] - bb[0])) // 2, y), text, font=f, fill=color)


a = make((230, 33, 23), "icon_red")        # YouTube-red play
b = make((0, 255, 127), "icon_neon")       # brand-neon play
# Windows icon (multi-size); neon is the channel brand
b.save(str(ASSETS / "app.ico"),
       sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
print("icons written")
