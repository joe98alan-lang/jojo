"""JOJO Studio — line icons, drawn at runtime.

The app shipped with zero icons: six text rows in a rail and no visual anchor
anywhere, which is one of the loudest reasons it reads as a form instead of a
product. Icons are drawn here with PIL rather than shipped as .png files
because every copy of this app has to stay identical (five portable folders
and two installers), and a folder of binaries is the thing that gets forgotten
by a sync.

Every icon is stroked, not filled, at 1.6px on an 18px grid, in the caller's
colour, so an icon always matches the text level it sits beside.
"""
from PIL import Image, ImageDraw

try:
    import customtkinter as ctk
except Exception:  # noqa: BLE001
    ctk = None

_cache = {}
GRID = 18
STROKE = 2


def _canvas(size, color):
    # RGBA, fully transparent; drawn on 4x then reduced so the strokes land
    # on half-pixels instead of jittering around whole ones.
    img = Image.new("RGBA", (size * 4, size * 4), (0, 0, 0, 0))
    return img, ImageDraw.Draw(img), size * 4, _rgb(color)


def _rgb(hexstr):
    h = hexstr.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


def _line(d, pts, w, c):
    # Shapes are described on the 18px grid; the canvas is drawn at 4x, so
    # every coordinate is scaled here rather than at each call site.
    scaled = [(x * 4, y * 4) for (x, y) in pts]
    d.line(scaled, fill=c, width=w, joint="curve")


def _oval(d, box, w, c):
    (x0, y0), (x1, y1) = box
    d.ellipse([x0 * 4, y0 * 4, x1 * 4, y1 * 4], outline=c, width=w)


def _plus(d, c, w):
    _line(d, [(9, 4), (9, 14)], w, c)
    _line(d, [(4, 9), (14, 9)], w, c)


def _bulb(d, c, w):
    # A lightbulb that reads as a bulb: glass, then a distinct screw base.
    _oval(d, [(4, 2), (14, 12)], w, c)
    _line(d, [(7, 13), (11, 13)], max(1, w - 1), c)
    _line(d, [(7, 15), (11, 15)], max(1, w - 1), c)


def _sliders(d, c, w):
    # Settings: three tracks with filled handles. Outlined handles vanish at
    # 18px (the stroke is wider than the circle), so the knob is solid.
    for y, hx in ((5, 6), (9, 12), (13, 8)):
        _line(d, [(3, y), (15, y)], max(1, w - 3), c)
        d.ellipse([(hx - 2) * 4, (y - 2) * 4, (hx + 2) * 4, (y + 2) * 4],
                  fill=c, outline=c)


def _stack(d, c, w):
    _line(d, [(3, 5), (15, 5)], w, c)
    _line(d, [(3, 9), (15, 9)], w, c)
    _line(d, [(3, 13), (11, 13)], w, c)


def _chart(d, c, w):
    _line(d, [(3, 15), (15, 15)], w, c)
    _line(d, [(5, 15), (5, 10)], w, c)
    _line(d, [(9, 15), (9, 6)], w, c)
    _line(d, [(13, 15), (13, 11)], w, c)


def _clock(d, c, w):
    _oval(d, [(3, 3), (15, 15)], w, c)
    _line(d, [(9, 9), (9, 5)], w, c)
    _line(d, [(9, 9), (12, 10)], w, c)


def _gear(d, c, w):
    _oval(d, [(5, 5), (13, 13)], w, c)
    _oval(d, [(8, 8), (10, 10)], max(1, w - 1), c)
    for a, b in (((9, 2), (9, 5)), ((9, 13), (9, 16)),
                 ((2, 9), (5, 9)), ((13, 9), (16, 9)),
                 ((4, 4), (6, 6)), ((12, 12), (14, 14)),
                 ((14, 4), (12, 6)), ((6, 12), (4, 14))):
        _line(d, [a, b], max(1, w - 1), c)


def _film(d, c, w):
    # Library: a grid. Sprocket holes and overlapping frames both collapsed
    # into "a square" at 18px; four cells stays legible and reads as media.
    d.rectangle([3 * 4, 4 * 4, 15 * 4, 14 * 4], outline=c, width=w)
    _line(d, [(9, 4), (9, 14)], max(1, w - 3), c)
    _line(d, [(3, 9), (15, 9)], max(1, w - 3), c)


def _play(d, c, w):
    _line(d, [(6, 4), (14, 9), (6, 14), (6, 4)], w, c)


def _stop(d, c, w):
    d.rectangle([4 * 4, 4 * 4, 14 * 4, 14 * 4], outline=c, width=w)


def _upload(d, c, w):
    _line(d, [(9, 14), (9, 4)], w, c)
    _line(d, [(5, 8), (9, 4), (13, 8)], w, c)
    _line(d, [(3, 16), (15, 16)], w, c)


def _search(d, c, w):
    _oval(d, [(3, 3), (12, 12)], w, c)
    _line(d, [(12, 12), (16, 16)], w, c)


def _check(d, c, w):
    _line(d, [(3, 10), (7, 14), (15, 5)], w, c)


def _warn(d, c, w):
    _line(d, [(3, 14), (9, 3), (15, 14), (3, 14)], w, c)
    _line(d, [(9, 8), (9, 11)], max(1, w - 1), c)


_SHAPES = {
    "plus": _plus, "bulb": _bulb, "stack": _stack, "chart": _chart,
    "clock": _clock, "gear": _gear, "sliders": _sliders, "film": _film,
    "play": _play, "stop": _stop, "upload": _upload, "search": _search,
    "check": _check, "warn": _warn,
}


def pil(name, size=GRID, color="#C9CFD8"):
    key = (name, size, color)
    if key in _cache:
        return _cache[key]
    img, d, _, c = _canvas(size, color)
    fn = _SHAPES.get(name)
    if fn is None:
        fn = _SHAPES["plus"]
    fn(d, c, STROKE * 4)
    out = img.resize((size, size), Image.LANCZOS)
    _cache[key] = out
    return out


def icon(name, size=GRID, color="#C9CFD8"):
    """A CTkImage for `image=` on any CTk button or label."""
    p = pil(name, size, color)
    if ctk is None:
        return p
    return ctk.CTkImage(light_image=p, dark_image=p, size=(size, size))
