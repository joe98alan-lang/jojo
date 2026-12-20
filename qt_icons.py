"""JOJO Studio -- the Qt icon set.

Qt has no icons of its own worth shipping (QStyle standard pixmaps look like
Windows 95) and this product cannot depend on an icon font: the offscreen
platform resolves no font family at all, and a missing "Segoe Fluent Icons"
turns every glyph into a tofu box. So every glyph here is drawn with QPainter
from a 24-unit grid, which means it is antialiased, tintable to any theme
colour, crisp at any device pixel ratio, and identical in a screenshot.

Names are the only contract. `icon(name, size, color)` returns a QIcon;
`png(name, color, size, path)` writes the same drawing to a file, which the
stylesheet needs for checkbox ticks and combo arrows (QSS cannot embed a
QIcon).
"""
from PySide6 import QtCore, QtGui

import theme as T

# name -> (colour, size) -> QPixmap, so a repaint of the sidebar does not
# re-rasterise forty glyphs every time the active row moves.
_CACHE = {}

_GRID = 24.0


class _Pen:
    """Tiny drawing shim: everything is authored on a 24x24 grid with a
    2-unit round stroke, the same weight as the product's wordmark."""

    def __init__(self, p):
        self.p = p

    def line(self, x1, y1, x2, y2):
        self.p.drawLine(QtCore.QPointF(x1, y1), QtCore.QPointF(x2, y2))

    def poly(self, pts, close=False):
        path = QtGui.QPainterPath()
        path.moveTo(pts[0][0], pts[0][1])
        for x, y in pts[1:]:
            path.lineTo(x, y)
        if close:
            path.closeSubpath()
        self.p.drawPath(path)

    def circle(self, cx, cy, r):
        self.p.drawEllipse(QtCore.QPointF(cx, cy), r, r)

    def ring(self, cx, cy, r):
        self.p.drawEllipse(QtCore.QRectF(cx - r, cy - r, 2 * r, 2 * r))

    def arc(self, x, y, w, h, start_deg, span_deg):
        self.p.drawArc(QtCore.QRectF(x, y, w, h), start_deg * 16,
                       span_deg * 16)

    def rrect(self, x, y, w, h, r):
        self.p.drawRoundedRect(QtCore.QRectF(x, y, w, h), r, r)

    def dot(self, cx, cy, r=1.05):
        self.p.setBrush(self.p.pen().color())
        self.p.drawEllipse(QtCore.QPointF(cx, cy), r, r)
        self.p.setBrush(QtCore.Qt.BrushStyle.NoBrush)

    def tri(self, pts):
        self.p.setBrush(self.p.pen().color())
        self.poly(pts, close=True)
        self.p.setBrush(QtCore.Qt.BrushStyle.NoBrush)


def _gear(d):
    d.ring(12, 12, 3.2)
    d.arc(5.2, 5.2, 13.6, 13.6, 0, 360)
    for a in range(0, 360, 45):
        import math
        r1, r2 = 6.9, 9.1
        cx, cy = 12.0, 12.0
        d.line(cx + r1 * math.cos(math.radians(a)),
               cy + r1 * math.sin(math.radians(a)),
               cx + r2 * math.cos(math.radians(a)),
               cy + r2 * math.sin(math.radians(a)))


_SHAPES = {
    # --- navigation ---
    "sparkle": lambda d: (
        d.poly([(11.2, 3.2), (13.0, 8.9), (18.6, 10.6), (13.0, 12.4),
                (11.2, 18.0), (9.5, 12.4), (3.9, 10.6), (9.5, 8.9)], True),
        d.poly([(18.4, 14.6), (19.2, 17.0), (21.5, 17.8), (19.2, 18.6),
                (18.4, 21.0), (17.6, 18.6), (15.3, 17.8), (17.6, 17.0)],
               True)),
    "bulb": lambda d: (
        d.arc(6.2, 4.2, 11.6, 11.6, 20, 320),
        d.line(9.4, 15.6, 14.6, 15.6),
        d.line(10.4, 18.6, 13.6, 18.6),
        d.line(9.4, 15.6, 10.4, 18.6),
        d.line(14.6, 15.6, 13.6, 18.6)),
    "library": lambda d: (
        d.rrect(3.6, 3.6, 7.2, 7.2, 1.8), d.rrect(13.2, 3.6, 7.2, 7.2, 1.8),
        d.rrect(3.6, 13.2, 7.2, 7.2, 1.8), d.rrect(13.2, 13.2, 7.2, 7.2, 1.8)),
    "trending": lambda d: (
        d.poly([(3.4, 17.2), (9.2, 11.4), (13.0, 15.2), (20.4, 7.6)]),
        d.poly([(15.6, 7.6), (20.4, 7.6), (20.4, 12.4)])),
    "crew": lambda d: (
        d.circle(9.4, 8.4, 3.1),
        d.arc(4.4, 13.2, 10.0, 9.0, 25, 130),
        d.circle(17.4, 9.6, 2.4),
        d.arc(13.8, 13.6, 7.6, 7.4, 30, 110)),
    "gear": _gear,
    "youtube": lambda d: (
        d.rrect(2.8, 6.0, 18.4, 12.0, 3.4),
        d.tri([(10.0, 9.4), (15.4, 12.0), (10.0, 14.6)])),
    "instagram": lambda d: (
        d.rrect(4.0, 4.0, 16.0, 16.0, 4.6),
        d.ring(12.0, 12.0, 4.0), d.dot(16.9, 7.1, 1.0)),
    "sliders": lambda d: (
        d.line(3.6, 8.4, 20.4, 8.4), d.ring(9.4, 8.4, 2.5),
        d.line(3.6, 15.6, 20.4, 15.6), d.ring(15.0, 15.6, 2.5)),

    # --- actions ---
    "play": lambda d: d.tri([(7.4, 4.8), (19.4, 12.0), (7.4, 19.2)]),
    "stop": lambda d: d.rrect(6.2, 6.2, 11.6, 11.6, 2.2),
    "pause": lambda d: (d.line(9.4, 6.2, 9.4, 17.8),
                        d.line(14.6, 6.2, 14.6, 17.8)),
    "refresh": lambda d: (
        d.arc(5.0, 5.0, 14.0, 14.0, 60, 250),
        d.poly([(19.0, 5.4), (19.4, 10.2), (14.6, 9.8)])),
    "upload": lambda d: (
        d.line(12.0, 15.4, 12.0, 4.4),
        d.poly([(7.6, 8.8), (12.0, 4.4), (16.4, 8.8)]),
        d.poly([(4.2, 14.4), (4.2, 19.6), (19.8, 19.6), (19.8, 14.4)])),
    "download": lambda d: (
        d.line(12.0, 4.6, 12.0, 15.6),
        d.poly([(7.6, 11.2), (12.0, 15.6), (16.4, 11.2)]),
        d.poly([(4.2, 14.4), (4.2, 19.6), (19.8, 19.6), (19.8, 14.4)])),
    "check": lambda d: d.poly([(4.8, 12.8), (9.6, 17.6), (19.2, 6.6)]),
    "close": lambda d: (d.line(6.4, 6.4, 17.6, 17.6),
                        d.line(17.6, 6.4, 6.4, 17.6)),
    "plus": lambda d: (d.line(12.0, 5.2, 12.0, 18.8),
                       d.line(5.2, 12.0, 18.8, 12.0)),
    "eye": lambda d: (
        d.poly([(2.6, 12.0), (6.4, 6.8), (17.6, 6.8), (21.4, 12.0),
                (17.6, 17.2), (6.4, 17.2)], True),
        d.circle(12.0, 12.0, 3.0)),
    "eye-off": lambda d: (
        d.poly([(2.6, 12.0), (6.4, 6.8), (17.6, 6.8), (21.4, 12.0),
                (17.6, 17.2), (6.4, 17.2)], True),
        d.line(4.4, 19.6, 19.6, 4.4)),
    "link": lambda d: (d.ring(8.8, 12.0, 4.2), d.ring(15.2, 12.0, 4.2)),
    "search": lambda d: (d.circle(10.6, 10.6, 5.8),
                         d.line(15.0, 15.0, 19.8, 19.8)),
    "folder": lambda d: d.poly([(3.2, 6.6), (9.4, 6.6), (11.4, 9.0),
                                (20.8, 9.0), (20.8, 18.4), (3.2, 18.4)],
                               True),
    "key": lambda d: (d.circle(8.2, 12.0, 4.2), d.line(12.4, 12.0, 20.6, 12.0),
                      d.line(17.2, 12.0, 17.2, 15.4),
                      d.line(20.0, 12.0, 20.0, 16.2)),
    "clock": lambda d: (d.ring(12, 12, 8.0), d.line(12.0, 7.4, 12.0, 12.4),
                        d.line(12.0, 12.4, 15.4, 14.6)),
    "chevron": lambda d: d.poly([(9.4, 5.6), (15.4, 12.0), (9.4, 18.4)]),
    "chevron-down": lambda d: d.poly([(6.4, 9.8), (12.0, 15.4),
                                      (17.6, 9.8)]),
    "chevron-up": lambda d: d.poly([(6.4, 14.2), (12.0, 8.6), (17.6, 14.2)]),
    "arrow-right": lambda d: (d.line(4.4, 12.0, 18.6, 12.0),
                              d.poly([(14.6, 8.0), (18.6, 12.0),
                                      (14.6, 16.0)])),
    "external": lambda d: (d.poly([(13.6, 4.6), (19.6, 4.6), (19.6, 10.6)]),
                           d.line(19.6, 4.6, 11.4, 12.8),
                           d.poly([(16.4, 12.6), (16.4, 19.6), (4.6, 19.6),
                                   (4.6, 7.8), (11.4, 7.8)])),
    "trash": lambda d: (d.line(4.4, 7.2, 19.6, 7.2),
                        d.line(9.6, 7.2, 9.6, 4.6),
                        d.line(14.4, 7.2, 14.4, 4.6),
                        d.line(9.6, 4.6, 14.4, 4.6),
                        d.poly([(6.4, 7.2), (7.4, 19.8), (16.6, 19.8),
                                (17.6, 7.2)]),
                        d.line(10.4, 11.0, 10.6, 16.4),
                        d.line(13.6, 11.0, 13.4, 16.4)),
    "mic": lambda d: (d.rrect(9.4, 3.2, 5.2, 10.4, 2.6),
                      d.arc(6.0, 8.4, 12.0, 9.0, 200, 140),
                      d.line(12.0, 17.4, 12.0, 20.6),
                      d.line(8.6, 20.6, 15.4, 20.6)),
    "doc": lambda d: (d.poly([(6.2, 3.6), (14.6, 3.6), (18.6, 7.8),
                              (18.6, 20.4), (6.2, 20.4)], True),
                      d.poly([(14.4, 3.8), (14.4, 8.0), (18.4, 8.0)]),
                      d.line(9.2, 12.2, 15.6, 12.2),
                      d.line(9.2, 15.6, 15.6, 15.6)),
    "shield": lambda d: d.poly([(12.0, 3.4), (19.4, 6.4), (19.4, 12.4),
                                (12.0, 20.2), (4.6, 12.4), (4.6, 6.4)], True),
    "bolt": lambda d: d.poly([(13.6, 3.2), (6.4, 13.4), (11.6, 13.4),
                              (10.4, 20.8), (17.6, 10.4), (12.4, 10.4)],
                             True),
    "warn": lambda d: (d.poly([(12.0, 3.8), (21.0, 19.6), (3.0, 19.6)], True),
                       d.line(12.0, 9.6, 12.0, 14.2),
                       d.dot(12.0, 16.8)),
    "info": lambda d: (d.ring(12, 12, 8.2), d.dot(12.0, 8.2),
                       d.line(12.0, 11.4, 12.0, 16.4)),
    "cpu": lambda d: (d.rrect(6.4, 6.4, 11.2, 11.2, 2.0),
                      d.rrect(10.0, 10.0, 4.0, 4.0, 1.0),
                      *[d.line(x, 6.4, x, 3.4) for x in (9.6, 12.0, 14.4)],
                      *[d.line(x, 17.6, x, 20.6) for x in (9.6, 12.0, 14.4)],
                      *[d.line(6.4, y, 3.4, y) for y in (9.6, 12.0, 14.4)],
                      *[d.line(17.6, y, 20.6, y) for y in (9.6, 12.0, 14.4)]),
    "dot": lambda d: d.circle(12.0, 12.0, 3.4),
}


def pixmap(name, size=16, color=T.BODY):
    key = (name, int(size), color)
    hit = _CACHE.get(key)
    if hit is not None:
        return hit
    dpr = 2
    pm = QtGui.QPixmap(int(size) * dpr, int(size) * dpr)
    pm.setDevicePixelRatio(dpr)
    pm.fill(QtCore.Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, True)
    p.scale(size / _GRID, size / _GRID)
    pen = QtGui.QPen(QtGui.QColor(color))
    # A 2-unit stroke is the wordmark's weight at 24px. Scaled down to the
    # 11-16px these glyphs actually ship at, it lands under one device pixel
    # and antialiasing washes it to a speck -- which is how a sidebar of
    # icons ended up reading as blank grey bars. Thicken as the size drops.
    pen.setWidthF(max(2.0, 34.0 / max(10.0, float(size))))
    pen.setCapStyle(QtCore.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(QtCore.Qt.PenJoinStyle.RoundJoin)
    # Do NOT call pen.setBrush(NoBrush) here. The pen brush is what Qt strokes
    # a wide pen with, so NoBrush means "draw no outline at all" -- every
    # stroked glyph in the set silently came out blank and only the two filled
    # shapes (play, dot) ever reached the screen. The painter brush below is
    # the one that suppresses filling.
    p.setPen(pen)
    p.setBrush(QtCore.Qt.BrushStyle.NoBrush)
    fn = _SHAPES.get(name)
    if fn is not None:
        fn(_Pen(p))
    p.end()
    _CACHE[key] = pm
    return pm


def icon(name, size=16, color=T.BODY):
    return QtGui.QIcon(pixmap(name, size, color))


def png(name, color, size, path):
    """Write the glyph to a PNG file -- QSS can only reference images by
    path, which is how the checkbox tick and the combo arrow get drawn."""
    return pixmap(name, size, color).save(path, "PNG")


def names():
    return sorted(_SHAPES)
