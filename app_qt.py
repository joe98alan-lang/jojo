"""JOJO Studio -- Qt (PySide6) application shell.

This replaces the customtkinter/Tk presentation layer, which could not do a
flicker-free page swap because Tk has no double-buffered backing store for
child windows on Windows. It is SHELL ONLY: every backend module (content_gen,
channels, director, licensing, storage, the render pipeline) is reused as-is and
wired in through the controller layer. Nothing here reimplements product logic.

Every colour, size, radius and space comes from the product's own theme.py, so
this is the same design system on a foundation that renders correctly. Icons are
drawn by qt_icons (no icon font, no stock Qt pixmaps).

Run:  python app_qt.py
Stress capture (flicker proof):  python app_qt.py --stress <outdir>
Design capture (one shot per page):  python app_qt.py --shots <outdir>
"""
import ast
import os
import re
import shutil
import sys
import tempfile
import threading
import time

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

import theme as T  # noqa: E402
import controller_qt as C  # noqa: E402
import qt_icons as I  # noqa: E402
from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

# (nav key, label, icon, group, page key) -- internal keys stay identical to
# the old page keys so the controller needs no translation layer.
NAV = [
    ("Make", "Create", "sparkle", "Studio"),
    ("Clips", "Clips", "library", "Studio"),
    ("Ideas", "Topics", "bulb", "Studio"),
    ("Channel", "Library", "library", "Studio"),
    ("Grow", "Growth", "trending", "Automation"),
    ("Crew", "Autopilot", "crew", "Automation"),
    ("Settings", "Settings", "gear", "System"),
]

SETTINGS_SECTIONS = [
    ("accounts", "Accounts", "link"),
    ("defaults", "Defaults", "sliders"),
    ("ai", "AI", "sparkle"),
    ("storage", "Storage", "folder"),
    ("privacy", "Privacy", "shield"),
    ("license", "License", "doc"),
    ("about", "About", "info"),
]

# ------------------------------------------------------------ assets
_ASSETS = None


def asset_dir():
    global _ASSETS
    if _ASSETS is None:
        d = os.path.join(tempfile.gettempdir(), "jojo-studio-ui")
        os.makedirs(d, exist_ok=True)
        _ASSETS = d
    return _ASSETS


def _asset(name, color, size=12):
    """Glyphs the stylesheet needs as files (QSS cannot embed a QIcon)."""
    p = os.path.join(asset_dir(), f"{name}_{size}_{color.lstrip('#')}.png")
    if not os.path.exists(p):
        I.png(name, color, size, p)
    return p.replace("\\", "/")


_QSS = """
* { font-family: "%(FONT_FAMILY)s"; font-size: %(SIZE_BODY)spx; color: %(BODY)s; }
QWidget { background: %(CANVAS)s; color: %(BODY)s; }
QMainWindow, QDialog { background: %(CANVAS)s; }
QToolTip { background: %(RAISED)s; color: %(INK)s; border: 1px solid
           %(HAIRLINE_STRONG)s; padding: 7px 10px; border-radius: %(R_CTRL)spx; }

/* ---------- sidebar ---------- */
#Sidebar { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
             stop:0 %(SIDEBAR)s, stop:1 %(CANVAS)s);
             border-right: 1px solid %(HAIRLINE)s; }
#BrandMark { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
             stop:0 %(ACCENT)s, stop:1 %(ACCENT_HOVER)s); color: %(ON_ACCENT)s;
             border-radius: 12px; font-weight: 800; font-size: 16px; }
#BrandText { color: %(INK)s; font-weight: 700; font-size: 16px;
             letter-spacing: 0.6px; background: transparent; }
#BrandSub { color: %(MUTED)s; font-size: 9px; font-weight: 700;
            letter-spacing: 2.8px; background: transparent; }
#NavGroup { color: %(FAINT)s; font-size: 10px; font-weight: 700;
            letter-spacing: 1.8px; padding-left: 12px; background: transparent; }
QPushButton[nav="true"] { background: transparent; border: none;
                  border-radius: %(R_CTRL)spx; padding: 10px 12px; text-align: left;
                  color: %(MUTED)s; font-size: 13px; }
QPushButton[nav="true"]:hover { background: %(SIDEBAR_HOVER)s; color: %(INK)s; }
QPushButton[nav="true"][active="true"] { background: %(SIDEBAR_ACTIVE)s;
                  color: %(INK)s; font-weight: 700; }
#NavMark { background: transparent; border-radius: 3px; }
#NavMark[active="true"] { background: %(ACCENT)s; }
#SideFoot { color: %(FAINT)s; font-size: 11px; background: transparent; }
#SideCard { background: %(SURFACE_ALT)s; border: 1px solid %(HAIRLINE)s;
            border-radius: %(R_CARD)spx; }

/* ---------- page furniture ---------- */
#Eyebrow { color: %(ACCENT_SOFT)s; font-size: %(SIZE_EYEBROW)spx; font-weight: 700;
           letter-spacing: 2px; background: transparent; }
#PageTitle { color: %(INK)s; font-size: %(SIZE_DISPLAY)spx; font-weight: 700;
             letter-spacing: -0.7px; background: transparent; }
#Subtitle { color: %(MUTED)s; font-size: %(SIZE_BODY)spx; background: transparent; }
/* The pick is the sentence the whole page exists to show. It is not a form
   value and must not read like one: one step under the page title, same
   weight, same tight tracking. */
#PickTopic { color: %(INK)s; font-size: 19px; font-weight: 700;
             letter-spacing: -0.3px; background: transparent; }
#Divider { background: %(HAIRLINE)s; border: none; }
#SectionLabel { color: %(MUTED)s; font-size: %(SIZE_EYEBROW)spx; font-weight: 700;
                letter-spacing: 1.5px; background: transparent; }
#Meta { color: %(FAINT)s; font-size: %(SIZE_CAPTION)spx; background: transparent; }

/* ---------- cards ---------- */
QFrame[card="true"] { background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                      stop:0 %(SURFACE)s, stop:1 %(SURFACE_ALT)s);
                      border: 1px solid %(HAIRLINE)s;
                      border-radius: %(R_CARD)spx; }
QFrame[inset="true"] { background: %(SURFACE_ALT)s; border: 1px solid %(HAIRLINE)s;
                       border-radius: %(R_CARD)spx; }
/* Containers that only hold other widgets. The app-wide QWidget rule paints the
   page canvas, and inside a card that erases the panel the card was built to
   be; these two exist to group, so they paint nothing. */
#RowWrap { background: transparent; }
QFrame[stat="true"] { background: %(SURFACE)s; border: 1px solid %(HAIRLINE)s;
                      border-radius: %(R_CARD)spx; }
#CardTitle { color: %(INK)s; font-size: %(SIZE_H1)spx; font-weight: 700;
             letter-spacing: -0.2px; background: transparent; }
#CardHint { color: %(MUTED)s; font-size: %(SIZE_SMALL)spx; background: transparent; }
/* The clips stage while it holds nothing: the frame the cut will fill, so an
   idle preview card reads as a reserved slot instead of a hole. */
#ClipStage { color: %(MUTED)s; font-size: %(SIZE_SMALL)spx;
             background: transparent; border: 1px dashed %(HAIRLINE)s;
             border-radius: %(R_CARD)spx; padding: %(S_24)spx; }
#RowLabel { color: %(INK)s; font-size: %(SIZE_BODY)spx; font-weight: 600;
            background: transparent; }
#RowHint { color: %(MUTED)s; font-size: %(SIZE_CAPTION)spx; background: transparent; }
#KvKey { color: %(MUTED)s; font-size: %(SIZE_SMALL)spx; background: transparent; }
#KvVal { color: %(INK)s; font-size: %(SIZE_SMALL)spx; font-weight: 600;
         background: transparent; }
#StatNumber { color: %(INK)s; font-size: %(SIZE_STAT)spx; font-weight: 700;
              letter-spacing: -0.5px; background: transparent; }
#StatLabel { color: %(FAINT)s; font-size: %(SIZE_EYEBROW)spx; font-weight: 700;
             letter-spacing: 1.3px; background: transparent; }
#StatNote { color: %(MUTED)s; font-size: %(SIZE_CAPTION)spx; background: transparent; }
#StageName { color: %(BODY)s; font-size: %(SIZE_SMALL)spx; background: transparent; }
#StageName[on="true"] { color: %(INK)s; font-weight: 700; }
#StageState { color: %(FAINT)s; font-size: %(SIZE_CAPTION)spx; font-weight: 600;
              background: transparent; }

/* ---------- growth board ---------- */
#Track { background: %(SIDEBAR)s; border: 1px solid %(HAIRLINE)s;
         border-radius: 3px; }
#Fill { background: %(ACCENT)s; border: none; border-radius: 3px; }
#Fill[low="true"] { background: %(HAIRLINE_STRONG)s; }
#Day { background: %(RAISED)s; border: 1px solid %(HAIRLINE)s;
       border-radius: %(R_CHIP)spx; color: %(MUTED)s; font-size: %(SIZE_CAPTION)spx;
       font-weight: 700; }
#Day[hit="true"] { background: %(SUCCESS_BG)s; border: 1px solid %(SUCCESS_BORDER)s;
       color: %(SUCCESS)s; }

/* ---------- badges ---------- */
QLabel[badge="neutral"] { background: %(RAISED)s; color: %(MUTED)s;
    border: 1px solid %(HAIRLINE)s; border-radius: %(R_PILL)spx;
    padding: 4px 11px; font-size: %(SIZE_CAPTION)spx; font-weight: 700; }
QLabel[badge="ok"] { background: %(SUCCESS_BG)s; color: %(SUCCESS)s;
    border: 1px solid %(SUCCESS_BORDER)s; }
QLabel[badge="bad"] { background: %(DANGER_BG)s; color: %(DANGER)s;
    border: 1px solid %(DANGER_BORDER)s; }
QLabel[badge="warn"] { background: %(WARNING_BG)s; color: %(WARNING)s;
    border: 1px solid %(WARNING_BORDER)s; }
QLabel[badge="info"] { background: %(INFO_BG)s; color: %(INFO)s;
    border: 1px solid %(INFO_BORDER)s; }
QLabel[badge="live"] { background: %(ACCENT_BG)s; color: %(ACCENT_SOFT)s;
    border: 1px solid %(ACCENT_BORDER)s; }
QLabel[badge="ok"], QLabel[badge="bad"], QLabel[badge="warn"],
QLabel[badge="info"], QLabel[badge="live"] { border-radius: %(R_PILL)spx;
    padding: 4px 11px; font-size: %(SIZE_CAPTION)spx; font-weight: 700; }

/* ---------- inputs ---------- */
QLineEdit { background: %(RAISED)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CTRL)spx; padding: 10px 12px; color: %(INK)s;
    min-height: 22px; selection-background-color: %(ACCENT)s;
    selection-color: %(ON_ACCENT)s; }
QLineEdit:hover { border-color: %(HAIRLINE_STRONG)s; }
QLineEdit:focus { border-color: %(ACCENT)s; }
QLineEdit:disabled { color: %(DISABLED_TEXT)s; background: %(DISABLED_BG)s; }
QLineEdit[flat="true"] { background: transparent; border: none; padding: 0; }
QFrame[field="true"] { background: %(RAISED)s; border: 1px solid %(HAIRLINE)s;
                       border-radius: %(R_CTRL)spx; }
QFrame[field="true"]:hover { border-color: %(HAIRLINE_STRONG)s; }
QPlainTextEdit { background: %(SURFACE_ALT)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CTRL)spx; padding: 10px 12px; color: %(BODY)s; min-height: 72px; }
QPlainTextEdit:focus { border-color: %(ACCENT)s; }
QPlainTextEdit[mono="true"] { font-family: "%(MONO_FAMILY)s";
    font-size: %(SIZE_SMALL)spx; }
QComboBox { background: %(RAISED)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CTRL)spx; padding: 9px 10px 9px 12px; color: %(INK)s;
    min-height: 22px; }
QComboBox:hover { border-color: %(HAIRLINE_STRONG)s; }
QComboBox:focus, QComboBox:pressed { border-color: %(ACCENT)s; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox::down-arrow { image: url("%(ARROW)s"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: %(SURFACE)s; color: %(INK)s;
    border: 1px solid %(HAIRLINE_STRONG)s; border-radius: %(R_CTRL)spx; padding: 5px;
    selection-background-color: %(ACCENT_BG)s; selection-color: %(ACCENT_SOFT)s;
    outline: none; }

/* ---------- buttons ---------- */
QPushButton { background: %(RAISED)s; color: %(INK)s;
    border: 1px solid %(HAIRLINE)s; border-radius: %(R_CTRL)spx;
    padding: 9px 14px; font-weight: 600; min-height: 22px; }
QPushButton:hover { background: %(OVERLAY)s; border-color: %(HAIRLINE_STRONG)s; }
QPushButton:disabled { background: %(DISABLED_BG)s; color: %(DISABLED_TEXT)s;
    border-color: %(HAIRLINE)s; }
QPushButton[primary="true"] { background: %(PRIMARY)s; color: %(ON_PRIMARY)s;
    border: none; border-radius: %(R_CTRL)spx; padding: 11px 18px; font-weight: 700;
    font-size: %(SIZE_BODY)spx; min-height: 24px; }
QPushButton[primary="true"]:hover { background: %(PRIMARY_HOVER)s; }
QPushButton[primary="true"]:pressed { background: %(PRIMARY_PRESSED)s; }
QPushButton[primary="true"]:disabled { background: %(DISABLED_BG)s;
    color: %(DISABLED_TEXT)s; }
QPushButton[ghost="true"] { background: %(RAISED)s; color: %(INK)s;
    border: 1px solid %(HAIRLINE)s; border-radius: %(R_CTRL)spx; padding: 9px 15px;
    font-weight: 600; min-height: 22px; }
QPushButton[ghost="true"]:hover { background: %(OVERLAY)s;
    border-color: %(HAIRLINE_STRONG)s; }
QPushButton[ghost="true"]:disabled { color: %(DISABLED_TEXT)s;
    border-color: %(HAIRLINE)s; background: %(DISABLED_BG)s; }
QPushButton[quiet="true"] { background: transparent; color: %(MUTED)s;
    border: 1px solid %(HAIRLINE)s; border-radius: %(R_CTRL)spx; padding: 8px 13px; }
QPushButton[quiet="true"]:hover { color: %(INK)s;
    border-color: %(HAIRLINE_STRONG)s; background: %(HOVER)s; }
QPushButton[danger="true"] { background: %(DANGER_BG)s; color: %(DANGER)s;
    border: 1px solid %(DANGER_BORDER)s; border-radius: %(R_CTRL)spx; padding: 9px 15px;
    font-weight: 600; }
QPushButton[danger="true"]:hover { background: %(DANGER_HOVER)s; }
QPushButton[link="true"] { background: transparent; border: none;
    color: %(ACCENT_SOFT)s; padding: 5px 7px; font-weight: 600; }
QPushButton[link="true"]:hover { color: %(ACCENT_HOVER)s;
    text-decoration: underline; }
QPushButton[link="true"]:disabled { color: %(DISABLED_TEXT)s;
    text-decoration: none; }
QPushButton[chip="true"] { background: %(RAISED)s; border: 1px solid
    %(HAIRLINE)s; border-radius: %(R_PILL)spx; padding: 8px 15px;
    color: %(BODY)s; font-size: %(SIZE_SMALL)spx; }
QPushButton[chip="true"]:hover { background: %(OVERLAY)s; color: %(INK)s;
    border-color: %(HAIRLINE_STRONG)s; }
QFrame[segmented="true"] { background: %(SURFACE_ALT)s; border: 1px solid
    %(HAIRLINE)s; border-radius: %(R_PILL)spx; }
QPushButton[seg="true"] { background: transparent; border: none;
    border-radius: %(R_PILL)spx; padding: 7px 15px; color: %(MUTED)s;
    font-size: %(SIZE_SMALL)spx; font-weight: 600; }
QPushButton[seg="true"]:hover { color: %(INK)s; background: %(HOVER)s; }
QPushButton[seg="true"][on="true"] { background: %(ACCENT)s; color: %(ON_ACCENT)s; }
QToolButton { background: transparent; border: none; padding: 5px;
    border-radius: %(R_CTRL)spx; color: %(MUTED)s; }
QToolButton:hover { background: %(OVERLAY)s; color: %(INK)s; }

/* ---------- checkbox ---------- */
QCheckBox { color: %(BODY)s; spacing: 10px; background: transparent;
    font-size: %(SIZE_BODY)spx; }
QCheckBox:hover { color: %(INK)s; }
QCheckBox:disabled { color: %(DISABLED_TEXT)s; }
QCheckBox::indicator { width: 19px; height: 19px; border-radius: 6px;
    border: 1px solid %(HAIRLINE_STRONG)s; background: %(RAISED)s; }
QCheckBox::indicator:hover { border-color: %(ACCENT)s; }
QCheckBox::indicator:checked { background: %(ACCENT)s;
    border-color: %(ACCENT)s; image: url("%(TICK)s"); }
QCheckBox::indicator:checked:disabled { background: %(HAIRLINE_STRONG)s;
    border-color: %(HAIRLINE_STRONG)s; }

/* ---------- list ---------- */
QListWidget { background: %(SURFACE_ALT)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CTRL)spx; padding: 7px; color: %(BODY)s; outline: none; }
QListWidget::item { border-radius: 8px; padding: 10px 11px; }
QListWidget::item:hover { background: %(HOVER)s; color: %(INK)s; }
QListWidget::item:selected { background: %(SIDEBAR_ACTIVE)s; color: %(INK)s; }

/* ---------- editing controls ---------- */
QTabWidget::pane { background: %(SURFACE_ALT)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CARD)spx; top: -1px; }
QTabBar::tab { background: transparent; color: %(MUTED)s; border: none;
    padding: 10px 16px; margin-right: 4px; font-weight: 600; }
QTabBar::tab:hover { color: %(INK)s; background: %(HOVER)s; }
QTabBar::tab:selected { color: %(INK)s; background: %(RAISED)s;
    border-radius: %(R_CTRL)spx; }
QDoubleSpinBox, QSpinBox { background: %(RAISED)s; color: %(INK)s;
    border: 1px solid %(HAIRLINE)s; border-radius: %(R_CTRL)spx;
    padding: 7px 9px; min-height: 22px; }
QDoubleSpinBox:focus, QSpinBox:focus { border-color: %(ACCENT)s; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button,
QSpinBox::up-button, QSpinBox::down-button { width: 20px; border: none;
    background: transparent; }
QTableWidget { background: %(SURFACE_ALT)s; color: %(BODY)s; border: 1px solid
    %(HAIRLINE)s; border-radius: %(R_CTRL)spx; gridline-color: %(HAIRLINE)s;
    selection-background-color: %(SIDEBAR_ACTIVE)s; selection-color: %(INK)s; }
QTableWidget::item { padding: 7px; }
QHeaderView::section { background: %(SURFACE)s; color: %(MUTED)s; border: none;
    border-right: 1px solid %(HAIRLINE)s; border-bottom: 1px solid %(HAIRLINE)s;
    padding: 9px; font-weight: 600; }
QSlider::groove:horizontal { background: %(HAIRLINE)s; height: 5px;
    border-radius: 3px; }
QSlider::handle:horizontal { background: %(ACCENT)s; width: 16px;
    margin: -6px 0; border-radius: 8px; }
QSlider::sub-page:horizontal { background: %(ACCENT)s; border-radius: 3px; }
QSlider::groove:horizontal:disabled { background: %(HAIRLINE)s; }
QSlider::handle:horizontal:disabled { background: %(DISABLED_TEXT)s; }
QSlider::sub-page:horizontal:disabled { background: %(DISABLED_TEXT)s; }
QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled,
QAbstractItemView:disabled { color: %(DISABLED_TEXT)s; }
QProgressBar { background: %(RAISED)s; border: none; border-radius: 4px;
    min-height: 6px; max-height: 6px; }
QProgressBar::chunk { background: %(ACCENT)s; border-radius: 4px; }
QVideoWidget { background: %(SIDEBAR)s; border: 1px solid %(HAIRLINE)s;
    border-radius: %(R_CTRL)spx; }

/* ---------- scroll ---------- */
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px 2px
    2px 0; }
QScrollBar::handle:vertical { background: %(HAIRLINE)s; border-radius:
    %(R_PILL)spx; min-height: 36px; }
QScrollBar::handle:vertical:hover { background: %(HAIRLINE_STRONG)s; }
QScrollBar:horizontal { background: transparent; height: 10px; margin: 0 2px
    2px 2px; }
QScrollBar::handle:horizontal { background: %(HAIRLINE)s; border-radius:
    %(R_PILL)spx; min-width: 36px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }

/* ---------- footer ---------- */
QStatusBar { background: %(SIDEBAR)s; border-top: 1px solid %(HAIRLINE)s;
    color: %(MUTED)s; font-size: %(SIZE_CAPTION)spx; }
QStatusBar::item { border: none; }
QStatusBar QLabel { background: transparent; color: %(MUTED)s; font-size:
    %(SIZE_CAPTION)spx; }
"""


def qss():
    tk = {k: v for k, v in vars(T).items()
          if k.isupper() and isinstance(v, (int, float, str))}
    tk["TICK"] = _asset("check", T.ON_ACCENT, 12)
    tk["ARROW"] = _asset("chevron-down", T.MUTED, 12)
    return _QSS % tk


# ---------------------------------------------------------------- widgets
class FlowLayout(QtWidgets.QLayout):
    """A wrapping row of widgets -- the one thing Qt has no built-in for and
    the one thing this product needs everywhere a row of buttons or chips can
    outgrow its column. Tk clipped these; a QHBoxLayout clips them the same
    way. This lays widgets left-to-right and breaks to a new line when the
    next one would not fit, so a topic chip is never cut in half no matter how
    narrow the window or how wide the words."""

    def __init__(self, parent=None, spacing=8):
        super().__init__(parent)
        self._items = []
        self._spacing = spacing

    def addItem(self, item):
        self._items.append(item)

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return QtCore.Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._layout(QtCore.QRect(0, 0, width, 0), True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._layout(rect, False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        size = QtCore.QSize()
        for it in self._items:
            size = size.expandedTo(it.minimumSize())
        return size

    def _layout(self, rect, test_only):
        x, y = rect.x(), rect.y()
        line_h = 0
        right = rect.x() + rect.width()
        for it in self._items:
            w = it.sizeHint()
            if line_h and x + w.width() > right:
                x = rect.x()
                y += line_h + self._spacing
                line_h = 0
            if not test_only:
                it.setGeometry(QtCore.QRect(x, y, w.width(), w.height()))
            x += w.width() + self._spacing
            line_h = max(line_h, w.height())
        return y + line_h - rect.y()


def _wrap():
    """A QWidget that groups other widgets without painting over its panel.

    The app-wide `QWidget { background: CANVAS }` rule makes every plain
    container draw the page colour. Inside a card that erases the panel; on the
    rail it draws lighter strips behind each nav row. These wrappers exist to
    hold a layout, so they draw nothing.
    """
    w = QtWidgets.QWidget()
    w.setObjectName("RowWrap")
    return w


wrap = _wrap  # page modules outside this file build the same containers


def flow_row(parent_layout, spacing=T.S_8):
    """Wrapping row as its own widget. It has to be a widget, not a bare
    sub-layout: a nested layout's height-for-width is dropped by QBoxLayout,
    which is exactly how a chip row ends up one line tall and sliced on the
    right."""
    w = _wrap()
    lay = FlowLayout(w, spacing)
    lay.setContentsMargins(0, 0, 0, 0)
    w.setLayout(lay)
    parent_layout.addWidget(w)
    return lay


def _disp(value):
    """Text for a value that may not have arrived.

    A card that prints the word "None" where a count should be is not an empty
    field, it is the interpreter's own vocabulary showing through the product.
    The em dash says the same thing a human would: nothing here yet.
    """
    if value is None:
        return "—"
    s = str(value)
    return s if s.strip() and s != "None" else "—"


def _label(text, object_name=None, prop=None, wrap=False):
    w = QtWidgets.QLabel(text)
    if object_name:
        w.setObjectName(object_name)
    if prop:
        for k, v in prop.items():
            w.setProperty(k, v)
    if wrap:
        w.setWordWrap(True)
        # A wrapping label's minimumSizeHint is ONE line tall, which is how a
        # sentence gets painted into a box half its height and the reader sees
        # a blank card. Minimum vertical policy says: this much text, this much
        # room, always -- the page scrolls instead of swallowing words.
        w.setSizePolicy(QtWidgets.QSizePolicy.Preferred,
                        QtWidgets.QSizePolicy.Minimum)
    return w


def eyebrow(text):
    return _label(str(text).upper(), "Eyebrow")


def page_title(text):
    return _label(text, "PageTitle")


def subtitle(text):
    return _label(text, "Subtitle", wrap=True)


def meta(text):
    return _label(text, "Meta", wrap=True)


def section_label(text):
    return _label(str(text).upper(), "SectionLabel")


def field_label(text):
    return section_label(text)


def _drop_item(it):
    if it is None:
        return
    w = it.widget()
    if w is not None:
        w.hide()
        w.deleteLater()
        return
    sub = it.layout()
    if sub is not None:
        while sub.count():
            _drop_item(sub.takeAt(0))
        # `it` still owns the nested layout; dropping it here deletes it now
        # instead of leaving a shell that Qt will keep re-measuring.
        it = None


def clear_layout(lay, keep=0):
    """Empty a card body that a page refills on every visit.

    takeAt() alone is not enough and the old code did only that. The widget
    stays parented to the card at Qt's default 640x480, so between the take and
    the deferred delete it floats over everything above it and paints a panel
    across the pick title -- that is the blank band the Make page showed. A
    nested item (the lane-head rows) is worse: it has no widget() at all, so its
    labels were never removed and stacked one copy per visit.
    """
    while lay.count() > keep:
        _drop_item(lay.takeAt(keep))


_INTENT_PLAIN = {"how": "a how-to", "vs": "one against the other",
                 "ideas": "a list of ideas", "best": "a best-of",
                 "tips": "a tips list", "guide": "a guide",
                 "tutorial": "a walkthrough", "beginner": "for beginners"}


def _s(n):
    """One video is not '1 videos'. The machine counts in integers and the
    screen has to read like English."""
    return "" if int(n or 0) == 1 else "s"


_COUNT_SHORTHAND = re.compile(r"(?:(\d+)\s+)?([A-Za-z][a-z-]*)\(s\)")


def clock_of(at) -> str:
    """The hour and minute out of a stamp, whatever shape the stamp was written
    in. Slicing the tail of an ISO string printed "counted 18T01:05" on the
    page whenever a ledger row had no seconds."""
    s = str(at or "").strip()
    if not s:
        return ""
    part = s.split("T")[-1] if "T" in s else s.split(" ")[-1]
    bits = part.split(":")
    if len(bits) >= 2 and bits[0].isdigit() and bits[1].isdigit():
        return "%02d:%02d" % (int(bits[0]), int(bits[1]))
    return part[:5]


def plain_counts(text) -> str:
    """Say a count in English, whatever the ledger happened to store.

    A receipt is written once and read forever, so the rows the machine filed
    before safe_state.plural() exist still carry the programmer's "6 reel
    path(s)". Rewriting a ledger to fix typography is worse than the typo -- it
    edits what was said at the time. So the screen reads it out in words, and
    an unknown shape passes through untouched rather than being hidden.
    """
    def _fix(m):
        _n = int(m.group(1)) if m.group(1) else 2
        _w = m.group(2)
        if _n != 1 and not _w.endswith("s"):
            _w += "s"
        return ((m.group(1) + " ") if m.group(1) else "") + _w
    return _COUNT_SHORTHAND.sub(_fix, str(text or ""))


def _shown(text) -> str:
    """Display-only cleaning of a scraped row: emoji out, words untouched."""
    try:
        from content_gen import display_title
        return display_title(text) or str(text or "")
    except Exception:  # noqa: BLE001
        return str(text or "")


def shelf_refusal(topic):
    """Why the studio will not build this row, or "" when it will.

    Both vetoes run where a row is born -- the scout cache and the diet file.
    A hand-picked row does not pass through either: it is typed or clicked into
    the page, which was the one door with no guard on it. The page now refuses
    with the same words the shelf uses, and says them where the button was.
    """
    t = str(topic or "").strip()
    if not t:
        return ""
    try:
        from content_gen import mocks_subject
        if mocks_subject(t):
            return ("This headline makes a real person the joke. The studio "
                    "will not build it — pick another row.")
    except Exception:  # noqa: BLE001
        pass
    try:
        from scout_engine import is_audience_ask
        _why = is_audience_ask(t)
        if _why:
            return (f"That row is not a topic ({_why}). "
                    "Pick another row.")
    except Exception:  # noqa: BLE001
        pass
    return ""


def plain_evidence(text, limit=4, keep_source=True):
    """The shelf's evidence words, said the way a person reads them.

    scout_engine writes terse tokens ("supply 8000; intent:how; top-view
    source") because they are scored and logged, not read. On screen they came
    out looking like a log dump, and the owner's rule is that he should never
    have to decode the machine. Nothing is invented here: every phrase is the
    same fact in words, and an unknown token passes through untouched rather
    than being hidden.
    """
    out = []
    for frag in str(text or "").split(";"):
        f = frag.strip()
        if not f:
            continue
        low = f.lower()
        if low == "top-view source":
            # The scout's baseline: a row only reaches the shelf because a
            # channel that gets views made something near it. Said once it is
            # the reason; repeated on eight rows it is wallpaper.
            if keep_source:
                out.append("from a channel that gets views")
            continue
        elif low == "rising":
            out.append("climbing now")
        elif low == "question":
            out.append("asked as a question")
        elif low == "shown-recently":
            out.append("used recently")
        elif low == "hot now":
            out.append("hot right now")
        elif low.startswith("supply "):
            n = f.split(" ", 1)[1].strip()
            try:
                out.append(f"{int(float(n)):,} rivals already")
            except ValueError:
                out.append(f)
        elif low.startswith("intent:"):
            got = [_INTENT_PLAIN.get(w, w)
                   for w in low.split(":", 1)[1].split("/") if w]
            out.append("searched as " + (got[0] if got else "a phrase"))
        elif (_vm := _VIEWS_RX.match(f)):
            out.append(f"{_vm.group(1)} views on the biggest near-match")
        elif low.startswith("diet shelf"):
            out.append("cut from the demand shelf")
        elif "verified in reach" in low:
            n = low.split("verified", 1)[0].strip().strip(";").strip()
            out.append("none of that size verified in the open" if n == "0"
                       else "verified in the open" if not n
                       else f"{n} of that size verified in the open")
        elif (_rm := re.match(r"rss r:(\d+)/g:(\d+)", low)):
            _r, _g = int(_rm.group(1)), int(_rm.group(2))
            bits = ([f"{_g} news mention{_s(_g)}"] if _g else []) + \
                   ([f"{_r} Reddit thread{_s(_r)}"] if _r else [])
            if bits:
                out.append(" and ".join(bits))
        elif low.startswith("no video overlap"):
            out.append("nothing published of it yet")
        else:
            out.append(f)
    if len(out) > limit:
        out = out[:limit]
    return " · ".join(out)


_QUORUM_PLAIN = {
    "fresh": "the demand data is stale",
    "sources": "fewer than three sources agree on it",
    "supply": "there is no footage to cut from",
    "twin": "it sits too close to a title already out",
    "muzzle": "the wording fails the taste gate",
    "voice": "voice ranking is not open yet",
}
_HELD_RX = re.compile(r"unquoromed\s*\((?P<miss>[^)]*)\)\s*--\s*[^.]*\.",
                      re.I)
_VIEWS_RX = re.compile(r"^diet shelf \[[^\]]*\]:\s*([\d,]+)\s+views$", re.I)


def plain_pick(text, limit=4):
    """(the line to show, the checks it failed) for the director's own note.

    The director writes one string for the log carrying two facts: whether the
    pick passed its checks and why the shelf liked it. Shown raw, the Make page
    put a green "ordered" badge over the words "never ship" -- the machine
    contradicting itself in front of the one person who has to trust it.
    """
    raw = str(text or "").strip()
    held = []
    m = _HELD_RX.search(raw)
    if m:
        raw = (raw[:m.start()] + " " + raw[m.end():]).strip()
        for k in m.group("miss").split(","):
            k = k.strip().lower()
            if not k or k == "quoromed":
                continue
            held.append(_QUORUM_PLAIN.get(k, k))
        if not held:
            held.append("a check it did not name")
    return plain_evidence(raw, limit=limit), held


# ---------------------------------------------------- the shift stream
# The log is the machine talking to itself, and it is the right record: exact,
# terse, full of file names. The window on the Crew page is the owner watching
# his factory, and a factory floor does not display stack traces. These rules
# only ever RE-WORD a line; nothing is invented, and the untouched file stays
# one click away under the box.
_FILE_RX = re.compile(r"[\w.\-:]+(?:[/\\][\w.\-]+)*"
                      r"\.(?:json|jsonl|mp4|txt|wav|srt|jpg|png|csv|log|py|md)",
                      re.I)
_HASH_RX = re.compile(r"-[0-9a-f]{12,}\b")
_TIME_RX = re.compile(r"\b\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})")
_KOKORO_RX = re.compile(r"\bKokoro line (\d+)/(\d+)", re.I)
_KOKORO_VO = re.compile(r"\bKokoro voice: rendering (\d+) lines locally", re.I)
_MS_RX = re.compile(r"\b(\d{4,})ms\b")
_STAGE_RX = re.compile(r"^[-*\s]*\[(\d+)/(\d+)\]\s*(.{0,60}?)[-*\s]*$", re.I)
_LIST_RX = re.compile(r"\[((?:'[a-z0-9_]+'|\"[a-z0-9_]+\")"
                      r"(?:\s*,\s*(?:'[a-z0-9_]+'|\"[a-z0-9_]+\"))+)\]")
_STAGES = {"voiceover": "the voice", "voice": "the voice",
           "script": "the script", "clips": "the footage",
           "clip": "the footage", "footage": "the footage",
           "render": "the render", "merge": "the merge",
           "sound": "the mix", "audio": "the mix",
           "upload": "the upload", "publish": "the upload",
           "research": "the research", "scout": "the scout"}
_TEETH = {"hook_30s": "a hook inside 30 seconds",
          "hook": "the hook making a promise",
          "twist": "a turn in the middle",
          "action_floor": "lines with a checkable specific",
          "story_homework": "the story assigning the viewer a task",
          "cadence": "cuts arriving fast enough",
          "bar": "the score bar",
          "graphics": "a visual of its own",
          "concrete": "lines with real detail",
          "no_repeat": "no line said twice",
          "handshake": "the title keeping its promise",
          "silence": "no dead air",
          "story_chain": "the story holding together",
          "credibility": "the claims being sourced",
          "evidence": "the proof file beside it",
          "arithmetic": "a number that adds up",
          "purpose": "the video staying on its purpose",
          "title_taste": "the title being worth a click",
          "title_lint": "the title's shape",
          "arabic_pacing": "the Arabic pacing",
          "arabic_dialect": "the Arabic dialect",
          "kids": "the kids-safety wording",
          "niche": "the row staying in its lane",
          "commodity": "the footage being usable",
          "readability": "the captions reading clean"}


def _teeth_words(inner):
    got = []
    for tok in inner.split(","):
        tok = tok.strip().strip("'\"").lower()
        if not tok:
            continue
        got.append(_TEETH.get(tok, tok.replace("_", " ")))
    return " + ".join(got)


def _teeth_maybe(match):
    """A gate list in words, or the list untouched if none of it is a gate.

    Turning every bracketed list into prose would be the same arrogance as the
    raw dump: some of them are numbers the owner has to read exactly.
    """
    inner = match.group(1)
    toks = [t for t in re.split(r"[,'\"\s]+", inner) if t]
    if not any(t in _TEETH for t in toks):
        return match.group(0)
    return _teeth_words(inner)


_DICT_KEYS = {"output": "the file", "verdict": "verdict",
              "attempts": "tries", "topic": "the topic",
              "video_id": "the video id", "park": "parked at",
              "reason": "because", "ok": "it worked", "rc": "exit code",
              "lane": "the lane", "title": "the title",
              "seconds": "how long", "error": "the error"}
_PATHISH = re.compile(r"(?:.*[/\\])?[\w.\-]+\.(?:json|jsonl|mp4|txt|wav|srt|"
                      r"jpg|png|csv|log|py|md)$", re.I | re.S)
# Chatter that belongs to the libraries the machine stands on, not to the job.
# It is kept in the file (an engineer needs it) and kept off the owner's floor:
# a Python deprecation notice in the middle of "step 3 of 6" reads as a fault.
# A traceback is NOT noise and is never dropped by this rule.
_NOISE_RX = re.compile(r"deprecation ?warning|futurewarning|userwarning|"
                       r"automatic function calling|generate_content|"
                       r"pkg_resources|urllib3|google\.api_core|"
                       r"^\s*warnings\.warn\(|^\s*\(ipc_[a-z0-9]+\)\s*$",
                       re.I)
_RULE_RX = re.compile(r"^[\s=\-*_]{6,}$")


def _plain_dict(text):
    """A result blob the child process dumped, said as facts.

    `ship-one` prints its answer as a Python dict because the caller on the
    other end is a program. The owner reads the same stream, and a screen full
    of braces and escaped backslashes is the machine forgetting who is watching.
    """
    try:
        data = ast.literal_eval(text)
    except Exception:  # noqa: BLE001
        return ""
    if not isinstance(data, dict) or not data:
        return ""
    bits = []
    for k, v in data.items():
        key = _DICT_KEYS.get(str(k).lower(), str(k).replace("_", " "))
        if isinstance(v, str) and _PATHISH.match(v.replace("\\", "/").strip()):
            v = "a file it made"
        bits.append(f"{key}: {v}")
    return "; ".join(bits)


def plain_log(line):
    """One log line, said the way the owner would say it out loud."""
    s = str(line or "").rstrip().strip()
    if not s or _RULE_RX.match(s):
        return ""
    if _NOISE_RX.search(s):
        return ""
    if s.startswith("{") and s.endswith("}"):
        said = _plain_dict(s)
        if said:
            return said
    m = _STAGE_RX.match(s)
    if m:
        what = re.sub(r"\s*\(.*?\)", "", m.group(3)).strip(" -—\u2013:")
        low = what.lower()
        said = next((v for k, v in _STAGES.items() if k in low), "")
        if not said:
            said = low[:40] or "a step"
        return f"step {m.group(1)} of {m.group(2)}: {said}"
    s = _LIST_RX.sub(_teeth_maybe, s)
    s = _KOKORO_RX.sub(lambda mm: f"voice line {mm.group(1)} of {mm.group(2)}",
                       s)
    s = _KOKORO_VO.sub(
        lambda mm: f"the voice: {mm.group(1)} lines made on this machine", s)
    s = _MS_RX.sub(lambda mm: f"{int(mm.group(1)) / 1000:.1f}s", s)
    s = _TIME_RX.sub(lambda mm: f"at {mm.group(1)}", s)
    s = _FILE_RX.sub("a file it made", s)
    s = _HASH_RX.sub("", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def youtube_state_text(ok, detail):
    """The connection line, with the brand drift spelled out when there is one.

    The channel on YouTube still carries the money name the machine grew out of.
    Everything the code owns was renamed; the channel itself is a tap in YouTube
    Studio that only the owner can make, so say it here instead of letting two
    pages quietly disagree with the brand.
    """
    say = str(detail or "")
    try:
        from content_gen import BRAND_CHANNEL
        _m = re.search(r"verified:\s*(.+?)\.?\s*$", say, re.I)
        _got = (_m.group(1) if _m else "").strip().rstrip(".")
        _want = str(BRAND_CHANNEL or "").strip()
        if ok and _got and _want and _got.lower() != _want.lower():
            say += (f"\n\nYouTube still calls this channel “{_got}”. The "
                    f"machine writes “{_want}” on every title, thumbnail and "
                    f"banner now — renaming the channel itself is a tap in "
                    f"YouTube Studio, and only you can make it.")
    except Exception:  # noqa: BLE001
        pass
    return say


def demote_connect(btn, ok):
    """A connected account does not need a shouty Connect button. The loud
    action on a page that is already working is the check, not the login."""
    if btn is None:
        return
    try:
        btn.setProperty("primary", "false" if ok else "true")
        btn.setProperty("ghost", "true" if ok else "false")
        btn.setText("Reconnect" if ok else "Connect channel")
        _repolish(btn)
    except Exception:  # noqa: BLE001
        pass


def divider(parent_layout):
    ln = QtWidgets.QFrame()
    ln.setObjectName("Divider")
    ln.setFixedHeight(1)
    parent_layout.addWidget(ln)
    return ln


def make_card(title, *lines, icon=None):
    f, lay = card(title, icon=icon)
    for ln in lines:
        lay.addWidget(_label(ln, "CardHint", wrap=True))
    return f


def kv_rows(parent_layout, pairs, key_width=74):
    """Key left, value right, one row per fact.

    About, License and AI each built these rows by hand, so the same table
    rendered three different ways on the same page. Values wrap: a folder path
    and a model ladder are longer than a control column, and a clipped path is
    a path the owner cannot use.
    """
    for k, v in pairs:
        line = QtWidgets.QHBoxLayout()
        line.setSpacing(T.S_8)
        kk = _label(str(k), "KvKey")
        kk.setMinimumWidth(key_width)
        vv = _label(_disp(v), "KvVal", wrap=True)
        vv.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        vv.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
        line.addWidget(kk)
        line.addWidget(vv, 1)
        parent_layout.addLayout(line)


def _bullet_list(parent_layout, items, glyph="dot", tint=None):
    """A drawn mark in front of each line, and the words in a real column.

    The settings prose used to fake this with a "•  " prefix inside the string,
    which wrapped the second line back under the dot and read as a ragged
    paragraph instead of a list.
    """
    for t in items:
        line = QtWidgets.QHBoxLayout()
        line.setSpacing(T.S_8)
        im = QtWidgets.QLabel()
        im.setPixmap(I.pixmap(glyph, 14, tint or T.MUTED))
        im.setStyleSheet("background:transparent;")
        line.addWidget(im, 0, QtCore.Qt.AlignTop)
        line.addWidget(_label(str(t), "CardHint", wrap=True), 1)
        parent_layout.addLayout(line)


def card(title=None, hint=None, badge=None, actions=(), icon=None,
         pad=True, parent_layout=None):
    """A titled panel with a header row and a hairline under it -- the shape
    every card on every page uses, so the pages read as one product.
    Returns (frame, body_layout)."""
    f = QtWidgets.QFrame()
    f.setProperty("card", "true")
    outer = QtWidgets.QVBoxLayout(f)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.setSpacing(0)
    head = None
    if title or badge or actions:
        head = QtWidgets.QHBoxLayout()
        head.setContentsMargins(T.CARD_PAD_X, T.CARD_PAD_Y, T.CARD_PAD_X,
                                T.S_8 if hint else T.S_12)
        head.setSpacing(T.S_8)
        if icon:
            im = QtWidgets.QLabel()
            # MUTED, not ACCENT: a page carries four or five card headers, and
            # a coral glyph on each one spends the whole accent budget before
            # the primary button is even reached.
            im.setPixmap(I.pixmap(icon, 16, T.MUTED))
            im.setStyleSheet("background:transparent;")
            head.addWidget(im)
        if title:
            head.addWidget(_label(title, "CardTitle"))
        head.addStretch(1)
        for a in (actions if isinstance(actions, (list, tuple)) else [actions]):
            head.addWidget(a)
        if badge is not None:
            head.addWidget(badge)
        outer.addLayout(head)
    # The body is a LAYOUT on the frame, not a QWidget holding one. A plain
    # QWidget paints the app-wide QWidget{background:CANVAS} rule, so every card
    # used to draw its own header in the card's gradient and then fill its body
    # with page background: outlined boxes, not panels.
    lay = QtWidgets.QVBoxLayout()
    lay.setContentsMargins(T.CARD_PAD_X,
                           T.S_8 if head else T.CARD_PAD_Y,
                           T.CARD_PAD_X, T.CARD_PAD_Y)
    lay.setSpacing(T.ROW_GAP)
    if hint:
        lay.insertWidget(0, _label(hint, "CardHint", wrap=True))
    outer.addLayout(lay)
    if parent_layout is not None:
        parent_layout.addWidget(f)
    return f, lay


def row(parent_layout, label, control, hint="", align_right=True):
    """Label + hint on the left, control on the right. This is what makes a
    form look designed instead of stacked: the eye gets one column of words
    and one column of controls."""
    w = QtWidgets.QWidget()
    w.setObjectName("RowWrap")
    g = QtWidgets.QGridLayout(w)
    g.setContentsMargins(0, 0, 0, 0)
    g.setHorizontalSpacing(T.S_16)
    g.setVerticalSpacing(2)
    g.setColumnStretch(0, 1)
    txt = QtWidgets.QVBoxLayout()
    txt.setSpacing(0)
    txt.addWidget(_label(label, "RowLabel"))
    if hint:
        txt.addWidget(_label(hint, "RowHint", wrap=True))
    g.addLayout(txt, 0, 0)
    g.addWidget(control, 0, 1, QtCore.Qt.AlignRight)
    if not align_right:
        g.setColumnStretch(1, 1)
    parent_layout.addWidget(w)
    return w


def field_block(parent_layout, label, widget, hint=""):
    parent_layout.addWidget(section_label(label))
    parent_layout.addWidget(widget)
    if hint:
        parent_layout.addWidget(_label(hint, "RowHint", wrap=True))


def entry(placeholder="", max_width=T.FIELD_MAX):
    e = QtWidgets.QLineEdit()
    e.setPlaceholderText(placeholder)
    if max_width:
        e.setMaximumWidth(max_width)
    return e


def combo(items, max_width=None):
    c = QtWidgets.QComboBox()
    c.addItems([str(x) for x in items])
    # Not AdjustToContents: that makes the box refuse to shrink below its
    # longest entry, and "English Female - Heart (default)" is long enough to
    # push the Preview button off a 1080px window. A fixed character floor lets
    # the box narrow and elide instead of slicing the row in half.
    c.setMinimumContentsLength(12)
    if max_width:
        c.setMaximumWidth(max_width)
    return c


def check(text, checked=False):
    c = QtWidgets.QCheckBox(text)
    c.setChecked(bool(checked))
    return c


def _btn(text, kind, icon=None, width=None):
    b = QtWidgets.QPushButton(text)
    b.setProperty(kind, "true")
    if icon:
        fg = T.ON_PRIMARY if kind == "primary" else T.MUTED
        b.setIcon(I.icon(icon, 15, fg))
        b.setIconSize(QtCore.QSize(15, 15))
    if width:
        b.setMinimumWidth(width)
    b.setCursor(QtCore.Qt.PointingHandCursor)
    return b


def primary_btn(text, icon=None):
    return _btn(text, "primary", icon)


def ghost_btn(text, icon=None):
    return _btn(text, "ghost", icon)


def quiet_btn(text, icon=None):
    return _btn(text, "quiet", icon)


def danger_btn(text, icon=None):
    return _btn(text, "danger", icon)


def link_btn(text):
    b = QtWidgets.QPushButton(text)
    b.setProperty("link", "true")
    b.setCursor(QtCore.Qt.PointingHandCursor)
    b.setFlat(True)
    return b


def chip_btn(text):
    b = QtWidgets.QPushButton(text)
    b.setProperty("chip", "true")
    b.setCursor(QtCore.Qt.PointingHandCursor)
    return b


class Badge(QtWidgets.QLabel):
    """Status pill: text on its own tinted ground, never a bare hue."""

    def __init__(self, text="", kind="neutral"):
        super().__init__(text)
        self.setAlignment(QtCore.Qt.AlignCenter)
        self.set(kind, text)

    def set(self, kind, text=None):
        if text is not None:
            self.setText(text)
        self.setProperty("badge", kind)
        _repolish(self)


class _Async(QtCore.QObject):
    """Run a backend call off the GUI thread and land the answer back on it.
    A worker thread that touches a widget is the bug that reads as a frozen
    page; a network call made on the GUI thread is the same bug wearing a
    different hat."""

    _done = QtCore.Signal(object)

    def __init__(self, fn, on_done):
        super().__init__()
        self._fn = fn
        self._done.connect(on_done)

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            self._done.emit(self._fn())
        except Exception as e:  # noqa: BLE001
            self._done.emit(e)


class Segmented(QtWidgets.QFrame):
    """Pill selector -- the control a row of radio buttons should always have
    been. Emits changed(int)."""

    changed = QtCore.Signal(int)

    def __init__(self, options, current=0, parent=None):
        super().__init__(parent)
        self.setProperty("segmented", "true")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._btns = []
        self._group = QtWidgets.QButtonGroup(self)
        self._group.setExclusive(True)
        for i, opt in enumerate(options):
            b = QtWidgets.QPushButton(str(opt))
            b.setProperty("seg", "true")
            b.setCheckable(True)
            b.setChecked(i == current)
            self._group.addButton(b)
            b.setCursor(QtCore.Qt.PointingHandCursor)
            b.toggled.connect(lambda on, idx=i, btn=b: self._pick(idx, btn))
            lay.addWidget(b)
            self._btns.append(b)

    def _pick(self, idx, btn):
        if not btn.isChecked():
            return
        for i, b in enumerate(self._btns):
            b.setProperty("on", "true" if b.isChecked() else "false")
            _repolish(b)
        self.changed.emit(idx)

    def currentIndex(self):
        for i, b in enumerate(self._btns):
            if b.isChecked():
                return i
        return 0

    def currentText(self):
        i = self.currentIndex()
        return self._btns[i].text() if 0 <= i < len(self._btns) else ""

    def set_current(self, idx):
        idx = max(0, min(len(self._btns) - 1, int(idx)))
        self._btns[idx].setChecked(True)
        for i, b in enumerate(self._btns):
            b.setProperty("on", "true" if i == idx else "false")
            _repolish(b)


class SecretEdit(QtWidgets.QFrame):
    """A secret field with the reveal control inside it. A full-width password
    box with no way to see what you pasted is the single most convincing sign
    of a template."""

    def __init__(self, placeholder="", value="", mono=True):
        super().__init__()
        self.setProperty("field", "true")
        self.setMinimumHeight(T.H_MD)
        self.setMaximumWidth(T.FIELD_MAX)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(10, 2, 4, 2)
        lay.setSpacing(T.S_4)
        self.edit = QtWidgets.QLineEdit(value)
        self.textChanged = self.edit.textChanged
        self.edit.setProperty("flat", "true")
        self.edit.setPlaceholderText(placeholder)
        self.edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        if mono:
            self.edit.setStyleSheet(f"font-family:'{T.MONO_FAMILY}';"
                                    "font-size:12.5px;background:transparent;"
                                    f"border:none;color:{T.INK};")
        self.toggle = QtWidgets.QToolButton()
        self.toggle.setIcon(I.icon("eye-off", 15, T.MUTED))
        self.toggle.setCursor(QtCore.Qt.PointingHandCursor)
        self.toggle.setToolTip("Show")
        self.toggle.clicked.connect(self._flip)
        lay.addWidget(self.edit, 1)
        lay.addWidget(self.toggle)

    def _flip(self):
        hidden = self.edit.echoMode() == QtWidgets.QLineEdit.EchoMode.Password
        self.edit.setEchoMode(QtWidgets.QLineEdit.EchoMode.Normal
                              if hidden else
                              QtWidgets.QLineEdit.EchoMode.Password)
        self.toggle.setIcon(I.icon("eye-off" if hidden else "eye", 15,
                                   T.MUTED))
        self.toggle.setToolTip("Hide" if hidden else "Show")

    def text(self):
        return self.edit.text()

    def setText(self, v):
        self.edit.setText(v)

    def returnPressed(self):
        return self.edit.returnPressed()


class StatTile(QtWidgets.QFrame):
    def __init__(self, value, label, note=""):
        super().__init__()
        self.setProperty("stat", "true")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(T.S_16, T.S_12, T.S_16, T.S_12)
        lay.setSpacing(2)
        self.v = _label(_disp(value), "StatNumber")
        lay.addWidget(self.v)
        self.lbl = _label(_disp(label).upper(), "StatLabel")
        lay.addWidget(self.lbl)
        self.note = _label(note or "", "StatNote", wrap=True)
        if note:
            lay.addWidget(self.note)

    def setWords(self, many, one):
        self._words = (str(many), str(one))

    def set(self, value, label=None, note=None):
        if label is None and getattr(self, "_words", None):
            try:
                label = self._words[1] if int(value) == 1 else self._words[0]
            except (TypeError, ValueError):
                label = self._words[0]
        self.v.setText(_disp(value))
        if label is not None:
            self.lbl.setText(_disp(label).upper())
        if note is not None:
            self.note.setText(note)


class StageList(QtWidgets.QFrame):
    """The pipeline as a vertical list: dot, stage, state. Six outlined pills
    in two rows read as decoration; a list reads as progress."""

    COLORS = {"neutral": T.HAIRLINE_STRONG, "active": T.ACCENT,
              "done": T.SUCCESS, "failed": T.DANGER}
    WORDS = {"neutral": "waiting", "active": "running", "done": "done",
             "failed": "failed"}

    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.setProperty("inset", "true")
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(T.S_12, T.S_8, T.S_12, T.S_8)
        lay.setSpacing(1)
        self._rows = []
        for name in names:
            r = _wrap()
            h = QtWidgets.QHBoxLayout(r)
            h.setContentsMargins(0, 3, 0, 3)
            h.setSpacing(T.S_8)
            dot = QtWidgets.QLabel()
            dot.setPixmap(I.pixmap("dot", 8, self.COLORS["neutral"]))
            nm = _label(name, "StageName")
            st = _label("waiting", "StageState")
            st.setMinimumWidth(58)
            st.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            h.addWidget(dot)
            h.addWidget(nm, 1)
            h.addWidget(st)
            lay.addWidget(r)
            self._rows.append((name, dot, nm, st))

    def states(self):
        return [self.WORDS.get("neutral") for _ in self._rows]

    def set(self, idx, failed=False):
        """idx = current stage index; everything before it is done."""
        for i, (name, dot, nm, st) in enumerate(self._rows):
            if failed and i == max(0, idx):
                kind = "failed"
            elif i < idx:
                kind = "done"
            elif i == idx:
                kind = "active"
            else:
                kind = "neutral"
            dot.setPixmap(I.pixmap("dot", 8, self.COLORS[kind]))
            st.setText(self.WORDS[kind])
            st.setStyleSheet(
                f"color:{self.COLORS[kind] if kind != 'neutral' else T.FAINT};"
                "font-size:11px;font-weight:600;background:transparent;")
            nm.setProperty("on", "true" if kind == "active" else "false")
            _repolish(nm)

    def reset(self):
        for i, (name, dot, nm, st) in enumerate(self._rows):
            dot.setPixmap(I.pixmap("dot", 8, self.COLORS["neutral"]))
            st.setText("waiting")
            st.setStyleSheet(f"color:{T.FAINT};font-size:11px;font-weight:600;"
                             "background:transparent;")
            nm.setProperty("on", "false")
            _repolish(nm)


def _repolish(w):
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


def _no_compress(lay):
    """Pin a column's HEIGHT to what its rows need, leave the WIDTH free.

    Without this, a column inside a scroll area is asked to fit the viewport and
    shrinks every card below the height its text needs -- which is how a pick
    title ends up painted into 26px and reads as a blank panel. SetFixedSize was
    tried first and pinned the width too: every page stopped at ~500px and the
    right half of the window went dead.
    """
    lay.setVerticalSizeConstraint(
        QtWidgets.QLayout.SizeConstraint.SetMinAndMaxSize)
    lay.setHorizontalSizeConstraint(
        QtWidgets.QLayout.SizeConstraint.SetNoConstraint)


def scroll_column():
    """The main column of a page.

    It used to be its own QScrollArea. Measured on the captures of 2026-12-16:
    every page then carried two bars, one against each column's card edge, so
    the window looked like a stack of panels that each scrolled on their own and
    every page cut a card in half at the fold ("Merge" on Make, "Titles that
    went out" on Grow). page_shell() now scrolls the whole body as one document;
    a column is just a column.
    """
    w = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(T.CARD_GAP)
    _no_compress(lay)
    # The cards wrap, so this column can share a narrow window with the rail
    # instead of pushing it off the screen. 300 is where its own rows stop
    # reading as a column of one-word lines.
    w.setMinimumWidth(300)
    return w, lay


def rail(width=None):
    """The right-hand column. Plain widget, fixed width, no scroller of its own.

    It used to be a bare widget, so on a short window the three cards were
    squeezed into less height than they need and their contents were sliced --
    the Generate button cut in half at the card edge was the worst of it. The
    height constraint below is what actually fixes that; the scroller it used to
    wrap that in was the second bar on the page.
    """
    w = QtWidgets.QWidget()
    lay = QtWidgets.QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(T.CARD_GAP)
    _no_compress(lay)
    # Fixed at 336 the rail was the reason pages lost their right half: on his
    # 1254x882 window at 125% scaling the body has ~699 logical pixels, and two
    # columns that refuse to shrink need 850, so "The job" and "Machine health"
    # were painted past the edge of the screen with no way back. The rail now
    # gives ground down to a width its own rows can still read at.
    w.setMinimumWidth(224)
    w.setMaximumWidth(width or T.RAIL_W)
    return w, lay


class _FitBody(QtCore.QObject):
    """Two columns side by side only while the window can actually hold both.

    Shrinking the floors (main column 300, rail 224) was not enough: measured on
    his own window -- 1536x864, and the app opens at 1240 wide -- the rail was
    painted past the right edge and only the first letters of "Lane", "Topic",
    "Voice", "Title", "Est. time" were on screen. A horizontal bar makes those
    rows technically reachable and still useless, which is the complaint, and his
    window was 882 tall on an 864-tall screen, so the bar itself was below the
    monitor.

    The decision is taken from where the columns actually ended up, not from a
    predicted minimum: the moment one of them is drawn past the right edge of the
    viewport, the rail goes under the column and the page scrolls like a document.
    Predictions were tried first and failed twice -- a column's stated minimum
    (548) is not the width it takes when painted (925), and the body's own minimum
    is deliberately not enforced horizontally, so the scroll area never grows a
    bar to report the overflow. Only the geometry of the widgets themselves tells
    the truth.
    """

    def __init__(self, body, scroll_area):
        super().__init__()
        self.body = body
        self.sa = scroll_area
        self.vp = scroll_area.viewport()
        self._stacked = False
        self._floor = 0

    def needed(self):
        """What the columns say they need, added from the columns themselves.

        Reported for the tests to read. It is not the stacking trigger: a column's
        minimum is a floor it will happily sit above in a real window, and on his
        screen it sat 377 pixels above it.
        """
        widths = []
        for i in range(self.body.count()):
            it = self.body.itemAt(i)
            wid = it.widget() if it is not None else None
            if wid is None:
                continue
            widths.append(max(wid.minimumSizeHint().width(),
                              wid.minimumWidth()))
        if not widths:
            return 0
        return sum(widths) + self.body.spacing() * (len(widths) - 1)

    def overflow(self):
        """Pixels by which the body's columns reach past the viewport's right."""
        host = self.sa.widget()
        vp = self.vp.width()
        if host is None or vp <= 0:
            return 0
        worst = 0
        for i in range(self.body.count()):
            it = self.body.itemAt(i)
            wid = it.widget() if it is not None else None
            if wid is None or not wid.isVisible():
                continue
            worst = max(worst,
                        wid.mapTo(host, QtCore.QPoint(wid.width(), 0)).x())
        return worst - vp

    def _set(self, stacked):
        self._stacked = stacked
        self.body.setDirection(
            QtWidgets.QBoxLayout.TopToBottom if stacked
            else QtWidgets.QBoxLayout.LeftToRight)

    def eventFilter(self, obj, ev):
        if ev.type() not in (QtCore.QEvent.Resize, QtCore.QEvent.LayoutRequest):
            return False
        host = self.sa.widget()
        if obj is not self.vp and obj is not host:
            return False
        vp = self.vp.width()
        if vp <= 0 or host is None:
            return False
        over = self.overflow()
        if self._stacked:
            if over > 1:
                # Even stacked, one column is wider than the window. Keep the
                # memory of what it wanted instead of letting the columns bounce
                # back on the next event.
                self._floor = max(self._floor, vp + over)
            elif self._floor and vp >= self._floor:
                # Come back to two columns only once the window has genuinely
                # grown past the width that overflowed.
                self._floor = 0
                self._set(False)
        elif over > 1:
            # Measured, not predicted: a column is drawn past the right edge.
            self._floor = vp + over
            self._set(True)
        return False


def page_shell(eyebrow_text, title, sub="", actions=()):
    """Standard page: fixed header (eyebrow / title / subtitle, actions on the
    right) over ONE scrolling body. Returns (page_widget, body_layout)."""
    w = QtWidgets.QWidget()
    root = QtWidgets.QVBoxLayout(w)
    root.setContentsMargins(T.PAGE_PAD_X, T.PAGE_PAD_Y, T.PAGE_PAD_X,
                            T.PAGE_PAD_Y)
    root.setSpacing(T.S_16)
    head = QtWidgets.QHBoxLayout()
    head.setSpacing(T.S_16)
    txt = QtWidgets.QVBoxLayout()
    txt.setSpacing(T.S_2)
    if eyebrow_text:
        txt.addWidget(eyebrow(eyebrow_text))
    txt.addWidget(page_title(title))
    if sub:
        txt.addWidget(subtitle(sub))
    head.addLayout(txt)
    head.addStretch(1)
    for a in actions:
        head.addWidget(a, 0, QtCore.Qt.AlignBottom)
    root.addLayout(head)
    divider(root)
    host = QtWidgets.QWidget()
    body = QtWidgets.QHBoxLayout(host)
    body.setContentsMargins(0, 0, 0, 0)
    body.setSpacing(T.S_24)
    _no_compress(body)
    sa = QtWidgets.QScrollArea()
    sa.setWidgetResizable(True)
    # Never "always off": with the stacking in _FitBody there should be no
    # overflow left to hide, but a page that grows a third column someday must
    # not lose it past the edge in silence.
    sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
    sa.setWidget(host)
    sa._fit = w._fit = _FitBody(body, sa)
    sa.viewport().installEventFilter(sa._fit)
    host.installEventFilter(sa._fit)
    root.addWidget(sa, 1)
    return w, body


# ---------------------------------------------------------------- pages
class CreatePage(QtWidgets.QWidget):
    """The front door. One button, and the machine's own answer beside it.

    This page used to be an order form: type a topic, choose a niche, choose a
    voice, name a title, pick a thumbnail style -- five decisions the machine
    was built to make without him, presented as five blanks. The owner's law is
    that JOJO runs unattended, so the door now opens on what the director
    picked from the shelf it cut today and one action. Everything the form used
    to demand is still there, inside Override, for the day he wants to drive.
    """

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        self._plan = {}
        # Which Needs-you operation is running right now, so its button can say
        # "Working..." instead of sitting there looking like it did nothing.
        self._wait_busy = None
        # Topics a stopped batch is holding for a resume. 0 means the Resume
        # button has no door behind it and says so by staying dark.
        self._resume_held = 0
        self._run_busy = False

        # ---- the one action ----
        self.btn_run = primary_btn("Ship today's video", icon="bolt")
        self.btn_run.setMinimumHeight(T.H_LG)
        self.btn_run.clicked.connect(self._generate)
        self.btn_stop = danger_btn("Stop", icon="stop")
        self.btn_stop.setEnabled(False)
        self.btn_stop.hide()
        self.btn_stop.clicked.connect(self.ctrl.request_stop)

        page, body = page_shell(
            "Today", "One video, today",
            "JOJO picks it off the shelf it built, writes it, voices it, cuts "
            "it and ships it. Nothing on this page has to be filled in.",
            [self.btn_stop, self.btn_run])
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)
        sa, col = scroll_column()
        body.addWidget(sa, 1)
        r, rl = rail()
        body.addWidget(r, 0)

        # ---- what actually went out ----
        self.pulse_badge = Badge("reading the ledger", "neutral")
        cs, csl = card("What shipped", badge=self.pulse_badge, icon="upload")
        self.last_title = _label("Nothing shipped yet", "CardHint", wrap=True)
        csl.addWidget(self.last_title)
        self.last_meta = _label("", "RowHint", wrap=True)
        csl.addWidget(self.last_meta)
        self._last_file, self._last_vid, self._last_ig = "", "", ""
        lrow = flow_row(csl, T.S_8)
        self.btn_play = ghost_btn("Play", icon="play")
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self._play_last)
        self.btn_upload = ghost_btn("Upload", icon="upload")
        self.btn_upload.setEnabled(False)
        self.btn_upload.clicked.connect(self._upload_last)
        self.btn_ig = ghost_btn("Instagram", icon="play")
        self.btn_ig.setEnabled(False)
        self.btn_ig.clicked.connect(lambda _c: self._open(self._last_ig))
        for b in (self.btn_play, self.btn_upload, self.btn_ig):
            lrow.addWidget(b)
        divider(csl)
        self.ship_lay = QtWidgets.QVBoxLayout()
        self.ship_lay.setSpacing(T.S_4)
        csl.addLayout(self.ship_lay)
        self.ledger_line = meta("")
        csl.addWidget(self.ledger_line)
        col.addWidget(cs)

        # ---- what only he can do ----
        self.wait_badge = Badge("checking", "neutral")
        cw, cwd = card("Needs you", badge=self.wait_badge, icon="shield")
        self.wait_lay = QtWidgets.QVBoxLayout()
        self.wait_lay.setSpacing(T.ROW_GAP)
        cwd.addLayout(self.wait_lay)
        col.addWidget(cw)

        # ---- what the machine decided ----
        self.pick_badge = Badge("reading the shelf", "neutral")
        c0, c0l = card("Today's pick", badge=self.pick_badge, icon="bulb")
        self.pick_topic = _label("–", "PickTopic", wrap=True)
        c0l.addWidget(self.pick_topic)
        self.pick_why = meta("")
        c0l.addWidget(self.pick_why)
        self.pick_note = _label("", "RowHint", wrap=True)
        c0l.addWidget(self.pick_note)
        divider(c0l)
        c0l.addWidget(section_label("Next on this lane"))
        self.alt_lay = QtWidgets.QVBoxLayout()
        self.alt_lay.setSpacing(T.S_4)
        c0l.addLayout(self.alt_lay)
        prow = flow_row(c0l, T.S_8)
        self.btn_swap = quiet_btn("Use the next row", icon="refresh")
        self.btn_swap.clicked.connect(self._swap_pick)
        self.btn_shelf = quiet_btn("See the whole shelf", icon="library")
        self.btn_shelf.clicked.connect(lambda _c: studio._go(2, "Ideas"))
        self.btn_own = quiet_btn("Type my own", icon="doc")
        self.btn_own.clicked.connect(self._open_override)
        for b in (self.btn_swap, self.btn_shelf, self.btn_own):
            prow.addWidget(b)
        col.addWidget(c0)

        # ---- the machinery, on demand ----
        # This used to be the first thing on the page: a stage list under the
        # heading "What happens when you press it" and a 220-pixel console.
        # Both are the machine talking about itself, and neither answers a
        # question the owner asks. They stay -- a run that prints nothing is a
        # run nobody can debug -- but they open on a click, and open
        # themselves the moment a run starts.
        self.run_badge = Badge("idle", "neutral")
        c1, c1l = card("The machine", badge=self.run_badge, icon="cpu")
        self.btn_mach = link_btn("show the stages and the run log")
        self.btn_mach.setCheckable(True)
        self.btn_mach.toggled.connect(self._show_machine)
        c1l.addWidget(self.btn_mach)
        self._mach = QtWidgets.QWidget()
        ml = QtWidgets.QVBoxLayout(self._mach)
        ml.setContentsMargins(0, 0, 0, 0)
        ml.setSpacing(T.ROW_GAP)
        self.stages = StageList(C.STAGES)
        ml.addWidget(self.stages)
        self.plan_line = _label("", "RowHint", wrap=True)
        ml.addWidget(self.plan_line)
        foot = QtWidgets.QHBoxLayout()
        self.btn_resume = quiet_btn("Resume batch", icon="refresh")
        self.btn_resume.setEnabled(False)
        self.btn_resume.clicked.connect(self._resume)
        foot.addWidget(self.btn_resume)
        foot.addStretch(1)
        ml.addLayout(foot)
        divider(ml)
        self.log = QtWidgets.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setProperty("mono", "true")
        self.log.setMaximumBlockCount(C.LOG_MAX_LINES)
        self.log.setPlaceholderText(
            "Nothing has run yet. Press the button and the script, voice, "
            "clips, render and ship steps print here as they happen -- this is "
            "the same text the shift writes to disk.")
        self.log.setMinimumHeight(220)
        ml.addWidget(self.log)
        lrow = QtWidgets.QHBoxLayout()
        self.log_count = meta("0 lines")
        lrow.addWidget(self.log_count)
        lrow.addStretch(1)
        b_clear = quiet_btn("Clear")
        b_clear.clicked.connect(self.log.clear)
        lrow.addWidget(b_clear)
        ml.addLayout(lrow)
        c1l.addWidget(self._mach)
        self._mach.hide()
        col.addWidget(c1, 1)

        # ---- override: the form this page used to be ----
        self._ov = QtWidgets.QWidget()
        ovl = QtWidgets.QVBoxLayout(self._ov)
        ovl.setContentsMargins(0, 0, 0, 0)
        ovl.setSpacing(T.ROW_GAP)
        c3, c3l = card("Override", icon="sliders")
        self.btn_toggle = link_btn("change the pick, the voice, the look")
        self.btn_toggle.setCheckable(True)
        self.btn_toggle.toggled.connect(self._show_override)
        c3l.addWidget(self.btn_toggle)
        self.override_hint = _label(
            "Closed because the machine does not need it. Open it to name a "
            "topic yourself, force a lane, change the voice, or hold the video "
            "back from YouTube.", "RowHint", wrap=True)
        c3l.addWidget(self.override_hint)
        c3l.addWidget(self._ov)
        self._ov.hide()

        self.topic = entry("Type a topic to override the shelf",
                           max_width=None)
        field_block(ovl, "Topic", self.topic,
                    "Empty means the pick above. One line in Ideas > batch "
                    "overrides it for a whole batch.")
        grid = QtWidgets.QGridLayout()
        grid.setHorizontalSpacing(T.S_16)
        grid.setVerticalSpacing(T.S_8)
        self.niche = combo(["Auto — today's lane"] + list(C.NICHES),
                           max_width=None)
        self.voice = combo(self.ctrl.load_voices(), max_width=None)
        self.btn_preview = quiet_btn("Preview", icon="play")
        self.btn_preview.setFixedWidth(104)
        self.btn_preview.clicked.connect(self._preview_voice)
        vcell = _wrap()
        vh = QtWidgets.QHBoxLayout(vcell)
        vh.setContentsMargins(0, 0, 0, 0)
        vh.setSpacing(T.S_8)
        vh.addWidget(self.voice, 1)
        vh.addWidget(self.btn_preview)
        grid.addWidget(section_label("Lane"), 0, 0)
        grid.addWidget(section_label("Voice"), 0, 1)
        grid.addWidget(self.niche, 1, 0)
        grid.addWidget(vcell, 1, 1)
        ovl.addLayout(grid)
        self.video_title = entry("Leave empty and JOJO writes the title",
                                 max_width=None)
        field_block(ovl, "Title", self.video_title)
        self.voice_fallback = check("")
        row(ovl, "English fallback", self.voice_fallback,
            "If translation fails, render in English instead of stopping.")
        divider(ovl)
        self.thumb_style = Segmented(["auto", "money", "clean"])
        row(ovl, "Thumbnail style", self.thumb_style,
            "Money leans on numbers and cash, clean is type only.")
        self.clips = Segmented(["1", "2", "3", "4"], current=1)
        row(ovl, "Clips per sentence", self.clips,
            "More cuts feel busier and take longer to render.")
        self.visual = check("")
        row(ovl, "Smart scene match", self.visual,
            "Pick each clip from what the line actually says.")
        self.watermark = check("")
        row(ovl, "Watermark", self.watermark,
            "Puts your handle on the render and in the description.")
        self.brand_handle = entry("@yourhandle", max_width=220)
        row(ovl, "Handle", self.brand_handle, "Used by the watermark.")
        self.fast = check("")
        row(ovl, "Fast mode", self.fast,
            "Under 3 minutes with simpler visuals.")
        divider(ovl)
        self.review = check("")
        row(ovl, "Save for review", self.review,
            "Keep the file here before anything is published.")
        self.upload = check("")
        row(ovl, "Upload to YouTube", self.upload,
            "Needs the channel connected in Settings > Accounts.")
        self.reels_upload = check("")
        row(ovl, "Post to Reels too", self.reels_upload,
            "Cuts a vertical copy and sends it to Meta.")
        self.stagger = check("")
        self.stagger.setEnabled(False)
        row(ovl, "Space out releases", self.stagger,
            "8:00, then 13:00, then 19:00.")
        self.upload.toggled.connect(self._toggle_stagger)
        self.reels_upload.toggled.connect(self._toggle_stagger)
        col.addWidget(c3)
        col.addStretch(1)

        # ---- rail ----
        sc, scl = card("The job", icon="bolt")
        self.kv = {}
        for key, label in (("lane", "Lane"), ("topic", "Topic"),
                           ("voice", "Voice"), ("title", "Title"),
                           ("dest", "Destination"), ("time", "Est. time")):
            line = QtWidgets.QHBoxLayout()
            line.setSpacing(T.S_8)
            k = _label(label, "KvKey")
            v = _label("–", "KvVal", wrap=True)
            v.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            k.setMinimumWidth(78)
            line.addWidget(k)
            line.addWidget(v, 1)
            scl.addLayout(line)
            self.kv[key] = v
        self.run_hint = _label("", "RowHint", wrap=True)
        self.run_hint.hide()
        scl.addWidget(self.run_hint)
        rl.addWidget(sc)

        mc, mcl = card("Machine health", icon="crew")
        self.machine = {}
        for key, label in (("ship", "Shipped"), ("rows", "Shelf rows"),
                           ("lanes", "Lanes stocked"), ("cut", "Shelf cut"),
                           ("reels", "Instagram"),
                           # Named for what error_budget actually measures --
                           # failed requests before the machine pauses itself.
                           # Measured 2026-12-18: it read "Bulk lanes | clear ·
                           # 1 of 3 defects used", a label for a page that does
                           # not exist and a sentence that denied its own number.
                           ("budget", "Mistake budget")):
            line = QtWidgets.QHBoxLayout()
            line.setSpacing(T.S_8)
            k = _label(label, "KvKey")
            v = _label("–", "KvVal", wrap=True)
            v.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            k.setMinimumWidth(84)
            line.addWidget(k)
            line.addWidget(v, 1)
            mcl.addLayout(line)
            self.machine[key] = v
        b_ref = quiet_btn("Refresh", icon="refresh")
        b_ref.clicked.connect(self.refresh)
        mcl.addWidget(b_ref, 0, QtCore.Qt.AlignLeft)
        rl.addWidget(mc)
        rl.addStretch(1)

        for wdg in (self.topic, self.video_title, self.brand_handle):
            wdg.textChanged.connect(self._refresh_summary)
        for cbx in (self.niche, self.voice):
            cbx.currentIndexChanged.connect(self._refresh_summary)
        for seg in (self.clips,):
            seg.changed.connect(self._refresh_summary)
        for cbx in (self.upload, self.reels_upload, self.review, self.fast):
            cbx.toggled.connect(self._refresh_summary)
        self._alt_cycle = 0

        self.ctrl.log.connect(self._on_log)
        self.ctrl.status.connect(self._set_status)
        self.ctrl.busy.connect(self._on_busy)
        self.ctrl.stage.connect(self._on_stage)
        self.ctrl.done.connect(self._on_done)
        self.ctrl.preview.connect(self._on_preview)
        self.ctrl.needs.connect(self._on_need)
        self.ctrl.resumable.connect(self._on_resumable)
        self.refresh()
        # B40: the first sample of a voice costs ~16s of local-brain load,
        # every click after that is instant from the cache. Make him the
        # second click while he is still reading the page.
        QtCore.QTimer.singleShot(3500, self._warm_preview)

    # -- the pick --------------------------------------------------------
    def _poll_ext_lock(self):
        """Wake the ship button once the other shift's lock is gone. Armed by
        refresh() while another process owns the machine, so a button he cannot
        use never sits dead until he changes pages."""
        self._ext_scheduled = False
        try:
            self.refresh()
        except Exception:  # noqa: BLE001
            pass

    def refresh(self):
        """Re-read the shelf and the directive. Read-only: the picker's own
        diet_shelf() would start a scout, and a page refresh is not a job."""
        try:
            self._plan = self.ctrl.today_plan(self.niche.currentText())
        except Exception as _e:  # noqa: BLE001
            self._plan = {"kind": "empty", "lane": "", "topic": "",
                          "why": f"the shelf could not be read ({_e})",
                          "alternates": [], "rows": 0, "lanes": 0,
                          "asof": "", "held": 0}
        # A batch stopped while he was on another page: the button still has to
        # reflect what the machine holds, not what this window last saw.
        _rs = getattr(self.ctrl, "resume_state", None)
        self._resume_held = len(_rs[0]) if _rs else 0
        self._apply_resume_state()
        # "Ship today's video" must not read as idle while another JOJO process
        # owns the machine. Measured 2026-12-18 19:36: the autopilot was
        # rendering, this badge said "idle", the button was live, and his press
        # burned two crew debates and a ten-candidate hook lab before printing
        # "PIPELINE BUSY ... joined, not doubled" and making nothing. The live
        # state is shown, and the dead press is removed, before the click.
        if not self._run_busy:
            try:
                from proc import busy_elsewhere as _busy_x
                _xb, _xwho = _busy_x()
            except Exception:  # noqa: BLE001
                _xb, _xwho = False, ""
            if _xb:
                self.btn_run.setEnabled(False)
                # A wake-up, or the button stays dead until he changes pages.
                # 20s is cheap: it only reads a lock file, and it re-arms while
                # the machine is owned, then stops.
                if not getattr(self, "_ext_scheduled", False):
                    self._ext_scheduled = True
                    QtCore.QTimer.singleShot(20000, self._poll_ext_lock)
                self.btn_run.setToolTip(
                    f"Another JOJO shift is rendering ({_xwho or 'unknown'}). "
                    "It owns this machine until it finishes.")
                self._flash(f"A shift is already rendering ({_xwho or 'unknown'}). "
                            f"This button wakes when it ends; pressing it now "
                            f"would spend nothing and make nothing.")
            else:
                self.btn_run.setEnabled(True)
                self.btn_run.setToolTip("")
        p = self._plan
        kind = p.get("kind") or "empty"
        self.pick_topic.setText(_shown(p.get("topic"))
                                or "Nothing on the shelf yet")
        if kind == "order":
            _raw = str(p.get("why") or "")
            _say, _held = plain_pick(_raw)
            self.pick_why.setText(_say)
            self.pick_why.setToolTip(_raw)
            if _held:
                self.pick_badge.set("warn",
                                    f"{p.get('lane') or 'today'} · held")
                self.pick_note.setText(
                    "The director ordered this lane, and its own checks "
                    "stopped this row: " + "; ".join(_held) + ". Pressing the "
                    "button asks the director again, and it can land on a "
                    "different row.")
            else:
                self.pick_badge.set("ok",
                                    f"{p.get('lane') or 'today'} · ordered")
                self.pick_note.setText(
                    "This is the order the director issued today. The button "
                    "runs it; the title is written by the title maker, not "
                    "copied.")
        elif kind == "shelf":
            _raw = str(p.get("why") or "")
            _say, _held = plain_pick(_raw)
            self.pick_why.setText(_say)
            self.pick_why.setToolTip(_raw)
            self.pick_badge.set("warn" if _held else "live",
                                f"{p.get('lane') or 'lane'} · "
                                + ("held" if _held else "shelf top"))
            if _held:
                self.pick_note.setText(
                    "Top of the shelf, and the director's checks stopped it: "
                    + "; ".join(_held) + ". Pressing the button lets the "
                    "director choose again, and it may land on a different row.")
            else:
                self.pick_note.setText(
                    "Top of the shelf this lane was cut from"
                    + (f", {p.get('asof')}" if p.get("asof") else "")
                    + ". Pressing the button lets the director choose again, "
                      "and it may land on a different row.")
        else:
            self.pick_badge.set("warn", "no shelf")
            self.pick_why.setText("")
            self.pick_note.setText(
                "The shelf is empty, so the button will scout a lane before it "
                "writes anything. That costs a few minutes and needs the "
                "network.")
        clear_layout(self.alt_lay)
        alts = p.get("alternates") or []
        if not alts:
            self.alt_lay.addWidget(meta("No second row on this lane — the "
                                        "shelf needs a re-cut."))
        for a in alts:
            line = _wrap()
            h = QtWidgets.QHBoxLayout(line)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(T.S_8)
            txt = _label(_shown(a.get("topic") or ""), "RowLabel",
                         wrap=True)
            h.addWidget(txt, 1)
            _sc = a.get("score")
            if _sc is not None:
                try:
                    h.addWidget(meta(f"score {int(float(_sc))}"))
                except Exception:  # noqa: BLE001
                    h.addWidget(meta(str(_sc)))
            b = quiet_btn("Use")
            b.clicked.connect(lambda _c, t=a.get("topic", ""),
                              n=p.get("lane", ""): self._apply_chip(t, n))
            h.addWidget(b, 0, QtCore.Qt.AlignRight)
            self.alt_lay.addWidget(line)
        self._paint_board(p)
        self._refresh_summary()

    # -- what shipped, what waits ---------------------------------------
    def _paint_board(self, p):
        """Fill the two product cards from the disk, never from memory.

        A page that only shows results for the run that happened inside this
        window tells the owner he shipped nothing on a day he shipped three
        videos before opening the app, which is exactly the complaint that
        started this rewrite.
        """
        try:
            board = C.front_board(4)
        except Exception as _e:  # noqa: BLE001
            board = {"shipped": [], "pulse": {}, "waiting": [], "ledger": None,
                     "error": str(_e)}
        rows = board.get("shipped") or []
        if not self.ctrl.last_output:
            if rows:
                _r0 = rows[0]
                self._set_last(str(_r0.get("file")) if os.path.isabs(
                    _r0.get("file") or "") else str(C.OUTPUT_DIR
                                                    / _r0.get("file", "")),
                               _r0.get("title"), _r0.get("vid"),
                               _r0.get("when"), _r0.get("ig"))
            else:
                # A card that keeps yesterday's video after the ledger was
                # emptied is claiming a ship the machine cannot show.
                self._set_last()
        clear_layout(self.ship_lay)
        for _r in rows[1:]:
            line = _wrap()
            h = QtWidgets.QHBoxLayout(line)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(T.S_8)
            t = _label(_shown(_r.get("title")) or "untitled run", "RowLabel",
                       wrap=True)
            h.addWidget(t, 1)
            h.addWidget(meta(_r.get("age") or ""), 0)
            for _k, _l, _u in (("yt", "YouTube", _r.get("yt")),
                               ("ig", "Instagram", _r.get("ig"))):
                b = link_btn(_l)
                b.setEnabled(bool(_u))
                if not _u:
                    # A pointing hand over a button that cannot open anything is
                    # the interface promising an address it does not have.
                    b.setCursor(QtCore.Qt.ArrowCursor)
                    b.setToolTip("Instagram has no address for this video "
                                 "because it was never posted there."
                                 if _k == "ig" else
                                 "No YouTube address was filed for this run.")
                else:
                    b.clicked.connect(
                        lambda _c, u=str(_u): self._open(u))
                h.addWidget(b, 0)
            self.ship_lay.addWidget(line)
        pu = board.get("pulse") or {}
        _v = pu.get("views")
        # The badge carries six words at most. A longer one is not "more
        # honest": measured on the 1240x848 capture of this page, a badge that
        # read "4 views · 7d · counted 23:05 · YouTube still reporting late"
        # widened its own card past the column and cut the YouTube buttons off
        # the right edge of the window. The detail lives on the line below.
        _detail = []
        if _v is None:
            self.pulse_badge.set("neutral", "views unknown")
            _detail.append("No view count has been measured on this machine "
                           "yet, so this page prints none instead of a zero.")
        else:
            # Green is not earned by a number above zero; the badge states the
            # measurement and only warns when the channel is genuinely unseen.
            self.pulse_badge.set("warn" if not _v else "neutral",
                                 f"{_v} view{_s(_v)}"
                                 + (f" · {pu.get('window')}"
                                    if pu.get("window") else ""))
            if pu.get("at"):
                _clk = clock_of(pu.get("at"))
                if _clk:
                    _detail.append(f"counted {_clk}")
            if pu.get("lag"):
                _detail.append("YouTube was still reporting late")
            if pu.get("live") is not None:
                # The number he can check against Studio in the same minute,
                # stated as what it is: a sum of the counters on the films, not
                # a window. Both clocks stay on the page; neither is merged.
                _detail.append("counters on the last %d films add to %s "
                               "(read %s)" % (pu.get("live_films"),
                                              pu.get("live"),
                                              str(pu.get("live_at"))[11:16]))
        _n = board.get("ledger")
        _bits = [f"{_disp(_n)} shipped from this machine"
                 if _n is not None else "the upload ledger could not be read"]
        if p.get("rows") is not None:
            _bits.append(f"shelf {_disp(p.get('rows'))} rows")
        _bits.append(f"cut {p.get('asof') or 'never'}")
        _bits += _detail
        self.ledger_line.setText(" · ".join(_bits))

        waits = board.get("waiting") or []
        clear_layout(self.wait_lay)
        if not waits:
            self.wait_badge.set("ok", "clear")
            self.wait_lay.addWidget(_label(
                "Nothing needs you. The machine has no video held back, no "
                "promise unpaid, and no lane paused.", "RowHint", wrap=True))
        else:
            self.wait_badge.set("warn", f"{len(waits)} waiting")
            _rec = {}
            for _r in C.action_receipts(4):
                _rec.setdefault(str(_r.get("op") or ""), _r)
            for w in waits:
                line = _wrap()
                h = QtWidgets.QHBoxLayout(line)
                h.setContentsMargins(0, 0, 0, 0)
                h.setSpacing(T.S_8)
                h.addWidget(_label(str(w.get("text") or ""), "RowLabel",
                                   wrap=True), 1)
                # One verb per row, and it is the verb of the operation the row
                # names in the controller. The owner's verdict on the old card
                # was "the fixes buttons dont fix a damn thing, so why are they
                # there" -- they were there because the label came from the row's
                # *kind*, and the handler only changed pages.
                op = str(w.get("op") or "")
                b = quiet_btn(str(w.get("verb") or "Show them"))
                if op in C.OPS:
                    if self._wait_busy == op:
                        b.setEnabled(False)
                        b.setText("Working...")
                    b.clicked.connect(lambda _c, o=op: self._act(o))
                else:
                    b.clicked.connect(
                        lambda _c, k=str(w.get("action") or ""): self._goto(k))
                h.addWidget(b, 0)
                self.wait_lay.addWidget(line)
                _sh = _rec.get(op) if op else None
                if _sh:
                    # The proof, not the promise: what the last press returned,
                    # with the minute it returned.
                    self.wait_lay.addWidget(meta(
                        plain_counts(
                            "%s  %s" % (str(_sh.get("at") or "")[11:16],
                                        str(_sh.get("summary") or "")))[:200]))
                    for _d in (_sh.get("detail") or [])[:2]:
                        self.wait_lay.addWidget(
                            meta(plain_counts(str(_d))[:200]))
        try:
            _r, _u, _q, _d = C.machine_counts()
        except Exception:  # noqa: BLE001
            _r = _u = _q = _d = None
        # A missing number is not zero and it is not the word None. Zero
        # would tell the owner the channel has no uploads; None is the
        # interpreter's own name for "the read did not happen". Both are
        # wrong on a product surface, so the row says what the machine
        # actually knows.
        _lanes = p.get("lanes")
        self.machine["rows"].setText(_disp(p.get("rows")))
        self.machine["lanes"].setText(
            f"{_lanes} of {len(C.NICHES)}" if _lanes is not None
            else "not cut yet")
        self.machine["cut"].setText(p.get("asof") or "never")
        self.machine["ship"].setText(
            f"{_disp(_u)} out, {_disp(_d)} on disk"
            if _u is not None or _d is not None else "ledger not read yet")
        self.machine["reels"].setText(C.reels_health_text())
        try:
            from error_budget import budget_status as _bs
            _st = _bs()
            _used = int(_st.get("requests_failed") or 0)
            _allow = int(_st.get("freeze_fails_allowed") or 3)
            self.machine["budget"].setText(
                "paused" if _st.get("freeze") else
                (f"{_used} of {_allow} used" if _used
                 else f"none of {_allow} used"))
        except Exception:  # noqa: BLE001
            self.machine["budget"].setText("not measured")

    def _show_override(self, on):
        self._ov.setVisible(bool(on))
        self.btn_toggle.setText("hide it again" if on else
                                "change the pick, the voice, the look")

    def _open_override(self):
        self.btn_toggle.setChecked(True)
        self._ov.show()
        self.topic.setFocus()

    def _swap_pick(self):
        """Walk to the next row on the shelf without touching the ledger."""
        alts = self._plan.get("alternates") or []
        if not alts:
            self._flash("Nothing else on this lane — the shelf needs a re-cut.")
            return
        self._alt_cycle = (self._alt_cycle + 1) % (len(alts) + 1)
        if self._alt_cycle == 0:
            self.refresh()
            self._flash("Back to the top of the shelf.")
            return
        a = alts[self._alt_cycle - 1]
        self.topic.setText(a.get("topic") or "")
        self.btn_toggle.setChecked(True)
        self._flash(f"Override set to: {(a.get('topic') or '')[:60]}")

    def _lane_choice(self):
        """The combo's first item is the machine's own answer, so the lane the
        run gets is the lane the director rotates to today."""
        raw = self.niche.currentText()
        if raw.startswith("Auto"):
            return str(self._plan.get("lane") or (C.NICHES[0] if C.NICHES
                                                  else "Finance"))
        return raw

    def _warm_preview(self):
        try:
            if self.ctrl.worker and self.ctrl.worker.is_alive():
                return
            out = str(C.OUTPUT_DIR / ".voice_preview.mp3")
            if os.path.exists(out) and os.path.getsize(out) > 1000:
                return
            key = self.ctrl.voice_key(self.voice.currentText())

            def _go():
                try:
                    import asyncio
                    from tts_engine import preview_voice
                    asyncio.run(preview_voice(key, out))
                except Exception:  # noqa: BLE001
                    # A warm-up that fails is not a user-facing failure: the
                    # button still makes the sample on the click.
                    pass

            import threading
            threading.Thread(target=_go, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    # -- reads ----------------------------------------------------------
    def current_ui(self):
        try:
            clips = max(1, min(4, int(self.clips.currentText() or 2)))
        except Exception:  # noqa: BLE001
            clips = 2
        _choice = self.niche.currentText()
        return {
            # "niche" is the lane the run gets; "lane_choice" is what the box
            # says. They differ when the box is on Auto, and the settings file
            # must remember the box, not today's answer -- otherwise one run on
            # a Tuesday locks the door shut for the rest of the week.
            "niche": self._lane_choice(),
            "lane_choice": _choice,
            "manual_lane": not _choice.startswith("Auto"),
            "voice_label": self.voice.currentText(),
            "clips": clips,
            "upload": self.upload.isChecked(),
            "reels_upload": self.reels_upload.isChecked(),
            "topic": self.topic.text(),
            "video_title": self.video_title.text().strip(),
            "watermark_on": self.watermark.isChecked(),
            "brand_handle": self.brand_handle.text().strip(),
            "stagger": self.stagger.isChecked(),
            "review": self.review.isChecked(),
            "visual": self.visual.isChecked(),
            "fast": self.fast.isChecked(),
            "thumb_style": self.thumb_style.currentText(),
            "voice_fallback": self.voice_fallback.isChecked(),
        }

    def _ui(self):
        return self.current_ui()

    def apply_defaults(self, s):
        """Settings > Defaults writes here."""
        if not s:
            return
        try:
            _lane = str(s.get("lane_choice") or "")
            if not _lane and s.get("manual_lane") and s.get("niche") in C.NICHES:
                # Only a choice made deliberately counts. A settings file that
                # predates the Auto item can hold a lane nobody picked in this
                # app, and honouring it pins the channel to that lane forever
                # -- which is the one thing an unattended machine may not do.
                _lane = str(s["niche"])
            if _lane and self.niche.findText(_lane) >= 0:
                self.niche.setCurrentText(_lane)
            voices = [self.voice.itemText(i)
                      for i in range(self.voice.count())]
            if s.get("voice") in voices:
                self.voice.setCurrentText(s["voice"])
            elif s.get("voice"):
                # The saved name can be a ghost of an old label ("English Male
                # - Michael"), and silently keeping item 0 means the screen
                # shows a voice he never picked. Ask the resolver what that
                # name speaks, then show the label that answers it.
                _key, _note = self.ctrl.voice_pair(str(s.get("voice")))
                for _lab in voices:
                    if self.ctrl.voice_key(_lab) == _key:
                        self.voice.setCurrentText(_lab)
                        break
                if _note:
                    self._flash(_note)
            if s.get("clips"):
                self.clips.set_current(int(s["clips"]) - 1)
            if s.get("thumb_style"):
                for i in range(3):
                    if self.thumb_style._btns[i].text() == s["thumb_style"]:
                        self.thumb_style.set_current(i)
            self.fast.setChecked(bool(s.get("fast")))
            self.voice_fallback.setChecked(bool(s.get("voice_fallback", False)))
            self.visual.setChecked(bool(s.get("visual", True)))
            self.review.setChecked(bool(s.get("review", True)))
            self.upload.setChecked(bool(s.get("upload")))
            self.reels_upload.setChecked(bool(s.get("reels_upload")))
            self.stagger.setChecked(bool(s.get("stagger")))
            if s.get("brand_handle"):
                self.brand_handle.setText(str(s["brand_handle"]))
            if "watermark" in s:
                self.watermark.setChecked(bool(s.get("watermark")))
            self._toggle_stagger()
            self._refresh_summary()
        except Exception:  # noqa: BLE001
            pass

    def _refresh_summary(self):
        u = self.current_ui()
        batch = [ln for ln in self.ctrl._batch_lines if ln.strip()]
        n = len(batch) if batch else 1
        self.kv["lane"].setText(u["niche"] if u["manual_lane"]
                                else f"{u['niche']} (today's rotation)")
        # The run takes the director's order when he has not typed over it, so
        # the job row says what will actually ship instead of "will choose"
        # while the pick card above names the topic.
        _shown = (self.topic.text().strip() or u["topic"]
                  or (getattr(self, "_plan", None) or {}).get("topic")
                  or "the director will choose")
        self.kv["topic"].setText(_shown[:34] + ("…" if len(_shown) > 34 else ""))
        self.kv["voice"].setText(u["voice_label"].split(" - ")[0])
        self.kv["title"].setText(u["video_title"] or "written by JOJO")
        dest = []
        if u["review"]:
            dest.append("review")
        if u["upload"]:
            dest.append("YouTube")
        if u["reels_upload"]:
            dest.append("Reels")
        self.kv["dest"].setText(" + ".join(dest) or "saved here only")
        # An estimate printed as fact is a lie with a number in it. This one is
        # only ever what the machine actually timed on this machine; before the
        # first finished run the card says so instead of guessing.
        #
        # Two sources, tried in order, and nested: written as two sibling
        # branches, an empty in-memory list produced the ledger line and the
        # next branch immediately overwrote it with an apology.
        _t = list(getattr(self.ctrl, "run_times", []) or [])
        if _t:
            _m = sorted(_t)[len(_t) // 2]
            self.kv["time"].setText(
                f"{int(_m // 60)}m {int(_m % 60):02d}s median · "
                f"{len(_t)} run{_s(len(_t))} here"
                + (f" · {n} videos" if n > 1 else ""))
        else:
            try:
                _med, _n = C.measured_shift_seconds()
            except Exception:  # noqa: BLE001
                _med, _n = 0.0, 0
            if _n:
                self.kv["time"].setText(
                    f"{int(_med // 60)}m {int(_med % 60):02d}s median · "
                    f"{_n} runs (ledger)")
            else:
                self.kv["time"].setText("not measured on this machine yet")
        # Joined from parts, so an unset voice cannot leave "voice  ·" on the
        # row: the double space is the missing value showing through.
        _voice = str(u.get("voice_label") or "").split(" - ")[0].strip()
        self.plan_line.setText(" · ".join([
            f"Lane {_disp(u.get('niche'))}",
            f"voice {_voice}" if _voice else "voice not chosen yet",
            f"{_disp(u.get('clips'))} clips per line",
            ("uploaded to " + (" + ".join(dest) if dest else "nowhere")
             if dest else "saved here for review"),
        ]))

    # -- actions --------------------------------------------------------
    def _apply_chip(self, text, niche):
        _ref = shelf_refusal(text)
        if _ref:
            _w = self.window()
            if hasattr(_w, "set_status_text"):
                _w.set_status_text(_ref)
            return
        self.topic.setText(text)
        if niche in C.NICHES:
            self.niche.setCurrentText(niche)
        self._alt_cycle = 0

    def _toggle_stagger(self):
        on = self.upload.isChecked() or self.reels_upload.isChecked()
        self.stagger.setEnabled(on)
        if not on:
            self.stagger.setChecked(False)

    def _generate(self):
        """The one button. Empty topic is not an error here -- it means run
        what the machine picked, which is the whole point of the page."""
        u = self._ui()
        if not (u["topic"] or "").strip() and not [
                ln for ln in self.ctrl._batch_lines if ln.strip()]:
            _pick = str(self._plan.get("topic") or "").strip()
            if _pick:
                u["topic"] = _pick
                if self.niche.currentText().startswith("Auto"):
                    u["niche"] = str(self._plan.get("lane") or u["niche"])
        reason = self.ctrl.generate(u)
        if reason:
            self._flash(reason)
        else:
            self.run_badge.set("live", "running")

    def _resume(self):
        """The held topics go back through the same entry a fresh batch uses.

        The controller now answers every way out in words, so a press that
        starts nothing reads as a sentence instead of a dead click.
        """
        reason = self.ctrl.resume_batch()
        if reason:
            self._flash(reason)
        else:
            self.run_badge.set("live", "running")

    def _on_resumable(self, n):
        """Light the only door that leads to held work, and only when it leads."""
        self._resume_held = int(n or 0)
        self._apply_resume_state()
        if self._resume_held:
            self._flash(f"{self._resume_held} topic(s) from the stopped batch "
                        f"are held. Resume takes them now.")

    def _apply_resume_state(self):
        self.btn_resume.setEnabled(bool(self._resume_held) and not self._run_busy)
        self.btn_resume.setText(
            f"Resume {self._resume_held} held" if self._resume_held
            else "Resume batch")

    def _preview_voice(self):
        """Hear the voice chosen in the box, inside this window.

        B40: this used to call tts_engine.preview_voice with one argument
        while the function takes two and is a coroutine, so it raised
        TypeError into the log panel while the screen promised "listen for
        a sample shortly" -- the button had never made a sound. The reason
        now arrives as words on the hint line, and the audio plays in
        process instead of throwing the OS media player over his screen.
        """
        import voice_player as VP
        if VP.is_playing():
            VP.stop()
            self.btn_preview.setText("Preview")
            self._flash("Stopped.")
            return
        if getattr(self, "_preview_busy", False):
            self._flash("One voice at a time -- the sample is still being made.")
            return
        label = self.voice.currentText()
        key = self.ctrl.voice_key(label)
        self._preview_busy = True
        self.btn_preview.setText("Making it...")
        out = str(C.OUTPUT_DIR / ".voice_preview.mp3")
        # Measured 2026-11-07: the first sample of a voice costs ~16s on
        # this laptop (the local brain loads), every click after that is
        # instant from the cache. A spinner with no number reads as a hang,
        # so say which of the two he is waiting on.
        if os.path.exists(out):
            self._flash("Playing " + label + " from the cached sample.")
        else:
            _msg = ("Making a sample of " + label
                    + " -- the first one takes about 15 seconds.")
            try:
                import tts_engine as _TE44
                if key in _TE44.GEMINI_IDS:
                    # The free lane is not free of waiting or of a day: 3
                    # sentences a minute, 10 per model. He hears that number
                    # here, on the page he is already looking at, before he
                    # decides to render a whole video with it.
                    _msg = ("Making a sample of " + label
                            + " -- the free cloud voice is allowed 3 "
                            "sentences a minute, so this one can take up to "
                            "a minute. "
                            + str(_TE44.gemini_budget_left())
                            + " of its free sentences are left today.")
            except Exception:  # noqa: BLE001
                pass
            self._flash(_msg)

        def _go():
            try:
                import asyncio
                C.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
                from tts_engine import preview_voice
                asyncio.run(preview_voice(key, out))
                ok, why = VP.play(out)
            except Exception as e:  # noqa: BLE001
                ok, why = False, str(e)
            self.ctrl.preview_q.put((bool(ok), str(why)))

        import threading
        threading.Thread(target=_go, daemon=True).start()

    def _on_preview(self, ok, why):
        self._preview_busy = False
        self.btn_preview.setText("Stop" if ok else "Preview")
        if ok:
            self._flash("Playing the sample here -- no other window.")
        else:
            self._flash(f"No sound: {why or 'the voice could not speak'}")

    def _set_last(self, path="", title="", vid="", when="", ig=""):
        """Paint the card from a fact, not from this window's memory."""
        self._last_file = str(path or "")
        self._last_vid = str(vid or "")
        self._last_ig = str(ig or "")
        if not self._last_file:
            self.last_title.setText("Nothing shipped yet")
            self.last_meta.setText("")
            self.btn_play.setEnabled(False)
            self.btn_upload.setEnabled(False)
            self.btn_upload.setText("Upload")
            self.btn_ig.setEnabled(False)
            return
        self.last_title.setText(title or self._human_title(
            os.path.basename(self._last_file)))
        _here = os.path.exists(self._last_file)
        bits = []
        if self._last_vid:
            bits.append(f"public as {self._last_vid}")
        else:
            # A rendered file is not a published video, and the card used to
            # leave that difference for the owner to infer from a button label.
            bits.append("saved here, not published")
        if when:
            bits.append(str(when).replace("T", " "))
        bits.append(f"{os.path.getsize(self._last_file) / 1e6:.1f} MB"
                    if _here else "file missing from output/")
        self.last_meta.setText(" · ".join(bits))
        self.btn_play.setEnabled(_here)
        if self._last_vid:
            # A file that is already on the channel has one useful button left.
            # "Watch on YouTube" wrapped onto its own row beside the other two
            # and made the card look broken; the icon says it already.
            self.btn_upload.setText("YouTube")
            self.btn_upload.setEnabled(True)
        else:
            self.btn_upload.setText("Upload")
            self.btn_upload.setEnabled(_here)
        self.btn_ig.setEnabled(bool(self._last_ig))
        self.btn_ig.setText("Instagram" if self._last_ig else "Not on Instagram")
        if not self._last_ig:
            self.btn_ig.setToolTip(
                "This video never went to Instagram, so there is no address to "
                "open. The reel lane runs after the YouTube upload.")
        else:
            self.btn_ig.setToolTip(self._last_ig)

    def _open(self, url):
        """Hand one address to the browser. Empty means nothing was filed, and
        a button that opens a guessed URL is worse than a disabled one."""
        if not str(url or "").startswith("http"):
            self._flash("No address was recorded for that, so nothing opened.")
            return
        from PySide6 import QtGui as _GT
        _GT.QDesktopServices.openUrl(QtCore.QUrl(str(url)))

    def _act(self, op):
        """Press the verb a Needs-you row promised: start the real operation.

        The button is the only hand most of this machine ever gets, so it may
        not merely move him to a page about the problem. `Controller.act` answers
        with a reason when it refuses, and that reason goes on the screen.
        """
        reason = self.ctrl.act(op)
        if reason:
            self._flash(reason)
            return
        self._wait_busy = op
        self.refresh()
        self._flash("Working on it -- the answer lands on this card.")

    def _on_need(self, row):
        """A Needs-you operation finished: clear the busy mark and repaint.

        The receipt came from disk, so what shows here is what a reader of the
        ledger would read back, not what the button hoped for.
        """
        self._wait_busy = None
        try:
            _sum = plain_counts(str((row or {}).get("summary") or ""))
            if _sum:
                self.studio.set_status_text(_sum[:180])
        except Exception:  # noqa: BLE001
            pass
        self.refresh()

    def _goto(self, page_key):
        """Jump to the page that can change the thing the row names."""
        _want = {"clips": "Clips", "crew": "Autopilot", "library": "Library",
                 "settings": "Settings", "ideas": "Topics"}.get(
                     str(page_key or ""), "")
        for _i, _e in enumerate(NAV):
            if _want and _e[1] == _want:
                self.studio._go(_i, _want)
                return
        self._flash("That page is not open in this window yet.")

    def _show_machine(self, on):
        self._mach.setVisible(bool(on))
        self.btn_mach.setText("hide it again" if on else
                              "show the stages and the run log")

    def _upload_last(self):
        if self._last_vid:
            from PySide6 import QtGui as _GT
            _GT.QDesktopServices.openUrl(
                QtCore.QUrl(f"https://youtu.be/{self._last_vid}"))
            return
        self.btn_upload.setEnabled(False)
        reason = self.ctrl.upload_last(self.niche.currentText())
        if reason:
            self.btn_upload.setEnabled(True)
            self._flash(reason)

    def _play_last(self):
        p = self.ctrl.last_output or self._last_file
        if not p:
            self._flash("No finished video to play yet.")
            return
        from proc import open_path
        ok, why = open_path(p)
        if not ok:
            self._flash(f"Could not open the video ({why})")

    def _flash(self, msg):
        self.run_hint.setText(msg)
        self.run_hint.show()

    # -- controller slots ----------------------------------------------
    def _on_log(self, line):
        self.log.appendPlainText(line.rstrip("\n"))
        self.log_count.setText(f"{self.log.blockCount()} lines")
        try:
            self.ctrl.scan_stage(line)
        except Exception:  # noqa: BLE001
            pass

    def _set_status(self, text):
        self.studio.set_status_text(text)

    def _on_busy(self, busy):
        self._run_busy = bool(busy)
        self.btn_run.setEnabled(not busy)
        self.btn_stop.setEnabled(bool(busy))
        self.btn_stop.setVisible(bool(busy))
        self.btn_preview.setEnabled(not busy)
        self.run_badge.set("live" if busy else "neutral",
                           "running" if busy else "idle")
        self._apply_resume_state()
        if busy:
            self.stages.reset()
            # A run he started has to show its own progress. The panel stays
            # closed at rest and opens by itself while the machine works, so
            # hiding the machinery never means losing the trail.
            self.btn_mach.setChecked(True)
            self._show_machine(True)

    def _on_stage(self, idx, failed):
        self.stages.set(idx, failed)

    def _on_done(self, path):
        if path:
            # The run's own end signal is a path. The ledger knows whether that
            # path went public, under what id, and where the reel landed, so the
            # card is painted from the ledger when it can be and only falls back
            # to the bare file when the machine truly has not shipped it.
            row = C.ship_row_for(path)
            if row:
                self._set_last(row["file"], row.get("title"), row.get("vid"),
                               row.get("when"), row.get("ig"))
            else:
                self._set_last(str(path))
        self.run_hint.hide()
        self._refresh_summary()

    @staticmethod
    def _human_title(stem):
        import re
        t = re.sub(r"(?i)_?(final|render|out|output|v\d+)$", "", str(stem))
        t = re.sub(r"_?\d{8}([_-]?\d{4,6})?", "", t)
        t = re.sub(r"[_\-]+", " ", t).strip()
        return t or str(stem)


class TopicsPage(QtWidgets.QWidget):
    """The shelf: what the machine found moving, lane by lane, already ranked.

    Rebuilt 2026-12-16 in the same audit pass. What this page used to be: a
    "Suggestions" card that said `Scout first — nothing has been found yet`
    while the diet shelf on disk held 92 rows across 17 lanes, and a topic text
    area that asked the owner to type subjects by hand -- the exact thing he
    said he must never do ("JOJO runs without me choosing a topic"). The rows
    were already there, scored, with the reason they scored. The page just
    never read them.

    So now it reads `controller.shelf_board()` -- a file read, never a scout --
    and scouts only when he presses the button that says it will hit the
    network.
    """

    ROWS_PER_LANE = 3

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        self._scouted = []
        self._board = []

        b_scout = ghost_btn("Pull a fresh shelf", icon="search")
        b_scout.setToolTip("Reads YouTube and Instagram search for the lane "
                           "you filter to. Takes a minute; nothing is queued.")
        b_scout.clicked.connect(self._scout)
        b_use = primary_btn("Ship today's pick", icon="bolt")
        b_use.clicked.connect(self._ship_pick)
        page, body = page_shell(
            "Ideas", "The shelf",
            "Rows the machine already ranked, with the reason each one is "
            "here. Use one, or let the director use its own pick.",
            [b_use, b_scout])
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)
        sa, col = scroll_column()
        body.addWidget(sa, 1)
        r, rl = rail(300)
        body.addWidget(r, 0)

        # ---- the controls that decide what the board shows ----
        cc, ccl = card("Find a row", icon="bulb")
        crow = QtWidgets.QHBoxLayout()
        crow.setSpacing(T.S_12)
        self.lane_box = combo(["All lanes"], max_width=180)
        self.lane_box.currentIndexChanged.connect(self._rebuild)
        self.find_box = entry("filter by a word", max_width=None)
        self.find_box.textChanged.connect(self._rebuild)
        crow.addWidget(_label("Lane", "RowHint"))
        crow.addWidget(self.lane_box)
        crow.addWidget(self.find_box, 1)
        ccl.addLayout(crow)
        self.fresh_line = _label("", "Meta", wrap=True)
        ccl.addWidget(self.fresh_line)
        col.addWidget(cc)

        # ---- the board ----
        self.results_badge = Badge("0 rows", "neutral")
        rc, rcl = card("Rows", badge=self.results_badge, icon="trending")
        self.board_lay = rcl
        col.addWidget(rc)

        # ---- the batch list the Make page renders ----
        c2, c2l = card("Your topic list", icon="doc")
        self.batch_count = Badge("0 videos", "neutral")
        head = QtWidgets.QHBoxLayout()
        head.addWidget(_label("one per line = one video", "RowHint"))
        head.addStretch(1)
        head.addWidget(self.batch_count)
        c2l.addLayout(head)
        c2l.addWidget(_label("Leave this empty and Make ships today's pick. "
                             "Fill it and Make renders the list, in order.",
                             "CardHint", wrap=True))
        self.batch = QtWidgets.QPlainTextEdit()
        self.batch.setProperty("mono", "true")
        self.batch.setPlaceholderText(
            "Topics listed here are all rendered — one per line.\n"
            "Leave empty to render the single topic you typed.")
        self.batch.setMinimumHeight(150)
        self.batch.textChanged.connect(self._sync_batch)
        c2l.addWidget(self.batch)
        brow = flow_row(c2l, T.S_8)
        b_clear = quiet_btn("Clear list", icon="trash")
        b_clear.clicked.connect(self._clear)
        brow.addWidget(b_clear)
        col.addWidget(c2)
        col.addStretch(1)

        # ---- rail ----
        self.found_badge = Badge("not run yet", "neutral")
        fc, fcl = card("Scout", badge=self.found_badge, icon="search")
        fcl.addWidget(_label("A scout reads live search, keeps only the rows "
                             "that pass the fit doors, and rewrites this page.",
                             "CardHint", wrap=True))
        fr = flow_row(fcl, T.S_8)
        self.btn_yt = quiet_btn("Scout YouTube", icon="trending")
        self.btn_ig = quiet_btn("Scout Instagram", icon="instagram")
        self.btn_yt.clicked.connect(lambda: self._scout("youtube"))
        self.btn_ig.clicked.connect(lambda: self._scout("instagram"))
        fr.addWidget(self.btn_yt)
        fr.addWidget(self.btn_ig)
        rl.addWidget(fc)

        self.health_badge = Badge("", "neutral")
        sc, scl = card("Shelf health", badge=self.health_badge, icon="shield")
        self.health_lay = scl
        rl.addWidget(sc)
        rl.addStretch(1)

        self.ctrl.scouted.connect(self._offer)
        self.ctrl.status.connect(lambda t: self.studio.set_status_text(t))

    # ---- the board ----------------------------------------------------
    def refresh(self):
        """Read the shelf from disk. Never scouts: a page open must not start a
        network job (see controller._shelf_doc)."""
        try:
            self._board = self.ctrl.shelf_board()
        except Exception:  # noqa: BLE001
            self._board = []
        want = self.lane_box.currentText()
        names = ["All lanes"] + [l for l, _r, _a in self._board]
        if [self.lane_box.itemText(i) for i in range(self.lane_box.count())] \
                != names:
            self.lane_box.blockSignals(True)
            self.lane_box.clear()
            self.lane_box.addItems(names)
            idx = max(0, names.index(want)) if want in names else 0
            self.lane_box.setCurrentIndex(idx)
            self.lane_box.blockSignals(False)
        self._rebuild()
        self._fill_health()

    def _rows(self):
        """Every pickable row that matches the filter, grouped by lane. The
        caller decides how many lanes to paint; the counts on the page have to
        describe the whole shelf, not the visible slice."""
        lane = self.lane_box.currentText()
        needle = self.find_box.text().strip().lower()
        out = []
        for name, rows, age in self._board:
            if lane != "All lanes" and name != lane:
                continue
            keep = []
            for r in rows:
                if not isinstance(r, dict):
                    continue
                t = str(r.get("topic") or "").strip()
                if not t:
                    continue
                if needle and needle not in t.lower():
                    continue
                keep.append(r)
            if keep:
                out.append((name, age, keep))
        return out

    def _rebuild(self):
        lay = self.board_lay
        clear_layout(lay)
        every = self._rows()
        n = sum(len(k) for _l, _a, k in every)
        capped = bool(self.find_box.text().strip()) or \
            self.lane_box.currentText() != "All lanes"
        groups = every if capped else every[:8]
        shown = sum(min(len(k), self.ROWS_PER_LANE) for _l, _a, k in groups)
        self.results_badge.set("ok" if shown else "neutral",
                               f"{shown} of {n} rows")
        self.fresh_line.setText(
            f"{n} pickable rows across {len(every)} lanes on disk right now"
            + ("" if capped else
               f"; the first {len(groups)} lanes are below, "
               f"{shown} rows of them.")
            if n else "The shelf is empty on this machine. Pull a fresh one.")
        if not n:
            lay.addWidget(_label(
                "Nothing here matches. Scout, or clear the filter — an empty "
                "shelf means the director scouts before it ships, not that "
                "there is nothing to make.", "CardHint", wrap=True))
            return
        for name, age, keep in groups:
            head = QtWidgets.QHBoxLayout()
            head.setSpacing(T.S_8)
            head.addWidget(_label(name.upper(), "SectionLabel"))
            head.addStretch(1)
            head.addWidget(_label(f"{len(keep)} rows"
                                  + (f" · cut {age:g}h ago" if age is not None
                                     else ""), "Meta"))
            lay.addLayout(head)
            for r in keep[:self.ROWS_PER_LANE]:
                lay.addWidget(self._row_widget(name, r))
            if len(keep) > self.ROWS_PER_LANE:
                lay.addWidget(_label(
                    f"{len(keep) - self.ROWS_PER_LANE} more in {name} — filter "
                    f"to this lane to read them.", "RowHint", wrap=True))

    def _row_widget(self, lane, r):
        topic = str(r.get("topic") or "").strip()
        w = _wrap()
        h = QtWidgets.QHBoxLayout(w)
        h.setContentsMargins(0, 1, 0, 1)
        h.setSpacing(T.S_8)
        score = r.get("score")
        # The score is a rank inside its own lane, not a mark out of 100, so it
        # carries no colour claim -- the reason line under it is the evidence.
        chip = Badge(f"{score:.0f}" if isinstance(score, (int, float)) else "–",
                     "neutral")
        chip.setFixedWidth(42)
        txt = QtWidgets.QVBoxLayout()
        txt.setSpacing(0)
        _shown_topic = _shown(topic)
        lab = _label(_shown_topic[:96]
                     + ("…" if len(_shown_topic) > 96 else ""),
                     "RowLabel", wrap=True)
        lab.setToolTip(topic)
        why = str(r.get("internal_why") or r.get("why")
                  or ((r.get("demand") or {}).get("why")) or "").strip()
        txt.addWidget(lab)
        if why:
            say = plain_evidence(why, limit=3, keep_source=False)
            wl = _label(say[:150] + ("…" if len(say) > 150 else ""),
                        "RowHint", wrap=True)
            wl.setToolTip(why)
            txt.addWidget(wl)
        h.addWidget(chip)
        h.addLayout(txt, 1)
        _ref = shelf_refusal(topic)
        if _ref:
            _no = quiet_btn("won't build")
            _no.setToolTip(_ref)
            _no.setEnabled(False)
            h.addWidget(_no, 0, QtCore.Qt.AlignRight)
            _why2 = _label(_ref, "RowHint", wrap=True)
            txt.addWidget(_why2)
            return w
        b_use = quiet_btn("Use", icon="arrow-right")
        b_use.clicked.connect(lambda _c, t=topic, l=lane: self._pick(t, l))
        b_add = quiet_btn("Add")
        b_add.setToolTip("Put it on the topic list the Make page renders.")
        b_add.clicked.connect(lambda _c, t=topic: self._add_one(t))
        h.addWidget(b_use, 0, QtCore.Qt.AlignRight)
        h.addWidget(b_add, 0, QtCore.Qt.AlignRight)
        return w

    def _fill_health(self):
        lay = self.health_lay
        clear_layout(lay)
        if not self._board:
            self.health_badge.set("neutral", "no shelf")
            lay.addWidget(_label("No shelf file on disk yet.", "CardHint"))
            return
        ages = [(n, a, len(r)) for n, r, a in self._board]
        total = sum(x[2] for x in ages)
        filled = [x for x in ages if x[2]]
        dry = [x for x in ages if not x[2]]
        self.health_badge.set("ok" if filled else "warn",
                              f"{len(filled)} lane"
                              + ("" if len(filled) == 1 else "s"))
        lay.addWidget(_label(
            f"{total} rows live in {len(filled)} of {len(ages)} lanes.",
            "RowLabel", wrap=True))
        divider(lay)
        # Freshest first: the lane he can ship from today sits at the top.
        for name, age, count in sorted(
                ages, key=lambda x: (x[1] is None, x[1] or 0))[:8]:
            line = _wrap()
            h = QtWidgets.QHBoxLayout(line)
            h.setContentsMargins(0, 2, 0, 0)
            h.setSpacing(T.S_8)
            nm = _label(name, "RowLabel", wrap=True)
            cnt = _label(f"{count}" if count else "--", "KvVal")
            cnt.setFixedWidth(30)
            bd = Badge("empty" if not count else
                       ("no time" if age is None else
                        "fresh" if age <= 12 else
                        "resting" if age <= 48 else "stale"),
                       "neutral" if not count or age is None else
                       "ok" if age <= 12 else
                       "warn" if age <= 48 else "bad")
            bd.setFixedWidth(64)
            when = _label("--" if age is None else f"{age:g}h", "Meta")
            when.setFixedWidth(46)
            h.addWidget(nm, 1)
            h.addWidget(cnt)
            h.addWidget(when)
            h.addWidget(bd)
            lay.addWidget(line)
        if len(ages) > 8:
            lay.addWidget(_label(
                f"+{len(ages) - 8} more lanes on the shelf", "Meta"))
        if dry:
            lay.addWidget(_label(
                f"{len(dry)} lane{'s' if len(dry) != 1 else ''} has nothing "
                "pickable: it was cut dry, or never scouted.", "RowHint",
                wrap=True))

    # ---- actions ------------------------------------------------------
    def _scout(self, platform=None):
        p = platform or "youtube"
        self.found_badge.set("live", "scouting")
        niche = "" if self.lane_box.currentText() == "All lanes" \
            else self.lane_box.currentText()
        reason = self.ctrl.scout(niche, p)
        if reason:
            self.found_badge.set("neutral", "not run yet")
            self.studio.set_status_text(reason)

    def _offer(self, topics):
        self._scouted = list(topics or [])
        self.found_badge.set("ok" if self._scouted else "neutral",
                             f"{len(self._scouted)} found")
        self.refresh()

    def _ship_pick(self):
        """Ship today's pick for real: seed it, then run the shift the
        scheduler runs, and take him to the page where its lines appear.

        The button used to fill one text field and change pages while its label
        said "Ship". Now it calls the same entry point Task Scheduler uses
        (`launcher.py --ship-one`), so a press and a 09:00 clock cannot drift
        apart, and a refusal arrives as words rather than as a silent page turn.
        """
        try:
            plan = self.ctrl.today_plan()
        except Exception:  # noqa: BLE001
            plan = {}
        topic = (plan or {}).get("topic") or ""
        if topic:
            self.studio.create_page.topic.setText(topic)
        _crew = next((i for i, e in enumerate(NAV) if e[1] == "Autopilot"), 0)
        self.studio._go(_crew, NAV[_crew][1])
        if self.ctrl.shift_running():
            self.studio.set_status_text(
                "A shift is already running -- its lines are on this page from "
                f"the moment it started.{(' Pick: ' + topic[:60]) if topic else ''}")
            return
        started = False
        try:
            started = bool(self.ctrl.run_shift())
        except Exception as e:  # noqa: BLE001
            self.studio.set_status_text(f"The shift could not start: {e}")
            return
        self.studio.set_status_text(
            (f"Shipping today's pick: {topic[:70]}" if started and topic
             else "Shift started." if started else
             "Not started -- the reason is on this page above."))

    def _pick(self, topic, lane=""):
        _ref = shelf_refusal(topic)
        if _ref:
            self.studio.set_status_text(_ref)
            return
        self.studio.create_page.topic.setText(topic)
        if lane:
            try:
                idx = self.studio.create_page.niche.findText(lane)
                if idx >= 0:
                    self.studio.create_page.niche.setCurrentIndex(idx)
            except Exception:  # noqa: BLE001
                pass
        self.studio._go(0, "Make")
        self.studio.set_status_text(f"Topic set: {topic[:60]} — press "
                                    "\"Ship today's video\".")

    def _add_one(self, topic):
        _ref = shelf_refusal(topic)
        if _ref:
            self.studio.set_status_text(_ref)
            return
        cur = self.batch.toPlainText().rstrip()
        self.batch.setPlainText(f"{cur}\n{topic}".strip())

    def _clear(self):
        self.batch.setPlainText("")
        self.studio.set_status_text("Topic list cleared.")

    def _sync_batch(self):
        lines = self.batch.toPlainText().splitlines()
        self.ctrl._batch_lines = list(lines)
        n = len([ln for ln in lines if ln.strip()])
        self.batch_count.set("live" if n else "neutral",
                             f"{n} video{'s' if n != 1 else ''}")
        try:
            self.studio.create_page._refresh_summary()
        except Exception:  # noqa: BLE001
            pass

class ChannelPage(QtWidgets.QWidget):
    """Library: session scoreboard, YouTube connect, Reels, finished files.
    Full width — tiles and account cards read better across a wide page than
    squeezed beside a rail."""

    #: A Reels post runs in a worker thread; this tells the waiting list to
    #: rebuild itself on the GUI thread once that thread is finished with it.
    reels_dirty = QtCore.Signal()

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        b_refresh = quiet_btn("Refresh", icon="refresh")
        b_refresh.clicked.connect(self.refresh)
        page, body = page_shell("Channel", "Library",
                                "What JOJO shipped, where it went, and every "
                                "finished file on this machine.", [b_refresh])
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)
        sa, col = scroll_column()
        body.addWidget(sa, 1)

        tiles = QtWidgets.QGridLayout()
        tiles.setHorizontalSpacing(T.CARD_GAP)
        tiles.setVerticalSpacing(T.CARD_GAP)
        self.tiles = {}
        for i, (key, label, note) in enumerate((
                ("done", "Rendered", "finished files this session"),
                ("uploaded", "Uploaded", "recorded in the ledger"),
                ("queued", "Queued", "waiting to ship"),
                ("clips", "On disk", "mp4 files in output/"))):
            t = StatTile("–", label, note)
            # Four across, not two: this page owns the full window width, so a
            # 2x2 grid gave every number a 470px box and the row read as four
            # empty panels with a digit in the corner.
            tiles.addWidget(t, 0, i)
            tiles.setColumnStretch(i, 1)
            self.tiles[key] = t
        col.addLayout(tiles)

        # The ledger used to say only "public". A video that shipped at 62
        # against a bar of 70 is a different fact from one that shipped at 81,
        # and it is the fact he needs to see on the page that lists his output.
        self.quality_badge = Badge("", "neutral")
        qc, qcl = card("How good they were", badge=self.quality_badge,
                       icon="shield")
        self.quality_lay = qcl
        col.addWidget(qc)

        self.yt_badge = Badge("checking…", "neutral")
        yc, ycl = card("YouTube", badge=self.yt_badge, icon="youtube")
        self.yt_channel = _label("Not connected yet", "CardHint", wrap=True)
        ycl.addWidget(self.yt_channel)
        yrow = flow_row(ycl, T.S_8)
        self.btn_conn = primary_btn("Connect channel", icon="link")
        self.btn_conn.clicked.connect(self._connect)
        b_file = ghost_btn("Use a Google file", icon="upload")
        b_file.clicked.connect(self._import)
        b_health = quiet_btn("Health check", icon="check")
        b_health.clicked.connect(self.ctrl.health_check)
        for b in (self.btn_conn, b_file, b_health):
            yrow.addWidget(b)
        col.addWidget(yc)

        # "checking…" like the YouTube badge above, not "Not linked": no probe
        # has run yet at this line, so the negative is an invented fact — and on
        # 2026-12-18 it was the sentence the owner read while the account was
        # linked and verified.
        self.ig_badge = Badge("Checking…", "neutral")
        rc, rcl = card("Instagram Reels", badge=self.ig_badge, icon="instagram")
        rcl.addWidget(subtitle("JOJO cuts a vertical copy of every finished "
                               "video. This is the link Meta pulls it from."))
        self.reels_url = entry("public direct .mp4 link", max_width=None)
        rcl.addWidget(self.reels_url)
        rrow = flow_row(rcl, T.S_8)
        b_post = ghost_btn("Post now", icon="upload")
        b_post.clicked.connect(self._post_reel)
        b_set = quiet_btn("Reels credentials", icon="gear")
        b_set.clicked.connect(lambda: studio.go_settings("accounts"))
        for b in (b_post, b_set):
            rrow.addWidget(b)
        # Every reel Instagram could not take, one button each. The fix card's
        # drain refuses a row older than REEL_FRESH_DAYS, which is right for an
        # unattended night and wrong for a person looking at the list: that law
        # waits for a judgement no machine can make, and clicking this row IS
        # that judgement. Measured 2026-12-18: six September reels were held
        # with nothing in the app able to ship them.
        self.held_lay = QtWidgets.QVBoxLayout()
        self.held_lay.setContentsMargins(0, 0, 0, 0)
        self.held_lay.setSpacing(T.S_8)
        self.held_box = QtWidgets.QWidget(self)
        self.held_box.setLayout(self.held_lay)
        self.reels_dirty.connect(self._refresh_held)
        rcl.addWidget(self.held_box)
        self._refresh_held()
        col.addWidget(rc)

        hc, hcl = card("Finished videos", icon="play")
        hcl.addWidget(_label("double-click a row to play it", "RowHint"))
        self.history = QtWidgets.QListWidget()
        self.history.setMinimumHeight(170)
        self.history.itemDoubleClicked.connect(self._play_item)
        hcl.addWidget(self.history)
        hrow = flow_row(hcl, T.S_8)
        b_open = quiet_btn("Open folder", icon="folder")
        b_open.clicked.connect(self.ctrl.open_folder)
        hrow.addWidget(b_open)
        col.addWidget(hc)
        col.addStretch(1)
        self.ctrl.accounts.connect(self._on_accounts)
        self.ig_badge.setToolTip("Not tested")
        self.refresh()

    def _ledger(self):
        """(file name -> its uploads row, total rows in the ledger).

        Newest rows overwrite older ones for the same file, which is what he
        wants to see, but the count of rows is a different number from the count
        of files and the page has to say which one it is holding.
        """
        import json as _js
        out = {}
        try:
            rows = _js.loads((C.OUTPUT_DIR / ".uploads.json").read_text(
                encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return out, 0
        rows = rows if isinstance(rows, list) else []
        for r in rows:
            if isinstance(r, dict) and r.get("file"):
                out[str(r["file"])] = r
        return out, len(rows)

    def refresh(self):
        r, u, q, c = self.ctrl.stats()
        self.tiles["done"].set(r)
        self.tiles["uploaded"].set(u)
        self.tiles["queued"].set(q, note=(C.void_pile_line()
                                          or "waiting to ship"))
        self.tiles["clips"].set(c)
        self.history.clear()
        import datetime as _dt
        led, ledger_rows = self._ledger()
        scored = []
        listed = 0
        for p in self.ctrl.finished_videos():
            try:
                when = _dt.datetime.fromtimestamp(
                    p.stat().st_mtime).strftime("%d %b %H:%M")
                size = f"{p.stat().st_size / 1e6:.1f} MB"
            except OSError:
                when, size = "", ""
            rec = led.get(p.name) or {}
            if rec:
                listed += 1
            sc, bar, teeth = self.ctrl.gate_report(p.name)
            teeth = [t for t in teeth if t != "bar"]
            scored.append((sc, bar, teeth))
            name = _shown(rec.get("title") or rec.get("run_id") or p.stem)
            tail = ""
            if sc is not None and bar:
                tail = (f"  ·  {sc:g}/{bar:g} under bar" if sc < bar
                        else f"  ·  {sc:g}/{bar:g}")
            it = QtWidgets.QListWidgetItem(
                f"{when}   {name[:58]}{tail}".strip())
            it.setToolTip(
                f"{size}  {p.name}\n"
                + ("gate: " + ", ".join(_TEETH.get(t, t.replace("_", " "))
                                        for t in teeth[:6]) if teeth
                   else "gate: every tooth held"))
            it.setData(QtCore.Qt.UserRole, str(p))
            self.history.addItem(it)
        if self.history.count() == 0:
            self.history.addItem("no finished videos yet")
        self._fill_quality(scored, listed, ledger_rows)
        self._refresh_held()
        self.ctrl.probe_accounts()

    def _fill_quality(self, scored, listed, ledger_rows):
        """The bar, met or missed, across the runs this page can still read."""
        lay = self.quality_lay
        clear_layout(lay)
        known = [(s, b) for s, b, _t in scored if s is not None and b]
        if not known:
            self.quality_badge.set("neutral", "no gate read")
            lay.addWidget(_label(
                "None of the files on this page left a gate report, so the "
                "score of what shipped cannot be read here.", "CardHint",
                wrap=True))
            return
        bar = known[0][1]
        bars = sorted({b for _s, b in known})
        under = [x for x in known if x[0] < x[1]]
        avg = sum(s for s, _b in known) / len(known)
        self.quality_badge.set("bad" if len(under) * 2 > len(known) else
                               "warn" if under else "ok",
                               f"{len(under)} of {len(known)} under")
        bar_said = (f"a bar of {bar:g}" if len(bars) == 1 else
                    f"their own bars, {bars[0]:g} to {bars[-1]:g}")
        lay.addWidget(_label(
            f"The last {len(known)} finished files scored {avg:.0f} on average "
            f"against {bar_said}. "
            + (f"{len(under)} of them went out under it." if under else
               "None went out under it."), "RowLabel", wrap=True))
        tally = {}
        for _s, _b, teeth in scored:
            # "bar" is not a tooth the writer missed, it is this very score.
            for t in teeth:
                if t and t != "bar":
                    tally[t] = tally.get(t, 0) + 1
        misses = sorted(tally.items(), key=lambda x: -x[1])[:3]
        if misses:
            divider(lay)
            for t, n in misses:
                line = _wrap()
                h = QtWidgets.QHBoxLayout(line)
                h.setContentsMargins(0, 2, 0, 0)
                h.setSpacing(T.S_8)
                h.addWidget(_label(_TEETH.get(t, t.replace("_", " ")),
                                   "RowLabel", wrap=True), 1)
                h.addWidget(_label(f"{n} of {len(scored)}", "Meta"))
                lay.addWidget(line)
        divider(lay)
        _one = "" if ledger_rows == 1 else "s"
        lay.addWidget(_label(
            f"{listed} of these {len(scored)} files are recorded as "
            f"published; the ledger carries {ledger_rows} publish{_one}.",
            "RowHint", wrap=True))

    def _on_accounts(self, kind, ok, detail, state):
        if kind == "yt":
            self.set_youtube(ok, detail)
        else:
            self.ig_badge.set("ok" if ok else "warn"
                              if state == "identity-only" else "neutral",
                              "Linked" if ok else "Identity only"
                              if state == "identity-only" else "Not linked")
            self.ig_badge.setToolTip(detail)

    def _play_item(self, item):
        p = item.data(QtCore.Qt.UserRole) or ""
        target = p if p else str(C.OUTPUT_DIR / item.text())
        from proc import open_path
        ok, why = open_path(target)
        if not ok:
            # This except used to be `pass`: on a Mac every library row was a
            # dead button that never said why.
            self.ctrl.log_q.put(f"[Library] could not open {target} "
                                f"({why})\n")

    def set_youtube(self, ok, detail):
        self.yt_badge.set("ok" if ok else "bad",
                          "Connected" if ok else "Not connected")
        demote_connect(getattr(self, "btn_conn", None), ok)
        self.yt_channel.setText(youtube_state_text(ok, detail))

    def _connect(self):
        self.yt_badge.set("live", "waiting for browser")
        reason = self.ctrl.connect_youtube()
        if reason:
            self.studio.set_status_text(reason)

    def _import(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select the OAuth client JSON from Google Cloud", "",
            "JSON files (*.json);;All files (*.*)")
        if path:
            self.ctrl.import_secrets(path)

    def _post_reel(self):
        """Press "Post now": ship a finished file to Reels, for real.

        This button used to hand the string "reels" to crew_action, whose
        else-branch only assembled a crew and printed "Crew assembled." — so
        the one door the Qt app had for Instagram posted nothing, queued
        nothing, and said something that was not true about it. A selected row
        in the list wins; otherwise the newest finished file ships. Off the
        GUI thread, because Meta pulls the file from Dropbox and that is
        seconds, not milliseconds.
        """
        self.ctrl.reels_url = self.reels_url.text().strip()
        item = self.history.currentItem()
        pick = ""
        try:
            pick = str(item.data(QtCore.Qt.UserRole) or "") if item else ""
        except Exception:  # noqa: BLE001
            pick = ""
        if not pick.endswith(".mp4"):
            pick = ""
        threading.Thread(target=self._post_reel_work, args=(pick,),
                         daemon=True).start()

    def _post_reel_work(self, pick):
        try:
            video = pick
            if not video:
                files = list(self.ctrl.finished_videos() or [])
                video = str(files[0]) if files else ""
            if not video:
                self.ctrl.log_q.put("[Reels] nothing finished to post yet — "
                                    "make a video first.\n")
                return
            from reels_engine import auto_post
            self.ctrl.log_q.put(f"[Reels] posting {video}\n")
            # force: this thread only ever runs from a person pressing a named
            # reel, and the failure brake exists for the unattended night.
            out = auto_post(video, reels_url=self.ctrl.reels_url,
                            log=lambda m: self.ctrl.log_q.put(m + "\n"),
                            force=True)
            self.ctrl.log_q.put(f"[Reels] {out}\n")
            if str(out).startswith("queued:"):
                self.ctrl.log_q.put("[Reels] it waits in the Reels queue and "
                                    "ships itself once the link works.\n")
        except Exception as e:  # noqa: BLE001
            self.ctrl.log_q.put(f"[Reels] post-now failed: {e}\n")
        finally:
            self._busy_reel = ""
            # Posted, queued, refused or crashed, the waiting list changed, and
            # a list that keeps a button for a reel Instagram already took is a
            # button that ships the same film twice.
            self.reels_dirty.emit()

    _HELD_WHY = (
        ("not linked", "Instagram was not linked at the time"),
        ("failed to fetch", "Instagram could not pull the file from the link"),
        ("bad request", "Instagram refused the file"),
        ("400", "Instagram refused the file"),
        ("expired", "the link ran out before Instagram pulled it"),
    )

    def _held_why(self, reason) -> str:
        """Plain words for a stored failure, never the vendor's raw string."""
        low = str(reason or "").lower()
        for needle, say in self._HELD_WHY:
            if needle in low:
                return say
        return "Instagram did not take it"

    def _held_live_link(self, path):
        """The reel's public address if Instagram already took this file.

        A row in the waiting list that Instagram already took is not waiting, it
        is done, and a button that ships it again puts a duplicate on his profile
        that no one can un-post with a click.

        Measured 2026-12-18 this read only the .meta.json sidecar, one film had
        none, and the same reel went public twice. The answer now comes from the
        post record, which every successful publish writes and which needs no
        sidecar, falling back to the sidecar for films posted before it existed.
        """
        try:
            from reels_engine import reel_is_live
            return str(reel_is_live(path) or "")
        except Exception:  # noqa: BLE001
            return ""

    def _refresh_held(self):
        """List the Reels queue with a post button per row, and say why each waits."""
        clear_layout(self.held_lay)
        try:
            from reels_engine import read_queue, reel_age_days
            rows = list(read_queue() or [])
        except Exception:  # noqa: BLE001
            self.held_lay.addWidget(meta(
                "the waiting list could not be read, so nothing is shown here"))
            return
        if not rows:
            self.held_lay.addWidget(meta("nothing waiting on Instagram."))
            return
        wait = [e for e in rows
                if not self._held_live_link(str(e.get("video") or ""))]
        self.held_lay.addWidget(section_label(
            f"waiting on instagram ({len(wait)})"))
        try:
            from reels_engine import reels_pause_state
            _paused = reels_pause_state()[0]
        except Exception:  # noqa: BLE001
            _paused = False
        if _paused:
            self.held_lay.addWidget(meta(
                "the lane stopped itself after repeated refusals, so an "
                "unattended shift skips Reels — a reel you post from this list "
                "starts the lane again"))
        for e in rows:
            path = str(e.get("video") or "")
            title = str(e.get("title") or "").strip()
            if not title:
                title = "an older film with no saved title"
            try:
                age = max(0, int(reel_age_days(e)))
            except Exception:  # noqa: BLE001
                age = 0
            here = bool(path) and os.path.exists(path)
            live = self._held_live_link(path)
            roww = QtWidgets.QWidget(self.held_box)
            h = QtWidgets.QHBoxLayout(roww)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(T.S_8)
            lbl = _label(
                f"{title[:44]} · held {age} days · "
                + (f"already public: {live}" if live else
                   (("sending now, this turn · "
                     if path == getattr(self, "_busy_reel", "") else "")
                    + f"{'the file is on this laptop' if here else 'the file is gone'}"
                    f" · {self._held_why(e.get('reason'))}")),
                "RowHint", wrap=True)
            h.addWidget(lbl, 1)
            if live:
                self.held_lay.addWidget(roww)
                continue
            b = ghost_btn("posting…" if path == getattr(self, "_busy_reel",
                                "") else "post this one", icon="upload")
            # A press that is still in flight cannot be pressed again: the
            # worker posts one file per call, and a double click would ship the
            # same reel twice.
            b.setEnabled(bool(here and path.endswith(".mp4"))
                         and path != getattr(self, "_busy_reel", ""))
            b.clicked.connect(lambda _c=False, p=path: self._post_held(p))
            h.addWidget(b)
            self.held_lay.addWidget(roww)

    def _post_held(self, path):
        """Ship one held reel by hand. Same owner as "Post now", one row later.

        The flip to "posting…" happens before the thread starts, not after it
        finishes: measured 2026-12-18, a press that spent two minutes mirroring
        19 MB looked exactly like a press that did nothing, so he clicked away
        and the machine held the reel with a Dropbox timeout as its only record.
        """
        if getattr(self, "_busy_reel", ""):
            self.ctrl.log_q.put("[Reels] one reel is already being posted — "
                                "wait for it to answer.\n")
            return
        self._busy_reel = path
        self.ctrl.reels_url = self.reels_url.text().strip()
        self.ctrl.log_q.put(f"[Reels] posting held reel {path}\n")
        try:
            self._fill_held()
        except Exception:  # noqa: BLE001
            pass
        threading.Thread(target=self._post_reel_work, args=(path,),
                         daemon=True).start()


def _lane_said(state):
    """One lane's machine sentence, reworded so a person can read it.

    numbers_engine files a raw exception ("youtube lane failed: HttpError 403:
    ... The user hasn't given permission. Retry later") and the card pasted it
    whole. Measured 2026-12-18 that put an exception class name and a stitched
    sentence on the Growth page, and the honesty walk read the pasted period as
    flattened text. The cause stays, the dump goes.
    """
    _s = str(state or "").strip()
    _m = re.search(r"lane failed:\s*(.*)$", _s, re.I | re.S)
    if not _m:
        return _s.split(". ")[0].strip(" .,")
    _t = re.sub(r"^\s*\w*(Error|Exception|Timeout|Refused|Denied)\b[:,\s]*", "",
                _m.group(1)).strip(" .,")
    _t = re.split(r"\.\s+[A-Z]", _t)[0].strip(" .,")[:90]
    return "could not be read" + (f" -- {_t}" if _t else "")


class GrowPage(QtWidgets.QWidget):
    """Growth: what this channel has actually been feeding, and what is rising.

    Rebuilt 2026-12-16. The page used to be one empty findings box over half a
    window, and the only way to fill it was to start a scout. The machine has
    been writing two ledgers all along -- every order the director placed and
    every publish that went out -- so the growth story is already on disk and
    belongs on the page the moment it opens. The scout stays as the second
    thing this page can do, not the first.
    """

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        b_run = primary_btn("What's rising", icon="trending")
        b_run.clicked.connect(self._rising)
        b_refresh = quiet_btn("Refresh", icon="refresh")
        b_refresh.clicked.connect(self.refresh)
        page, body = page_shell("Grow", "Growth",
                                "The rotation this channel actually ran, and "
                                "what the demand scout says is moving now.",
                                [b_run, b_refresh])
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)
        sa, col = scroll_column()
        body.addWidget(sa, 1)
        r, rl = rail(300)
        body.addWidget(r, 0)

        tiles = QtWidgets.QGridLayout()
        tiles.setHorizontalSpacing(T.CARD_GAP)
        tiles.setVerticalSpacing(T.CARD_GAP)
        self.tiles = {}
        # One of something is one of something, not "1 DAYS". The label rides
        # with the value at fill time because the value changes every refresh.
        for i, (key, label, note, one) in enumerate((
                ("shipped", "Shipped", "published in the last 14 days",
                 "Shipped"),
                ("streak", "Days in a row", "at least one video out",
                 "Day in a row"),
                ("lanes", "Lanes fed", "lanes the director ordered from",
                 "Lane fed"),
                ("orders", "Orders", "picks the director made", "Order"))):
            t = StatTile("–", label, note)
            t.setWords(label, one)
            tiles.addWidget(t, 0, i)
            tiles.setColumnStretch(i, 1)
            self.tiles[key] = t
        col.addLayout(tiles)

        lc, lcl = card("Lane rotation", icon="trending")
        lcl.addWidget(subtitle("Lanes the director rotates over, most-fed "
                               "first. No bar means no order in these two "
                               "weeks; the date is when it last ran."))
        self.lane_lay = lcl
        col.addWidget(lc)

        dc, dcl = card("The last fourteen days", icon="clock")
        # Seven columns, two rows. A wrapping row put thirteen cells on one
        # line and the fourteenth alone under them, which reads as a broken
        # strip rather than a fortnight.
        self.day_row = QtWidgets.QGridLayout()
        self.day_row.setSpacing(T.S_4)
        for _c in range(7):
            self.day_row.setColumnStretch(_c, 1)
        dcl.addLayout(self.day_row)
        self.day_note = _label("", "RowHint", wrap=True)
        dcl.addWidget(self.day_note)
        col.addWidget(dc)

        tc, tcl = card("Titles that went out", icon="doc")
        tcl.addWidget(_label("newest first — the title maker writes these, so "
                             "a repeat here means the lane needs new rows",
                             "RowHint", wrap=True))
        self.title_lay = tcl
        col.addWidget(tc)

        # ---- the platforms' own numbers, per video and per day ---------
        # The board above counts what the machine DID (orders, publishes). This
        # card carries what the platforms SAY, which is a different claim on
        # different clocks: measured 2026-12-17, Studio showed 473 views in 48h,
        # the live per-video counters agreed at 447, and the reports API -- the
        # source every number on this app used to come from -- returned 42 views
        # for 7 days, no rows at all for the last two days, and
        # averageViewPercentage 0.0 on every row it did return. So the two
        # sources are shown side by side and never merged, and the stale one
        # says it is stale.
        self.nums_btn = quiet_btn("Fetch numbers", icon="refresh")
        self.nums_btn.clicked.connect(self._fetch_numbers)
        self.nums_badge = Badge("not read yet", "neutral")
        vc, vcl = card("Numbers as they are", icon="trending",
                       badge=self.nums_badge, actions=(self.nums_btn,))
        vcl.addWidget(subtitle("YouTube: the counter on the video itself, then "
                              "the day-by-day report beside it. Instagram: the "
                              "reel's own numbers. Nothing is estimated -- an "
                              "empty cell means the platform gave no number."))
        self.yt_table = QtWidgets.QTableWidget(0, 0)
        self.ig_table = QtWidgets.QTableWidget(0, 0)
        for _tb, _cap in ((self.yt_table, "YouTube"),
                          (self.ig_table, "Instagram")):
            _tb.setObjectName("NumTable")
            _tb.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            _tb.setSelectionMode(
                QtWidgets.QAbstractItemView.NoSelection)
            _tb.verticalHeader().setVisible(False)
            _tb.verticalHeader().setDefaultSectionSize(30)
            # Never sideways. The page law is that the owner sees the whole
            # table at his laptop width; a column that needs a bar is a column
            # he has to hunt for. Long values are shortened and the vendor's
            # exact words go in the tooltip instead.
            _tb.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            _tb.setMinimumHeight(212)
            vcl.addWidget(_label(_cap, "RowLabel", wrap=False))
            vcl.addWidget(_tb)
        self.nums_note = _label("", "RowHint", wrap=True)
        vcl.addWidget(self.nums_note)
        col.addWidget(vc)

        self.found = Badge("not run yet", "neutral")
        c2, c2l = card("Findings", badge=self.found, icon="bulb")
        self.box = QtWidgets.QPlainTextEdit()
        self.box.setReadOnly(True)
        self.box.setProperty("mono", "true")
        self.box.setPlaceholderText("Nothing scouted yet. Press What's rising "
                                   "and the findings land here, one per line.")
        self.box.setMinimumHeight(190)
        c2l.addWidget(self.box)
        col.addWidget(c2)
        col.addStretch(1)

        # The rail used to carry two paragraphs arguing with the owner about
        # strategy. A product states what it read instead, in numbers, and lets
        # the board above do the arguing.
        nc, ncl = card("What this reads", icon="doc")
        kv_rows(ncl, self._source_rows(), key_width=64)
        self.niche_line = _label("", "RowLabel", wrap=True)
        ncl.addWidget(self.niche_line)
        rl.addWidget(nc)
        rl.addStretch(1)
        self.ctrl.log.connect(self._on_log)
        self.ctrl.numbers.connect(self._numbers_landed)
        self.refresh()

    def _source_rows(self):
        """The two ledgers behind the board, counted off the disk.

        The card used to explain that it reads local files. It says which ones,
        how many rows each holds and how big they are now -- the numbers that
        tell him whether the board he is looking at is alive or a fossil.
        """
        import json as _js
        out = []
        for label, fname in (("orders", ".director_log.jsonl"),
                             ("published", ".uploads.json")):
            p = C.OUTPUT_DIR / fname
            n = None
            try:
                if fname.endswith(".jsonl"):
                    n = len([x for x in
                             p.read_text(encoding="utf-8", errors="replace")
                             .splitlines() if x.strip()])
                else:
                    _rows = _js.loads(p.read_text(encoding="utf-8"))
                    n = len(_rows) if isinstance(_rows, list) else 0
            except Exception:  # noqa: BLE001
                n = None
            out.append((label,
                        "no file yet" if n is None else
                        f"{n} rows, {_file_size(str(p))}"))
        return out

    # ---- the numbers cards --------------------------------------------
    def _fetch_numbers(self):
        """The button. The work runs on the controller's thread and the answer
        comes back through `Controller.numbers`: a network call on the GUI
        thread freezes the page, and a widget touched from the worker crashes it.
        """
        self.nums_btn.setEnabled(False)
        self.nums_badge.set("warn", "reading...")
        self.nums_note.setText("Asking YouTube for its newest videos and "
                               "Instagram for every reel that carries a media "
                               "id. A few seconds.")
        self.ctrl.fetch_numbers(7)

    def _numbers_landed(self, snap):
        self.nums_btn.setEnabled(True)
        self._fill_numbers(snap or {})

    def _grid(self, table, cols, data, stretch_first=True):
        """Fill one read-only table. `data` is a list of cell lists.

        An empty cell draws as a dash, never a zero: "the platform gave no
        number" and "the number is 0" are different facts, and the outcomes
        ledger has been writing zeros for missing data for a month.

        A cell may be `(shown, whole)`: the table gets the short form so the
        page keeps its width, and the full text -- the title, or Google's own
        sentence -- survives on the tooltip.
        """
        table.setColumnCount(len(cols))
        table.setRowCount(len(data))
        table.setHorizontalHeaderLabels(cols)
        hh = table.horizontalHeader()
        hh.setMinimumSectionSize(46)
        hh.setSectionResizeMode(QtWidgets.QHeaderView.ResizeToContents)
        if stretch_first and cols:
            hh.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for i, row in enumerate(data):
            for j, val in enumerate(row):
                tip = ""
                if isinstance(val, (tuple, list)) and len(val) == 2:
                    val, tip = val
                it = QtWidgets.QTableWidgetItem(
                    "" if val is None else str(val))
                if tip:
                    it.setToolTip(str(tip))
                if j:
                    it.setTextAlignment(QtCore.Qt.AlignCenter)
                table.setItem(i, j, it)
        table.setVisible(bool(data))

    def _fill_numbers(self, snap):
        snap = snap or {}
        y = snap.get("youtube") or {}
        g = snap.get("instagram") or {}
        yrows = y.get("rows") or []
        dates = sorted({str(d.get("date")) for r in yrows
                        for d in (r.get("days") or []) if d.get("date")})[-7:]
        cols = ["Video", "Live"] + [d[5:] for d in dates] + ["Day report"]
        data = []

        def _short(state):
            """The column holds a token; the tooltip holds Google's sentence."""
            s = str(state or "")
            low = s.lower()
            if low.startswith("no day rows"):
                return "no rows yet"
            if "refused" in low:
                return "refused"
            return s if len(s) <= 14 else s[:13] + "..."

        for r in yrows:
            by = {str(d.get("date")): d.get("views")
                  for d in (r.get("days") or [])}
            ttl = str(r.get("title") or "")
            _priv = str(r.get("privacy") or "").strip().lower()
            shown = ttl[:44]
            if _priv and _priv != "public":
                # A private film is not a film nobody watched. Without this the
                # row reads as a flop while it never went out at all -- measured
                # 2026-12-17, two of the three zero-view uploads were private.
                shown = "%s  (%s)" % (shown, _priv)
            _rs = r.get("report_state") or ""
            data.append([(shown, ttl), (r.get("live") or {}).get("views")]
                        + [by.get(d) for d in dates]
                        + [(_short(_rs), _rs)])
        self._grid(self.yt_table, cols, data)

        icols = ["Reel", "Views", "Reach", "Likes", "Comments", "Shares",
                 "Saved", "Posted", "Reading"]
        idata = []
        for r in (g.get("rows") or []):
            lf = r.get("lifetime") or {}
            _ttl = str(r.get("title") or r.get("file") or "")
            _pst = str(r.get("posted") or "")
            _rd = "ok" if lf else (r.get("state") or "no numbers")
            idata.append([(_ttl[:44], _ttl),
                          lf.get("views"), lf.get("reach"), lf.get("likes"),
                          lf.get("comments"), lf.get("shares"), lf.get("saved"),
                          (_pst[5:10] + " " + _pst[11:16] if len(_pst) >= 16
                           else _pst, _pst),
                          (_short(_rd), _rd)])
        self._grid(self.ig_table, icols, idata)

        if not snap:
            self.nums_badge.set("neutral", "not read yet")
            self.nums_note.setText("Nothing fetched yet — press Fetch numbers "
                                   "and both platforms answer for themselves")
            return
        self.nums_badge.set("ok" if (yrows or idata) else "warn",
                            "%d YT / %d IG" % (len(yrows), len(idata)))
        _age = snap.get("_age")
        try:
            _ago = ("%d min ago" % int(_age / 60) if 0 <= float(_age) < 7200
                    else "%.1f h ago" % (float(_age) / 3600))
        except Exception:  # noqa: BLE001
            _ago = "age unknown"
        bits = ["read %s (%s)" % (snap.get("as_of", "?"), _ago)]
        if y.get("state"):
            bits.append("YouTube numbers: " + _lane_said(y["state"]))
        bits.append("Live is the counter on the video itself, current within "
                    "minutes. The day columns are Google's report, which lands "
                    "24-48h late -- an empty row there is the lag, not a film "
                    "nobody watched")
        if g.get("state"):
            bits.append("Instagram numbers: " + _lane_said(g["state"]))
        ad = g.get("account_days") or []
        if ad:
            bits.append("Instagram account per day: " + ", ".join(
                "%s %s=%s" % (str(d.get("date", ""))[5:], d.get("metric"),
                              d.get("value")) for d in ad[-6:]))
        elif g.get("account_state"):
            bits.append("Instagram account days: " + str(g["account_state"]))
        bits.append("Meta gives per-day numbers for the account only, never for "
                    "one reel")
        # " · ", not ". ": stitching sentences with a full stop put a capital
        # straight after a period mid-label ("...nobody watched. Instagram
        # numbers:"), which is the exact shape the honesty walk reads as flattened
        # text, and it turned one card into a paragraph. Same separator the reel
        # rows already use.
        self.nums_note.setText(" · ".join(bits))

    # ---- the board ----------------------------------------------------
    def refresh(self):
        try:
            board = self.ctrl.rotation_board(14)
        except Exception:  # noqa: BLE001
            board = {}
        self.tiles["shipped"].set(board.get("shipped", 0))
        self.tiles["streak"].set(board.get("streak", 0))
        fed = [e for e in board.get("lanes", []) if e.get("orders")]
        self.tiles["lanes"].set(len(fed))
        self.tiles["orders"].set(board.get("orders", 0))
        self._fill_lanes(board)
        self._fill_days(board)
        self._fill_titles(board)
        # A file read, never a network call: the page has to paint on open. The
        # snapshot is kept fresh by the 22:00 outcomes pass, which is already on
        # the network; this card's button is for when he wants it now.
        try:
            _nd = self.ctrl.platform_numbers() or {}
            _snap = _nd.get("snapshot") or {}
            _snap["_age"] = _nd.get("age")
            self._fill_numbers(_snap)
        except Exception:  # noqa: BLE001
            self._fill_numbers({})
        try:
            self.niche_line.setText(
                "Scout lane: " + (self.studio.create_page._lane_choice()
                                  or "today's rotation"))
        except Exception:  # noqa: BLE001
            pass

    def _fill_lanes(self, board):
        lay = self.lane_lay
        clear_layout(lay, 1)
        lanes = board.get("lanes") or []
        if not lanes:
            lay.addWidget(_label("The director has placed no orders yet, so "
                                 "there is no rotation to show.", "CardHint",
                                 wrap=True))
            return
        top = max(int(e.get("orders") or 0) for e in lanes) or 1
        for e in lanes[:12]:
            roww = _wrap()
            h = QtWidgets.QHBoxLayout(roww)
            h.setContentsMargins(0, 1, 0, 1)
            h.setSpacing(T.S_12)
            nm = _label(e["lane"], "RowLabel")
            nm.setMinimumWidth(104)
            track = QtWidgets.QFrame()
            track.setObjectName("Track")
            track.setFixedHeight(8)
            tl = QtWidgets.QHBoxLayout(track)
            tl.setContentsMargins(0, 0, 0, 0)
            # Parented at construction on purpose. A parentless widget that is
            # made visible before addWidget() IS a window, and that is what
            # flashed a blank box per lane on boot (measured 2026-12-18: seven
            # 654x518 frames appearing ~1s before the main window).
            fill = QtWidgets.QFrame(track)
            fill.setObjectName("Fill")
            n = int(e.get("orders") or 0)
            fill.setProperty("low", "true" if n == 0 else "false")
            # A lane nobody picked has to look empty. A 2px dot in a groove is
            # read as "a little", which is a claim the ledger does not make.
            fill.setVisible(n > 0)
            fill.setFixedWidth(max(2, int(160 * n / top)) if n else 0)
            tl.addWidget(fill)
            tl.addStretch(1)
            cnt = _label(f"{n}", "Meta")
            cnt.setMinimumWidth(24)
            last = e.get("last") or ""
            when = ("never" if not last else
                    f"{e['age']}d ago" if e.get("age") is not None else last)
            wl = _label(when, "Meta")
            wl.setMinimumWidth(58)
            wl.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            h.addWidget(nm)
            h.addWidget(track, 1)
            h.addWidget(cnt)
            h.addWidget(wl)
            lay.addWidget(roww)

    def _fill_days(self, board):
        lay = self.day_row
        clear_layout(lay)
        days = board.get("per_day") or []
        if not days:
            lay.addWidget(_label("no days recorded", "CardHint"), 0, 0, 1, 7)
            return
        for i, d in enumerate(days):
            # A dark number is the day; a green number is what went out on it.
            # Fourteen blank tiles read as a broken strip, and the date was
            # only ever in the tooltip -- which nobody tooltips.
            _out = d.get("shipped") or 0
            cell = _label(str(_out) if _out else str(
                str(d.get("date") or "")[-2:]).lstrip("0"), "Day")
            cell.setMinimumHeight(30)
            cell.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                               QtWidgets.QSizePolicy.Fixed)
            cell.setAlignment(QtCore.Qt.AlignCenter)
            cell.setProperty("hit", "true" if d.get("shipped") else "false")
            _repolish(cell)
            cell.setToolTip(f"{d['date']} — {d.get('shipped') or 0} shipped, "
                            f"{d.get('orders') or 0} ordered")
            lay.addWidget(cell, i // 7, i % 7)
        shipped = sum(1 for d in days if d.get("shipped"))
        self.day_note.setText(
            f"{shipped} of {len(days)} days had a video out. A green number is "
            f"videos shipped that day; a pale number is the day itself, with "
            f"nothing out. The cells run {days[0]['date']} to "
            f"{days[-1]['date']}, seven to a row, oldest top left.")

    def _fill_titles(self, board):
        lay = self.title_lay
        clear_layout(lay, 1)
        titles = board.get("titles") or []
        if not titles:
            lay.addWidget(_label("nothing published from this machine yet.",
                                 "CardHint", wrap=True))
            return
        for t in titles:
            roww = _wrap()
            h = QtWidgets.QHBoxLayout(roww)
            h.setContentsMargins(0, 1, 0, 1)
            h.setSpacing(T.S_12)
            when = _label(t["date"][5:].replace("-", "/"), "Meta")
            when.setFixedWidth(46)
            lab = _label(t["title"][:82] + ("…" if len(t["title"]) > 82 else ""),
                         "RowLabel", wrap=True)
            lab.setToolTip(t["title"])
            h.addWidget(when)
            h.addWidget(lab, 1)
            if t.get("id"):
                b = link_btn("watch")
                b.clicked.connect(lambda _c, v=t["id"]: self._watch(v))
                h.addWidget(b, 0, QtCore.Qt.AlignRight)
            lay.addWidget(roww)

    def _watch(self, vid):
        from proc import open_url
        ok, why = open_url(f"https://youtu.be/{vid}")
        if not ok:
            self.studio.set_status_text(f"Could not open the video: {why}")

    # ---- the scout ----------------------------------------------------
    def _rising(self):
        self.found.set("live", "scouting")
        self.box.appendPlainText("Scouting rising topics...")
        try:
            lane = self.studio.create_page._lane_choice()
            self.niche_line.setText("Scout lane: " + lane)
        except Exception:  # noqa: BLE001
            lane = ""
        self.ctrl.growth_rising(lane)

    def _on_log(self, line):
        if "SCOUTED" in line or line.startswith("- "):
            self.box.appendPlainText(line.rstrip())
            self.found.set("ok", "found")


class CrewPage(QtWidgets.QWidget):
    """Autopilot: start the shift, watch it run, keep the record.

    Rebuilt 2026-12-16, the night of the owner's interface audit
    ("OUR INTERFACE IS ABSOLUTE GARBAGE"). This page was the worst of the set:
    three buttons all captioned "Run", none of them able to start the one job
    the machine does unattended, a log that stayed empty until an agent was
    poked, and half the window left blank. The spine is `launcher.py
    --ship-one` -- the same command Task Scheduler and the phone console run --
    so the page that claims to own autopilot had better be able to start it,
    stream it, and show what the last shifts decided.
    """

    SPINE = (("Scout", "every lane, what is actually moving"),
             ("Shelf", "rows that survive the fit doors"),
             ("Director", "picks the lane and the topic"),
             ("Ship", "script, voice, clips, render, gate"),
             ("Publish", "upload, record, cut the vertical copy"))

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        self.btn_shift = primary_btn("Run today's shift", icon="bolt")
        self.btn_shift.clicked.connect(self._ship)
        self.btn_stop = ghost_btn("Stop it", icon="close")
        self.btn_stop.clicked.connect(self._stop)
        self.btn_stop.setEnabled(False)
        b_refresh = quiet_btn("Refresh", icon="refresh")
        b_refresh.clicked.connect(self.refresh)
        page, body = page_shell(
            "Crew", "Autopilot",
            "One shift, start to published, with no topic chosen by hand.",
            [self.btn_shift, self.btn_stop, b_refresh])
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)
        sa, col = scroll_column()
        body.addWidget(sa, 1)
        r, rl = rail(300)
        body.addWidget(r, 0)

        # ---- the shift stream, which is never allowed to be empty ----
        self.stream_badge = Badge("idle", "neutral")
        sc, scl = card("Shift stream", badge=self.stream_badge, icon="cpu")
        self.box = QtWidgets.QPlainTextEdit()
        self.box.setReadOnly(True)
        self.box.setProperty("mono", "true")
        self.box.setMinimumHeight(280)
        self.box.setLineWrapMode(QtWidgets.QPlainTextEdit.WidgetWidth)
        scl.addWidget(self.box)
        srow = flow_row(scl, T.S_8)
        b_load = quiet_btn("Load the whole shift file", icon="folder")
        b_load.clicked.connect(self._load_log)
        srow.addWidget(b_load)
        self.line_count = _label("", "RowHint")
        srow.addWidget(self.line_count)
        col.addWidget(sc)

        # ---- the record ----
        self.shift_badge = Badge("0 shifts", "neutral")
        rc, rcl = card("Recent shifts", badge=self.shift_badge, icon="trending")
        rcl.addWidget(subtitle("Every unattended run this machine recorded, "
                               "newest first. A shift that published carries "
                               "the link to what went public."))
        divider(rcl)
        self.shifts_lay = rcl
        col.addWidget(rc)

        # ---- the spine, spelled out ----
        pc, pcl = card("What one shift does", icon="sparkle")
        for i, (name, what) in enumerate(self.SPINE, 1):
            line = _wrap()
            h = QtWidgets.QHBoxLayout(line)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(T.S_12)
            num = _label(str(i), "KvKey")
            num.setFixedWidth(14)
            txt = QtWidgets.QVBoxLayout()
            txt.setSpacing(0)
            txt.addWidget(_label(name, "RowLabel"))
            txt.addWidget(_label(what, "RowHint", wrap=True))
            h.addWidget(num)
            h.addLayout(txt, 1)
            pcl.addWidget(line)
        divider(pcl)
        pcl.addWidget(_label("Nothing on this page asks you for a topic, a "
                             "voice or a niche. If it did, it would not be "
                             "autopilot.", "CardHint", wrap=True))
        col.addWidget(pc)
        col.addStretch(1)

        # ---- rail: the machine, the order, the agents ----
        mc, mcl = card("The machine", badge=Badge("", "neutral"), icon="crew")
        self.machine_badge = mc.findChild(Badge)
        self.kv = {}
        for key, label in (("lock", "This machine"), ("ready", "Waiting to ship"),
                           ("uploaded", "Recorded uploads"),
                           ("shifts", "Last shift"), ("shelf", "Shelf")):
            k = _label(label, "KvKey")
            v = _label("–", "KvVal", wrap=True)
            mcl.addWidget(k)
            mcl.addWidget(v)
            self.kv[key] = v
        divider(mcl)
        self.kv_note = _label("", "RowHint", wrap=True)
        mcl.addWidget(self.kv_note)
        rl.addWidget(mc)

        oc, ocl = card("Today's order", badge=Badge("", "neutral"), icon="bulb")
        self.order_badge = oc.findChild(Badge)
        self.order_lane = _label("", "RowLabel")
        self.order_topic = _label("", "CardHint", wrap=True)
        self.order_why = _label("", "Meta", wrap=True)
        ocl.addWidget(self.order_lane)
        ocl.addWidget(self.order_topic)
        ocl.addWidget(self.order_why)
        b_make = link_btn("Open it on Make")
        b_make.clicked.connect(lambda: studio._go(0, "Make"))
        ocl.addWidget(b_make, 0, QtCore.Qt.AlignLeft)
        rl.addWidget(oc)

        cc, ccl = card("Agent commands", icon="doc")
        ccl.addWidget(_label("These talk to the ledgers the phone console "
                             "shows. Their output lands in the shift stream.",
                             "RowHint", wrap=True))
        for label, kind, hint in (
                ("Dispatch the workday", "workday", "jobs to every agent"),
                ("Convene the table", "table", "the agents rule on what is next"),
                ("Score the day", "kpi", "shipped, struck, what it cost")):
            b = ghost_btn(label, icon="play")
            b.clicked.connect(lambda _c, k=kind: self.ctrl.crew_action(k))
            ccl.addWidget(b)
            ccl.addWidget(_label(hint, "RowHint", wrap=True))
        rl.addWidget(cc)

        # ---- what actually broke, apart from what merely happened ----
        fc, fcl = card("What went wrong", badge=Badge("", "neutral"),
                       icon="warn")
        self.fault_badge = fc.findChild(Badge)
        fcl.addWidget(_label("The failure ledger used to answer this question "
                             "with 2,000 rows of weather: caption writes, "
                             "quiet hours and crew-table stamps, all filed as if "
                             "they were failures. These are the faults only, "
                             "newest shape first.", "RowHint", wrap=True))
        divider(fcl)
        self.fault_lay = QtWidgets.QVBoxLayout()
        self.fault_lay.setSpacing(T.S_8)
        fcl.addLayout(self.fault_lay)
        frow = flow_row(fcl, T.S_8)
        b_faults = ghost_btn("Read them again", icon="refresh")
        b_faults.clicked.connect(self.refresh)
        frow.addWidget(b_faults)
        self.fault_note = _label("", "Meta", wrap=True)
        fcl.addWidget(self.fault_note)
        rl.addWidget(fc)
        rl.addStretch(1)

        self.ctrl.crew.connect(self._line)
        self.ctrl.status.connect(lambda t: self.studio.set_status_text(t))
        self._seen = 0
        self.refresh()

    # ---- refresh ------------------------------------------------------
    def refresh(self):
        self._fill_machine()
        self._fill_order()
        self._fill_shifts()
        self._fill_faults()
        text = self.box.toPlainText()
        if text.strip() and not text.startswith("No shift has written"):
            # Live lines from a running shift: reloading the file would stamp
            # over what the owner is watching.
            self._set_stream_state()
            return
        tail = []
        try:
            tail = self.ctrl.shift_tail(120)
        except Exception:  # noqa: BLE001
            tail = []
        tail = [t for t in (plain_log(x) for x in tail) if t]
        if tail:
            self.box.setPlainText("\n".join(tail))
            self._seen = len(tail)
            self.line_count.setText(f"{len(tail)} lines from the last shift")
            self._to_bottom()
        else:
            self.box.setPlainText(
                "No shift has written to this window yet.\n"
                "Press \"Run today's shift\" and the picker's own lines appear "
                "here: the lane it landed on, the topic it chose, the doors it "
                "passed and the ones that stopped it.\n"
                "The runs before this app existed are still in Recent shifts.")
        self._set_stream_state()

    def _fill_faults(self):
        """Name the faults, and say plainly when the window holds none.

        A card that reads "all clear" because a suite diverted the ledger, or
        because nothing shipped today, would be the same liar in a cleaner
        coat -- so an empty window is reported as no ship in it, not as health.
        """
        while self.fault_lay.count():
            _it = self.fault_lay.takeAt(0)
            _w = _it.widget() if _it is not None else None
            if _w is not None:
                # `takeAt` un-parents the row but `deleteLater` only lands when
                # the loop next idles, so the old rows are hidden here: a card
                # that repaints must never show yesterday's fault beside
                # today's while that wait runs.
                _w.hide()
                _w.deleteLater()
        try:
            _s = C.fault_stats(24.0)
        except Exception:  # noqa: BLE001
            _s = {}
        _by = _s.get("by") or []
        self.fault_badge.set("warn" if _by else "neutral",
                             f"{_s.get('in_window', 0)} in 24h")
        for _v in (_by[:4] or [None]):
            _line = _wrap()
            _lay = QtWidgets.QVBoxLayout(_line)
            _lay.setContentsMargins(0, 0, 0, 0)
            _lay.setSpacing(0)
            if _v is None:
                _lay.addWidget(_label(
                    "No fault in the last 24 hours -- which also means no ship "
                    "in it. Press \"Run today's shift\" to find out which of "
                    "the two this is.", "RowHint", wrap=True))
            else:
                _lay.addWidget(_label(f"{_v['n']}x {_v['provider']}",
                                      "RowLabel"))
                _lay.addWidget(_label(str(_v.get("error", ""))[:110],
                                      "RowHint", wrap=True))
                if _v.get("fix"):
                    _lay.addWidget(_label("do this: " + str(_v["fix"])[:90],
                                          "Meta", wrap=True))
            self.fault_lay.addWidget(_line)
        _ns = _s.get("note_shapes") or []
        self.fault_note.setText(
            (f"{_s.get('notes', 0)} notes filed apart (not failures): "
             + ", ".join(f"{_v['n']}x {_v['provider']}" for _v in _ns[:3]))
            if _ns else f"{_s.get('faults', 0)} faults on file")

    def _fill_machine(self):
        try:
            ready, uploaded, queued, on_disk = C.machine_counts()
        except Exception:  # noqa: BLE001
            ready = uploaded = queued = on_disk = 0
        shifts = []
        try:
            shifts = self.ctrl.shift_history(1)
        except Exception:  # noqa: BLE001
            shifts = []
        lock = None
        try:
            lock = self.ctrl.shift_lock_age()
        except Exception:  # noqa: BLE001
            lock = None
        busy = self.ctrl.shift_running() or lock is not None
        self.machine_badge.set("live" if busy else "ok",
                               "busy" if busy else "free")
        self.kv["lock"].setText(
            f"busy {int(lock // 60)}m{int(lock % 60)}s into a run"
            if lock is not None else "idle, ready for a shift")
        # None from machine_counts() means the shelf could not be read. Zero is
        # a claim about the shelf and the word None is a leak, so the row says
        # what happened instead.
        self.kv["ready"].setText(
            f"{ready} rendered, {queued} queued"
            if ready is not None and queued is not None
            else "shelf not read yet")
        self.kv["uploaded"].setText(_disp(uploaded))
        self.kv["shifts"].setText(
            f"{shifts[0]['verdict']} at {shifts[0]['at'][11:16]}" if shifts
            else "none recorded")
        plan = {}
        try:
            plan = self.ctrl.today_plan()
        except Exception:  # noqa: BLE001
            plan = {}
        self.kv["shelf"].setText(f"{plan.get('rows') or 0} rows across "
                                 f"{plan.get('lanes') or 0} lanes")
        self.kv_note.setText(
            "The ship button is refused while a render holds the run lock, so a "
            "second shift can never fight the first one for the same files."
            if lock is not None else
            f"{on_disk} finished files on disk. A shift starts its own render "
            f"and publishes at the end of it.")

    def _fill_order(self):
        try:
            plan = self.ctrl.today_plan()
        except Exception:  # noqa: BLE001
            plan = {}
        kind = plan.get("kind") or "empty"
        why = plan.get("why") or ""
        say, held = plain_pick(why, limit=4)
        if held:
            # The director said "never ship" about this row. A card that still
            # reads "ordered today" would be the machine lying on the record.
            self.order_badge.set("warn", "held")
            self.order_lane.setText(
                f"{plan.get('lane') or 'no lane yet'} — picked, held back")
        else:
            self.order_badge.set(
                "ok" if kind == "order" else "neutral",
                {"order": "ordered today", "shelf": "top of the shelf",
                 "empty": "nothing yet"}.get(kind, kind))
            self.order_lane.setText(
                f"{plan.get('lane') or 'no lane yet'} — "
                + {"order": "ordered today", "shelf": "top of the shelf",
                   "empty": "nothing on disk"}.get(kind, kind))
        self.order_topic.setText(plan.get("topic") or
                                 "The first press scouts, then decides.")
        if held:
            self.order_why.setText("held: " + "; ".join(held) +
                                   (f". Demand: {say}" if say else ""))
        else:
            self.order_why.setText(say or "no reason recorded")
        self.order_why.setToolTip(why)

    def _fill_shifts(self):
        lay = self.shifts_lay
        clear_layout(lay, 2)
        try:
            shifts = self.ctrl.shift_history(10)
        except Exception:  # noqa: BLE001
            shifts = []
        pub = sum(1 for s in shifts if s["public"])
        self.shift_badge.set("ok" if pub else "neutral",
                             f"{len(shifts)} shifts")
        if not shifts:
            lay.addWidget(_label("No shift has written its verdict yet.",
                                 "CardHint", wrap=True))
            return
        # The ledger holds the title that actually shipped. Showing the topic
        # of a public row instead says "the machine published this sentence",
        # when the machine published something else entirely -- and the topic
        # is the scraped one, emoji and all.
        try:
            import json as _jsL
            _rowsL = _jsL.loads((C.OUTPUT_DIR / ".uploads.json").read_text(
                encoding="utf-8"))
            _by_id = {str(_r.get("id")): str(_r.get("title") or "")
                      for _r in _rowsL if isinstance(_r, dict)}
        except Exception:  # noqa: BLE001
            _by_id = {}
        for rec in shifts:
            line = _wrap()
            h = QtWidgets.QHBoxLayout(line)
            h.setContentsMargins(0, 2, 0, 0)
            h.setSpacing(T.S_8)
            when = _label(rec["at"][5:10].replace("-", "/") + " "
                          + rec["at"][11:16], "Meta")
            when.setFixedWidth(64)
            bd = Badge("public" if rec["public"] else
                       (rec["verdict"] or "no verdict"),
                       "ok" if rec["public"] else
                       "warn" if rec["verdict"] == "fix" else
                       "bad" if rec["verdict"] == "failed" else "neutral")
            bd.setFixedWidth(64)
            _ship = _by_id.get(str(rec.get("video_id") or ""), "")
            _name = _shown(_ship or rec["topic"])
            topic = _label(_name[:74] + ("…" if len(_name) > 74 else "")
                           or "topic not recorded", "RowLabel", wrap=True)
            topic.setToolTip(_ship or rec["topic"])
            h.addWidget(when)
            h.addWidget(bd)
            h.addWidget(topic, 1)
            if rec["public"] and rec["video_id"]:
                b = link_btn("watch")
                b.clicked.connect(lambda _c, v=rec["video_id"]: self._watch(v))
                h.addWidget(b, 0, QtCore.Qt.AlignRight)
            lay.addWidget(line)

    def _watch(self, vid):
        from proc import open_url
        ok, why = open_url(f"https://youtu.be/{vid}")
        if not ok:
            self._line(f"[Crew] could not open the video: {why}")

    # ---- actions ------------------------------------------------------
    def _ship(self):
        self.stream_badge.set("live", "starting")
        try:
            started = bool(self.ctrl.run_shift())
        except Exception as e:  # noqa: BLE001
            self._line(f"[Crew] the shift could not start: {e}")
            started = False
        if not started:
            self._set_stream_state()
        self.refresh()

    def _stop(self):
        try:
            self.ctrl.stop_shift()
        except Exception as e:  # noqa: BLE001
            self._line(f"[Crew] could not stop it: {e}")
        self._set_stream_state()

    def _to_bottom(self):
        # A factory floor shows the newest thing that happened, not the oldest.
        bar = self.box.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _line(self, text):
        said = plain_log(text)
        if not said:
            return
        if self.box.toPlainText().startswith("No shift has written"):
            self.box.clear()
        self.box.appendPlainText(said)
        self._seen += 1
        self.line_count.setText(f"{self._seen} lines this session")
        self._to_bottom()
        self._set_stream_state()

    def _set_stream_state(self):
        busy = False
        try:
            busy = bool(self.ctrl.shift_running())
        except Exception:  # noqa: BLE001
            busy = False
        lock = None
        try:
            lock = self.ctrl.shift_lock_age()
        except Exception:  # noqa: BLE001
            lock = None
        self.btn_stop.setEnabled(busy)
        self.btn_shift.setEnabled(not busy and lock is None)
        if busy:
            self.stream_badge.set("live", "running now")
        elif lock is not None:
            self.stream_badge.set("warn", "machine busy")
        else:
            self.stream_badge.set("neutral", "idle")

    def _load_log(self):
        try:
            tail = self.ctrl.shift_tail(400)
        except Exception:  # noqa: BLE001
            tail = []
        if tail:
            # Deliberately the machine's own words, not the re-worded stream:
            # this is the button the owner presses when he needs the exact line.
            self.box.setPlainText(
                "-- the shift file, exactly as written --\n"
                + "\n".join(str(t).rstrip() for t in tail if str(t).strip()))
            self.line_count.setText(
                f"{len([t for t in tail if str(t).strip()])} raw lines from "
                f"the file")
            self._to_bottom()
        else:
            self._line("[Crew] the shift file is empty on this machine.")


# ------------------------------------------------------ settings facts
# Every string on the settings pages is read from this install at build time.
# The alternative -- prose written from memory of how the pipeline works -- is
# how the interface ended up describing a machine that was already different.
# None means "this build does not say", and the row is dropped rather than
# guessed at.

_KEY_LABELS = (
    ("GEMINI_API_KEY", "Gemini (writing)"),
    ("GROQ_API_KEY", "Groq (second brain)"),
    ("ELEVENLABS_API_KEY", "ElevenLabs (voice)"),
    ("PEXELS_API_KEY", "Pexels (footage)"),
    ("PIXABAY_API_KEY", "Pixabay (footage)"),
    ("HF_TOKEN", "HuggingFace (local voice)"),
    ("IG_USER_ID", "Instagram id"),
    ("IG_ACCESS_TOKEN", "Instagram token"),
)


def _first_run():
    try:
        import first_run
        return first_run
    except Exception:  # noqa: BLE001 - a settings page must never crash
        return None


def _key_state(name):
    """('ok'|'bad'|'warn', words) for one env key, read not called.

    A value that still holds the shipped placeholder text is reported as a
    placeholder, not as a key: the wizard's own rule, so the settings page and
    the wizard never disagree about the same .env line.
    """
    fr = _first_run()
    if fr is None:
        return ("warn", "unreadable")
    try:
        raw = fr._env_raw(name)
        if not raw:
            return ("bad", "not entered")
        return ("ok", "entered") if fr._env(name) else ("warn", "placeholder")
    except Exception:  # noqa: BLE001
        return ("warn", "unreadable")


def _read_attr(mod, name, default=None):
    try:
        m = __import__(mod)
        v = getattr(m, name, default)
        return v if v else default
    except Exception:  # noqa: BLE001
        return default


def _ladder(models):
    seq = [str(m) for m in (models or ()) if str(m).strip()]
    return " then ".join(seq) if seq else ""


UNKNOWN = "not readable in this build"


def _ai_rows():
    """(label, value) for who writes what, straight out of the modules.

    A row is never dropped when its source cannot answer: a settings page that
    quietly omits the second brain reads as a machine that has none.
    """
    rows = [("Drafts", _ladder(_read_attr("script_ai", "MODELS", ()))
             or UNKNOWN)]
    groq = ""
    try:
        import script_ai as _sa
        groq = _ladder(_sa.groq_rungs())
    except Exception:  # noqa: BLE001
        groq = ""
    rows.append(("Second brain", groq or UNKNOWN))
    n = _read_attr("script_ai", "CRITIC_CALLS_PER_RUN")
    rows.append(("Critic", f"Groq, {n} calls a run" if n else UNKNOWN))
    return rows


def _voice_row(ctrl):
    try:
        n = len(ctrl.load_voices() or [])
    except Exception:  # noqa: BLE001
        return UNKNOWN
    return (f"{n} voice{'s' if n != 1 else ''} in the picker" if n
            else "no voice engine answers")


def _file_size(path):
    try:
        n = os.path.getsize(path)
    except OSError:
        return "not here"
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{max(1, n // 1024)} KB"
    return f"{n / (1024 * 1024):.1f} MB"


def _state_files():
    """(what it is, where it lives) for every file holding owner state.

    The sign-in row reads the live path from upload_engine rather than naming
    ``<folder>/token.json``: measured 2026-12-17, that file has not existed in the
    app folder since the grant moved to one shared per-machine folder, so the
    screen pointed at an empty path and read as "my YouTube login is gone".
    """
    fr = _first_run()
    env = str(fr.ENV_FILE) if fr is not None else str(C.BASE_DIR / ".env")
    try:
        from upload_engine import TOKEN_FILE as _yt_token
        token_path = str(_yt_token or "") or "(no channel linked yet)"
    except Exception:  # noqa: BLE001
        token_path = "(sign-in location unavailable -- reopen JOJO)"
    return (("Keys and secrets", env),
            ("Channel sign-in (shared by every JOJO on this machine)", token_path),
            ("Your defaults", str(C.SETTINGS_FILE)),
            ("Unfinished order", str(C.DRAFT_FILE)),
            ("Shift log", str(C.SHIFT_LOG)))


def _console_lock_row():
    fr = _first_run()
    if fr is None:
        return None
    try:
        raw = fr._env_raw("JOJO_WEB_PASS")
    except Exception:  # noqa: BLE001
        return None
    return ("Phone console lock",
            "a pass is set in .env" if raw
            else "no pass -- open on your network")


def _storage_rows():
    """What this folder is actually carrying, measured a directory deep."""
    rows = []
    try:
        vids = [p for p in C.OUTPUT_DIR.glob("*_final.mp4") if C.watchable(p)]
        total = 0
        big = None
        for p in vids:
            try:
                s = p.stat().st_size
            except OSError:
                continue
            total += s
            if big is None or s > big[1]:
                big = (p.name, s)
        rows.append(("Finished videos",
                     f"{len(vids)} files · {total / 1024 ** 3:.2f} GB"))
        if big:
            rows.append(("Largest", f"{big[0]} · {big[1] / 1024 ** 2:.0f} MB"))
    except OSError:
        pass
    try:
        n = sum(1 for _p in (C.OUTPUT_DIR / "clips" / "projects")
                .glob("*.json"))
        rows.append(("Clip projects", f"{n} saved cuts"))
    except OSError:
        pass
    try:
        for lab, fn in (("Shift log", C.SHIFT_LOG),
                        ("Settings", C.SETTINGS_FILE)):
            if os.path.exists(str(fn)):
                rows.append((lab, _file_size(str(fn))))
    except OSError:
        pass
    return rows


def _diag_text():
    """The paste-anywhere block: versions, paths, and key presence only.

    No value of any key is ever included, so the owner can post this without
    reading it first.
    """
    ver, built = install_stamp()
    try:
        win = QtCore.QSysInfo.prettyProductName()
    except Exception:  # noqa: BLE001
        win = "unknown"
    lines = [f"JOJO Studio {ver} ({built or 'source copy'})",
             f"Python {sys.version.split()[0]}  Qt {QtCore.__version__}  "
             f"{win}",
             f"Folder {C.BASE_DIR}",
             f"ffmpeg {shutil.which('ffmpeg') or 'not on PATH'}"]
    if _first_run() is not None:
        lines.append("Keys: " + ", ".join(
            f"{lab} {_key_state(name)[1]}" for name, lab in _KEY_LABELS))
    return "\n".join(lines)


class _SectionStack(QtWidgets.QStackedWidget):
    """A stack that measures the section on screen, not the tallest one filed away.

    QStackedWidget reports the largest sizeHint of every page it holds, so the
    three-line Privacy section inherited the height of the Accounts page and the
    settings scroller grew a tail of empty panel under content that had already
    finished. Real settings panes switch their own height; this one now does.
    """

    def sizeHint(self):
        cur = self.currentWidget()
        return cur.sizeHint() if cur is not None else super().sizeHint()

    def minimumSizeHint(self):
        cur = self.currentWidget()
        return (cur.minimumSizeHint() if cur is not None
                else super().minimumSizeHint())


class SettingsPage(QtWidgets.QWidget):
    """Settings with a section menu, the way the Tk original had it: seven
    sections, one visible at a time. A single long scroll of three cards made
    the page look unfinished and hid everything that is not a key."""

    def __init__(self, controller, studio):
        super().__init__()
        self.ctrl = controller
        self.studio = studio
        page, body = page_shell("System", "Settings",
                                "Accounts, defaults, license and storage.", [])
        # Settings is the one page whose body is a designed panel rather than a
        # run of cards, so it must reach the bottom of the window. page_shell
        # pins a body's height to its size hint (that pin is what stops cards
        # being squeezed on the other pages); SetMinimumSize keeps the floor and
        # releases the ceiling, so a short section fills instead of trailing
        # 423px of bare canvas.
        body.setVerticalSizeConstraint(
            QtWidgets.QLayout.SizeConstraint.SetMinimumSize)
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(page)

        menu = QtWidgets.QFrame()
        menu.setProperty("card", "true")
        menu.setFixedWidth(168)
        ml = QtWidgets.QVBoxLayout(menu)
        ml.setContentsMargins(T.S_8, T.S_8, T.S_8, T.S_8)
        ml.setSpacing(2)
        self._nav = {}
        self._icons = {k: ic for k, _l, ic in SETTINGS_SECTIONS}
        for key, label, ic in SETTINGS_SECTIONS:
            b = QtWidgets.QPushButton(label)
            b.setProperty("nav", "true")
            b.setProperty("section", key)
            b.setIcon(I.icon(ic, 16, T.MUTED))
            b.setIconSize(QtCore.QSize(16, 16))
            b.setCursor(QtCore.Qt.PointingHandCursor)
            b.clicked.connect(lambda _c, k=key: self._show(k))
            ml.addWidget(b)
            self._nav[key] = b
        ml.addStretch(1)

        self._stack = _SectionStack()
        self._stack.addWidget(self._sec_accounts())
        self._stack.addWidget(self._sec_defaults())
        self._stack.addWidget(self._sec_ai())
        self._stack.addWidget(self._sec_storage())
        self._stack.addWidget(self._sec_privacy())
        self._stack.addWidget(self._sec_license())
        self._stack.addWidget(self._sec_about())

        group = QtWidgets.QWidget()
        group.setObjectName("SettingsBody")
        group.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                            QtWidgets.QSizePolicy.Expanding)
        group.setMaximumWidth(T.CONTENT_MAX + T.S_40)
        group_lay = QtWidgets.QHBoxLayout(group)
        group_lay.setContentsMargins(0, 0, 0, 0)
        group_lay.setSpacing(T.S_24)
        group_lay.addWidget(menu, 0, QtCore.Qt.AlignTop)
        group_lay.addWidget(self._stack, 1)
        # Horizontal only. AlignCenter pins BOTH axes, which held this block to
        # its own size hint and left 276px of bare canvas under the last card on
        # five of the seven sections; the column was meant to centre on a wide
        # window, not to stop short of the bottom of the window.
        body.setAlignment(QtCore.Qt.AlignHCenter)
        body.addWidget(group, 1)
        self.ctrl.accounts.connect(self._on_accounts)
        self._show("accounts")

    def _probe_accounts(self):
        saved = tuple(self.ctrl.load_reels_creds())
        typed = (self.ig_user.text().strip(), self.ig_token.text().strip())
        instagram_pending = typed == saved
        if not instagram_pending:
            self.ig_badge.set("neutral", "Not tested")
            self.ig_detail.setText("Unsaved changes. Save or test these fields.")
        youtube_pending, instagram_pending = self.ctrl.probe_accounts(
            include_instagram=instagram_pending)
        if youtube_pending:
            self.yt_badge.set("neutral", "Checking…")
            self.yt_channel.setText("Checking saved credentials...")
        if instagram_pending:
            self.ig_badge.set("neutral", "Checking…")
            self.ig_detail.setText("Checking saved credentials...")

    def _on_accounts(self, kind, ok, detail, state):
        if kind == "yt":
            self.yt_badge.set("ok" if ok else "bad",
                              "Connected" if ok else "Not connected")
            demote_connect(getattr(self, "yt_conn_btn", None), ok)
            self.yt_channel.setText(youtube_state_text(ok, detail))
        else:
            self._ig_await = 0
            self.ig_badge.set("ok" if ok else "warn"
                              if state == "identity-only" else "bad",
                              "Connected" if ok else "Identity only"
                              if state == "identity-only" else "Not connected")
            self.ig_badge.setToolTip(detail)
            if hasattr(self, "ig_detail"):
                # Stamp the read with its own minute: "Connected" without a
                # timestamp is a claim, with one it is a measurement, and the
                # difference is whether he has to press the button again to
                # know it answered.
                self.ig_detail.setText(
                    f"{detail}  (read {time.strftime('%H:%M')}, state "
                    f"{state or 'unnamed'})")

    def _show(self, key):
        for i, (k, _l, _ic) in enumerate(SETTINGS_SECTIONS):
            if k == key:
                self._stack.setCurrentIndex(i)
                # The stack now measures the page it shows, so the window has to
                # be told to re-run its layout or the old section's height sticks.
                self._stack.updateGeometry()
            b = self._nav[k]
            on = (k == key)
            b.setProperty("active", "true" if on else "false")
            b.setIcon(I.icon(self._icons[k], 16, T.INK if on else T.MUTED))
            _repolish(b)
        if key == "accounts":
            self._probe_accounts()

    def _scroll(self, layout_builder):
        """A settings section, capped to a reading column.

        The section cards used to fill the whole window, so on a wide screen
        the label sat at one edge and its control 900px away at the other --
        the eye lost the pair, and the privacy paragraphs ran to 150
        characters a line. The column stops that; the outer settings body
        centres the menu and cards together on wide screens. It is a plain
        widget now: page_shell scrolls the page, and a second bar here was the
        only reason the settings section looked like a window in a window.

        A filling pane was tried for the short sections and rejected on the
        captures: a bordered box that runs 500px below its last control reads
        as a container nobody finished. The sections carry enough of the
        machine's own state to reach the bottom instead.
        """
        holder = QtWidgets.QWidget()
        hl = QtWidgets.QHBoxLayout(holder)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        col_w = QtWidgets.QWidget()
        # Expanding across, Preferred down: a box layout hands spare space out
        # by size hint, so a column of wrapping labels with only a maximumWidth
        # would have stayed at its 400px natural width and wrapped the
        # paragraphs to 40 characters.
        col_w.setSizePolicy(QtWidgets.QSizePolicy.Expanding,
                            QtWidgets.QSizePolicy.Preferred)
        col_w.setMaximumWidth(840)
        col = QtWidgets.QVBoxLayout(col_w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(T.CARD_GAP)
        _no_compress(col)
        layout_builder(col)
        col.addStretch(1)
        hl.addWidget(col_w, 1)
        return holder

    # -- sections -------------------------------------------------------
    def _sec_accounts(self):
        def build(col):
            self.yt_badge = Badge("Checking…", "neutral")
            yc, ycl = card("YouTube", badge=self.yt_badge, icon="youtube")
            ycl.addWidget(subtitle("One browser login. After that uploads run "
                                   "on their own, with no re-paste."))
            self.yt_channel = _label("Checking saved credentials...", "CardHint",
                                     wrap=True)
            ycl.addWidget(self.yt_channel)
            r1 = flow_row(ycl, T.S_8)
            b = primary_btn("Connect channel", icon="link")
            self.yt_conn_btn = b
            b.clicked.connect(self._connect_yt)
            r1.addWidget(b)
            b2 = ghost_btn("Use a Google file", icon="upload")
            b2.clicked.connect(self._import_yt)
            r1.addWidget(b2)
            col.addWidget(yc)

            self.ig_badge = Badge("Checking…", "neutral")
            ic_, icl = card("Instagram Reels", badge=self.ig_badge,
                            icon="external")
            icl.addWidget(subtitle("Optional. JOJO cuts a vertical copy of "
                                   "every video and posts it here too."))
            u0, t0 = self.ctrl.load_reels_creds()
            self.ig_user = entry("Paste your ID")
            self.ig_user.setText(u0)
            field_block(icl, "IG user ID", self.ig_user,
                        "Numbers only. Instagram > Settings > Account, or the "
                        "Meta app dashboard.")
            self.ig_token = SecretEdit("Paste your token", t0)
            self.ig_user.textChanged.connect(self._ig_edited)
            self.ig_token.textChanged.connect(self._ig_edited)
            field_block(icl, "Access token", self.ig_token,
                        "A long-lived page token from the Meta developers "
                        "dashboard. Stored in .env on this computer.")
            self.ig_detail = _label("Not tested", "CardHint", wrap=True)
            icl.addWidget(self.ig_detail)
            r2 = flow_row(icl, T.S_8)
            # A key already lives on this machine, so the first thing this card
            # offers is the check that uses it -- not a trip to a developer
            # website. "Connect with Meta" sat in the primary slot and only
            # opened a page, which is why the whole card read as "it takes me to
            # Meta" no matter what he pressed.
            self.ig_test_btn = primary_btn("Test connection", icon="bolt")
            self.ig_test_btn.clicked.connect(self._test_ig)
            s = ghost_btn("Save", icon="check")
            s.clicked.connect(self._save_ig)
            c = link_btn("Open the Meta dashboard")
            c.clicked.connect(self._connect_ig)
            h = link_btn("Where do I get these?")
            h.clicked.connect(lambda: open_shipped("docs/KEYS_SOP.html"))
            for w in (self.ig_test_btn, s, c, h):
                r2.addWidget(w)
            col.addWidget(ic_)
        return self._scroll(build)

    def _sec_defaults(self):
        def build(col):
            saved = self.ctrl.restore_settings()
            dc, dcl = card("Defaults for new videos", icon="sliders")
            dcl.addWidget(subtitle("What a fresh Create page starts with. "
                                   "Changing these does not change a run "
                                   "already going."))
            self.def_niche = combo(C.NICHES, max_width=260)
            row(dcl, "Default niche", self.def_niche,
                "Scout and the director both use it.")
            self.def_voice = combo(self.ctrl.load_voices(), max_width=320)
            row(dcl, "Default voice", self.def_voice,
                "Preview it from the Create page.")
            self.def_fallback = check("", bool(saved.get("voice_fallback")))
            row(dcl, "English fallback", self.def_fallback,
                "If translation fails, render in English instead of stopping.")
            self.def_clips = Segmented(["1", "2", "3", "4"], current=1)
            row(dcl, "Clips per sentence", self.def_clips)
            self.def_thumb = Segmented(["auto", "money", "clean"])
            row(dcl, "Thumbnail style", self.def_thumb)
            self.def_fast = check("", bool(saved.get("fast")))
            row(dcl, "Fast mode", self.def_fast, "Under 3 minutes.")
            self.def_visual = check("", bool(saved.get("visual", True)))
            row(dcl, "Smart scene match", self.def_visual)
            self.def_upload = check("", bool(saved.get("upload")))
            row(dcl, "Upload to YouTube", self.def_upload)
            self.def_reels = check("", bool(saved.get("reels_upload")))
            row(dcl, "Post to Reels", self.def_reels)
            self.def_handle = entry("@yourhandle", max_width=240)
            self.def_handle.setText(str(saved.get("brand_handle") or ""))
            row(dcl, "Watermark handle", self.def_handle,
                "Blank uses the built-in JOJO mark.")
            r = flow_row(dcl, T.S_8)
            save = primary_btn("Save defaults", icon="check")
            save.clicked.connect(self._save_defaults)
            r.addWidget(save)
            show = link_btn("Reload what is saved")
            show.clicked.connect(self._seed_defaults)
            r.addWidget(show)
            col.addWidget(dc)
        page = self._scroll(build)
        self._seed_defaults()
        return page

    def _seed_defaults(self):
        """Load app_settings.json back into the Defaults controls."""
        try:
            s = self.ctrl.restore_settings()
            if s.get("niche") in C.NICHES:
                self.def_niche.setCurrentText(s["niche"])
            if s.get("clips"):
                self.def_clips.set_current(int(s["clips"]) - 1)
            if s.get("thumb_style"):
                for i in range(3):
                    if self.def_thumb._btns[i].text() == s["thumb_style"]:
                        self.def_thumb.set_current(i)
            voices = [self.def_voice.itemText(i)
                      for i in range(self.def_voice.count())]
            if s.get("voice") in voices:
                self.def_voice.setCurrentText(s["voice"])
            self.def_fallback.setChecked(bool(s.get("voice_fallback", False)))
            self.def_handle.setText(str(s.get("brand_handle") or ""))
            self.studio.set_status_text("Defaults reloaded from this "
                                       "install.")
        except Exception:  # noqa: BLE001
            pass

    def _sec_ai(self):
        def build(col):
            has = bool(self.ctrl.load_ai_key())
            self.ai_badge = Badge("Key set" if has else "Key missing",
                                  "ok" if has else "bad")
            ac, acl = card("Gemini key", badge=self.ai_badge, icon="sparkle")
            acl.addWidget(subtitle("With a key, JOJO writes with a model. "
                                   "Without one, it writes from templates."))
            self.ai_key = SecretEdit("Paste key", self.ctrl.load_ai_key())
            field_block(acl, "GEMINI_API_KEY", self.ai_key,
                        "Google AI Studio > API keys > create a key. It "
                        "starts with AIza.")
            r = flow_row(acl, T.S_8)
            s = primary_btn("Save key", icon="check")
            s.clicked.connect(self._save_ai)
            t = ghost_btn("Test key", icon="bolt")
            t.clicked.connect(self._test_ai)
            h = link_btn("How to get a key")
            h.clicked.connect(lambda: open_shipped("docs/KEYS_SOP.html"))
            for w in (s, t, h):
                r.addWidget(w)
            self.ai_status = _label("", "RowHint", wrap=True)
            acl.addWidget(self.ai_status)
            col.addWidget(ac)

            mc, mcl = card("Who writes what", icon="cpu")
            mcl.addWidget(subtitle("Read from this install's own code, not "
                                   "from a settings file. A spent model is "
                                   "rested and the next rung answers."))
            _rows = _ai_rows()
            _vr = _voice_row(self.ctrl)
            if _vr:
                _rows.append(("Voice", _vr))
            _rows.append(("No key at all", "template writer, offline voice"))
            kv_rows(mcl, _rows)
            col.addWidget(mc)

            kc, kcl = card("Keys on this machine", icon="key")
            kcl.addWidget(subtitle("Whether a value is here. Nothing was "
                                   "called, so a key that is present is not a "
                                   "key that works -- press \"Test key\", or "
                                   "run the setup wizard to earn every mark "
                                   "live."))
            self._key_rows = {}
            for name, lab in _KEY_LABELS:
                line = QtWidgets.QHBoxLayout()
                line.setSpacing(T.S_8)
                kk = _label(lab, "KvKey")
                kk.setMinimumWidth(150)
                st, txt = _key_state(name)
                bd = Badge(txt, st)
                self._key_rows[name] = bd
                line.addWidget(kk)
                line.addStretch(1)
                line.addWidget(bd)
                kcl.addLayout(line)
            kr = flow_row(kcl, T.S_8)
            wz = ghost_btn("Run the setup wizard", icon="sparkle")
            wz.clicked.connect(self._wizard)
            rf = quiet_btn("Re-read .env", icon="refresh")
            rf.clicked.connect(self._reread_keys)
            kr.addWidget(wz)
            kr.addWidget(rf)
            col.addWidget(kc)
        return self._scroll(build)

    def _sec_storage(self):
        def build(col):
            sc, scl = card("Output folder", icon="folder")
            path = _label(str(C.OUTPUT_DIR), "RowLabel", wrap=True)
            path.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            scl.addWidget(path)
            r = flow_row(scl, T.S_8)
            o = ghost_btn("Open folder", icon="external")
            o.clicked.connect(self.ctrl.open_folder)
            rr = quiet_btn("Refresh counts", icon="refresh")
            rr.clicked.connect(self._refresh_counts)
            for w in (o, rr):
                r.addWidget(w)
            col.addWidget(sc)

            self.stat_card, stats = card("What this install shipped",
                                         icon="library")
            grid = QtWidgets.QGridLayout()
            grid.setHorizontalSpacing(T.CARD_GAP)
            grid.setVerticalSpacing(T.CARD_GAP)
            self._stats = {}
            for i, (k, lab, note) in enumerate((
                    ("ready", "Finished", "rendered, not on the channel"),
                    ("published", "Published", "uploads JOJO recorded"),
                    ("queued", "Queued", "waiting to ship"),
                    ("failed", "Failed", "renders that produced nothing"))):
                t = StatTile("–", lab, note)
                grid.addWidget(t, i // 2, i % 2)
                self._stats[k] = t
            stats.addLayout(grid)
            col.addWidget(self.stat_card)

            rc, rcl = card("Where the room goes", icon="download")
            rcl.addWidget(subtitle("Counted from this folder, one level deep, "
                                   "the moment the page drew."))
            _rr = _storage_rows()
            if _rr:
                kv_rows(rcl, _rr, key_width=120)
            else:
                rcl.addWidget(_label("Nothing readable in the output folder "
                                     "yet.", "CardHint", wrap=True))
            col.addWidget(rc)
        page = self._scroll(build)
        self._refresh_counts()
        return page

    def _sec_privacy(self):
        def build(col):
            pc, pcl = card("Nothing leaves unless you send it", icon="shield")
            _bullet_list(pcl, (
                "Your keys live in .env in this folder. Your channel sign-in is "
                "token.json, kept in one folder shared by every JOJO on this "
                "machine. Copies used to hold separate grants and knock each "
                "other out, which read as a dropped connection. Scripts, counts "
                "and logs sit beside the keys as JSON.",
                "Traffic goes to the services you switch on, with your own "
                "key: YouTube, Gemini, Groq, Pexels, Pixabay, ElevenLabs, "
                "Dropbox, Meta. No key means no call.",
                "The phone console listens on your network so your phone can "
                "reach it. JOJO_WEB_PASS locks it; without a pass, leave it "
                "off on shared WiFi.",
                "Nothing reaches us, so nothing of yours is here for us to "
                "delete. Uninstall, then remove output/ and your archive "
                "drive."),
                glyph="shield")
            r = flow_row(pcl, T.S_8)
            a = ghost_btn("Open the full page", icon="external")
            a.clicked.connect(lambda: open_shipped("docs/PRIVACY.html"))
            b = quiet_btn("Where the keys go", icon="key")
            b.clicked.connect(lambda: open_shipped("docs/KEYS_SOP.html"))
            r.addWidget(a)
            r.addWidget(b)
            col.addWidget(pc)

            fc, fcl = card("What this folder holds about you", icon="folder")
            fcl.addWidget(subtitle("Sizes read at the moment this page drew "
                                   "themselves. Delete the folder and this is "
                                   "the whole of it."))
            for lab, p in _state_files():
                row(fcl, lab, _label(_file_size(p), "KvVal"), hint=str(p))
            _cl = _console_lock_row()
            if _cl:
                row(fcl, _cl[0], _label(_cl[1], "KvVal", wrap=True))
            fr2 = flow_row(fcl, T.S_8)
            of = ghost_btn("Open the folder", icon="external")
            of.clicked.connect(self.ctrl.open_folder)
            fr2.addWidget(of)
            col.addWidget(fc)
        return self._scroll(build)

    def _sec_license(self):
        def build(col):
            ver, built = install_stamp()
            lc, lcl = card(f"JOJO Studio {ver}", icon="doc")
            lcl.addWidget(meta(built))
            lcl.addWidget(_label("Licensed, not sold, to one operator: the "
                                 "person running this copy.", "CardHint",
                                 wrap=True))
            lcl.addWidget(subtitle("On the free tier, the mark on the render "
                                   "and the line in your description are the "
                                   "payment. Your tier lifts the mark."))
            r = flow_row(lcl, T.S_8)
            a = primary_btn("Read the buyer license", icon="external")
            a.clicked.connect(lambda: open_shipped("LICENSE-BUYER.txt"))
            b = quiet_btn("Third-party licences", icon="info")
            b.clicked.connect(lambda: open_shipped("THIRD-PARTY-NOTICES"))
            r.addWidget(a)
            r.addWidget(b)
            col.addWidget(lc)

            mc, mcl = card("What you may do with it", icon="check")
            _bullet_list(mcl, (
                "Run it for your own video production.",
                "Publish and monetize every video it renders.",
                "Own the content you make with it."),
                glyph="check", tint=T.SUCCESS)
            mcl.addWidget(divider(mcl))
            _bullet_list(mcl, (
                "Resell, rent, sublicense or redistribute the software.",
                "Crop, cover or obscure the mark instead of paying for its "
                "removal."),
                glyph="close", tint=T.DANGER)
            col.addWidget(mc)

            pc, pcl = card("The papers in this copy", icon="doc")
            pcl.addWidget(subtitle("Sizes read from the folder this app runs "
                                   "from. If a file is missing, the install is "
                                   "incomplete."))
            for lab, rel in (("Buyer licence", "LICENSE-BUYER.txt"),
                             ("Software licence", "LICENSE"),
                             ("Third-party notices", "THIRD-PARTY-NOTICES"),
                             ("Privacy page", "docs/PRIVACY.html"),
                             ("Keys guide", "docs/KEYS_SOP.html")):
                fp = os.path.join(str(C.BASE_DIR), *rel.split("/"))
                row(pcl, lab, _label(_file_size(fp), "KvVal"), hint=rel)
            col.addWidget(pc)
        return self._scroll(build)

    def _sec_about(self):
        def build(col):
            ac, acl = card("This install", icon="info")
            ver, built = install_stamp()
            rows = [("Version", ver), ("Built", built or "source copy"),
                    ("Python", sys.version.split()[0]),
                    ("Qt", QtCore.__version__),
                    ("Folder", str(C.BASE_DIR))]
            ff = shutil.which("ffmpeg")
            rows.append(("Cut engine", ff or "ffmpeg is not on PATH"))
            try:
                rows.append(("Windows",
                             QtCore.QSysInfo.prettyProductName()))
            except Exception:  # noqa: BLE001
                pass
            try:
                free = shutil.disk_usage(str(C.OUTPUT_DIR)).free
                rows.append(("Room left", f"{free / (1024 ** 3):.1f} GB free"))
            except OSError:
                pass
            kv_rows(acl, rows, key_width=90)
            r = flow_row(acl, T.S_8)
            h = ghost_btn("Run health check", icon="check")
            h.clicked.connect(self._health)
            d = quiet_btn("Open setup wizard", icon="sparkle")
            d.clicked.connect(self._wizard)
            for w in (h, d):
                r.addWidget(w)
            col.addWidget(ac)

            nc, ncl = card("Pages and shortcuts", icon="library")
            ncl.addWidget(subtitle("Every page is one keystroke away."))
            for i, (key, lab, ic, _grp) in enumerate(NAV):
                line = QtWidgets.QHBoxLayout()
                line.setSpacing(T.S_8)
                b = QtWidgets.QPushButton(lab)
                b.setProperty("nav", "true")
                b.setIcon(I.icon(ic, 16, T.MUTED))
                b.setIconSize(QtCore.QSize(16, 16))
                b.setCursor(QtCore.Qt.PointingHandCursor)
                b.clicked.connect(lambda _c, n=i, k=key: self.studio._go(n, k))
                line.addWidget(b, 1)
                line.addWidget(_label(f"Ctrl+{i + 1}", "KvKey"))
                ncl.addLayout(line)
            col.addWidget(nc)

            dc, dcl = card("If something breaks", icon="warn")
            dcl.addWidget(subtitle("Copy these details before you describe the "
                                   "problem. Nothing in them is secret: keys "
                                   "appear as entered or not entered, never as "
                                   "their value."))
            row(dcl, "Shift log", _label(_file_size(str(C.SHIFT_LOG)), "KvVal"),
                hint=str(C.SHIFT_LOG))
            r2 = flow_row(dcl, T.S_8)
            cp = ghost_btn("Copy these details", icon="doc")
            cp.clicked.connect(self._copy_diag)
            self._diag_note = _label("", "RowHint", wrap=True)
            r2.addWidget(cp)
            r2.addWidget(self._diag_note)
            col.addWidget(dc)
        return self._scroll(build)

    def _copy_diag(self):
        try:
            QtWidgets.QApplication.clipboard().setText(_diag_text())
            self._diag_note.setText("On your clipboard. Paste it anywhere.")
        except Exception:  # noqa: BLE001
            self._diag_note.setText("The clipboard refused; the health check "
                                    "prints the same facts to the log.")

    # -- handlers -------------------------------------------------------
    def _connect_yt(self):
        self.yt_badge.set("live", "waiting for browser")
        reason = self.ctrl.connect_youtube()
        if reason:
            # The browser never opened, so the badge may not keep spinning.
            self.yt_badge.set("warn", "not started")
            self.studio.set_status_text(reason)

    def _import_yt(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Select the OAuth client JSON from Google Cloud", "",
            "JSON files (*.json);;All files (*.*)")
        if path:
            self.ctrl.import_secrets(path)

    def _ig_edited(self):
        self.ctrl.invalidate_instagram()
        self._ig_await = 0
        self.ig_badge.set("neutral", "Not tested")
        if hasattr(self, "ig_detail"):
            self.ig_detail.setText("Not tested")

    def _save_ig(self):
        ok, detail = self.ctrl.save_reels_creds(self.ig_user.text().strip(),
                                                self.ig_token.text().strip())
        self.studio.set_status_text(detail)
        self.ig_badge.set("neutral", "Saved, not tested" if ok else "Save failed")
        if hasattr(self, "ig_detail"):
            self.ig_detail.setText(detail)

    def _connect_ig(self):
        ok, detail = self.ctrl.connect_instagram()
        self.studio.set_status_text(detail)
        self.ig_badge.set("live" if ok else "bad",
                          "Meta setup opened" if ok else "Meta setup failed")
        self.ig_detail.setText(detail)

    def _test_ig(self):
        """Ask Instagram whether these credentials still work, and answer here.

        No browser is involved. The probe is Meta's own identity-and-permission
        readout; what comes back lands on this card with the minute it was read.
        A check that has not answered in 25 seconds says so out loud instead of
        leaving "Testing..." on the screen forever -- a slow request and a dead
        button look identical to a person, and that is what this button used to
        be.
        """
        u0, t0 = self.ctrl.load_reels_creds()
        user = self.ig_user.text().strip() or str(u0 or "").strip()
        token = self.ig_token.text().strip() or str(t0 or "").strip()
        if not user or not token:
            self.ig_badge.set("bad", "nothing to test")
            self.ig_detail.setText(
                "No Instagram user ID and access token are saved, and both "
                "fields are empty. Paste them here, press Save, then test.")
            return
        self._ig_await = int(time.time())
        self.ig_badge.set("live", "asking Instagram")
        self.ig_detail.setText("Asking Instagram whose account this token is "
                               "and what it is allowed to post...")
        self.ctrl.probe_instagram(user, token)
        QtCore.QTimer.singleShot(25000, self._ig_slow)

    def _ig_slow(self):
        if not getattr(self, "_ig_await", 0):
            return
        self.ig_badge.set("warn", "no answer yet")
        self.ig_detail.setText(
            "Instagram has not answered in 25 seconds. Nothing was sent and the "
            "card is not stuck -- a blocked or slow request looks exactly like a "
            "button that does nothing, so this says which one it is.")

    def _test_ai(self):
        self.ai_badge.set("live", "testing")
        self.ai_status.setText("Asking the writer to answer...")
        self._ai_probe = _Async(lambda: self.ctrl.test_ai_key(),
                                self._ai_result)
        self._ai_probe.start()

    def _ai_result(self, ok):
        self.ai_badge.set("ok" if ok else "bad",
                          "Live" if ok else "Not reachable")
        self.ai_status.setText("The writer answered." if ok else
                               "No answer — check the key and your "
                               "connection.")

    def _save_ai(self):
        self.ctrl.save_ai_key(self.ai_key.text().strip())
        has = bool(self.ai_key.text().strip())
        self.ai_badge.set("ok" if has else "bad",
                          "Key set" if has else "Key missing")
        self.studio.set_status_text("AI key saved.")

    def _save_defaults(self):
        ui = self.studio.create_page.current_ui()
        ui.update({
            "niche": self.def_niche.currentText(),
            # Settings > Defaults owns the saved lane, so it also owns what the
            # Create page's box should say when the app next opens. Leaving the
            # page's own "Auto" here would undo the choice he just made.
            "lane_choice": self.def_niche.currentText(),
            "manual_lane": True,
            "voice_label": self.def_voice.currentText(),
            "voice_fallback": self.def_fallback.isChecked(),
            "clips": self.def_clips.currentIndex() + 1,
            "thumb_style": self.def_thumb.currentText(),
            "fast": self.def_fast.isChecked(),
            "visual": self.def_visual.isChecked(),
            "upload": self.def_upload.isChecked(),
            "reels_upload": self.def_reels.isChecked(),
            "brand_handle": self.def_handle.text().strip(),
        })
        if not self.ctrl.save_settings(ui):
            self.studio.set_status_text(
                "Defaults NOT saved. Check disk space and folder permissions.")
            return
        self.studio.create_page.apply_defaults({
            "niche": ui["niche"], "voice": ui["voice_label"],
            "clips": ui["clips"], "thumb_style": ui["thumb_style"],
            "fast": ui["fast"], "visual": ui["visual"],
            "upload": ui["upload"], "reels_upload": ui["reels_upload"],
            "brand_handle": ui["brand_handle"],
            "voice_fallback": ui["voice_fallback"],
            "watermark": ui["brand_handle"] or True})
        self.studio.set_status_text("Defaults saved and applied to Create.")

    def _refresh_counts(self):
        try:
            ready, published, queued, failed = C.get_stats()
            self._stats["ready"].set(ready)
            self._stats["published"].set(published)
            self._stats["queued"].set(queued)
            self._stats["failed"].set(failed)
        except Exception:  # noqa: BLE001
            # Stale numbers with no mark on them are a lie about the shelf.
            for t in getattr(self, "_stats", {}).values():
                t.set("?", None, "counts unreadable")

    def _reread_keys(self):
        """Re-read .env into this process and repaint every badge.

        Keys are saved by the wizard and by the fields on this page, but a file
        edited in a text editor while Studio was open used to stay invisible
        until restart. Nothing is sent anywhere: this only looks at the file.
        """
        fr = _first_run()
        if fr is not None:
            try:
                fr._load_env()
            except Exception:  # noqa: BLE001
                pass
        for name, _lab in _KEY_LABELS:
            b = getattr(self, "_key_rows", {}).get(name)
            if b is not None:
                st, txt = _key_state(name)
                b.set(st, txt)

    def _health(self):
        self.ctrl.health_check()
        self.studio._go(0, "Make")

    def _wizard(self):
        """Open the setup wizard, and say so out loud if it cannot open.

        This used to end in a bare `except: pass`, which is the exact shape of
        the complaint: a button labelled with a work verb that swallows its own
        failure and leaves the owner wondering whether he pressed it.
        """
        try:
            import wizard_qt
        except Exception as e:  # noqa: BLE001
            self.studio.set_status_text(
                f"The setup wizard is not on this machine: {e}. The fields on "
                f"this page work without it.")
            return
        try:
            wizard_qt.SetupWizard(self.studio).open()
        except Exception as e:  # noqa: BLE001
            self.studio.set_status_text(
                f"The setup wizard could not open: {e}")


def install_stamp():
    """The version and build date the installer recorded, or the truth."""
    from pathlib import Path
    try:
        lines = (Path(C.BASE_DIR) / "TESLA-BUILD.txt").read_text(
            encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ("(source copy)", "running from files that were not installed "
                                 "by the JOJO setup")
    ver, built = "", ""
    for ln in lines:
        if ln.startswith("JOJO TESLA"):
            ver = ln.split()[-1]
        elif ln.startswith("built "):
            built = ln[len("built "):].strip()
    return (ver or "(source copy)", built)


def open_shipped(rel):
    """Open a document that came with this copy, or say which one did not."""
    fp = os.path.join(str(C.BASE_DIR), *rel.split("/"))
    if not os.path.exists(fp):
        QtWidgets.QMessageBox.warning(
            None, "Not in this copy",
            f"{rel} is not next to the app.\n\nRe-run the setup to repair "
            "the install.")
        return
    try:
        from proc import open_path
        ok, why = open_path(fp)
        if not ok:
            raise RuntimeError(why)
    except Exception as e:  # noqa: BLE001
        QtWidgets.QMessageBox.warning(None, "Could not open it", str(e))


# ---------------------------------------------------------------- shell
class Studio(QtWidgets.QMainWindow):
    def __init__(self, controller=None):
        super().__init__()
        self.controller = controller or C.Controller()
        self.setWindowTitle("JOJO Studio")
        # The design size is 1240x848, and it does fit his panel: the screen is
        # 1920x1080 at 125% scaling, which Qt hands the app as 1536x816 logical
        # points. What does not fit is the frame -- resize() sizes the client
        # area, so an 848-point ask plus the title bar lands about 14 points below
        # the work area and the last row of the page sits under the taskbar, where
        # no scrollbar can reach it. Ask for the design size and let
        # _fit_to_avail shrink it against the real frame once the window exists.
        # (Read from the running app, not a probe: a hand-started probe measures a
        # different process and got these numbers wrong twice.)
        self._fit_done = False
        self.setMinimumSize(T.WINDOW_MIN_W, T.WINDOW_MIN_H)
        self.resize(1240, 848)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        outer = QtWidgets.QHBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ---- sidebar ----
        side = QtWidgets.QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(T.SIDEBAR_WIDTH)
        sv = QtWidgets.QVBoxLayout(side)
        sv.setContentsMargins(T.S_20, T.S_24, T.S_16, T.S_20)
        sv.setSpacing(T.S_4)

        brand = QtWidgets.QHBoxLayout()
        brand.setSpacing(T.S_8)
        mark = QtWidgets.QLabel("J")
        mark.setObjectName("BrandMark")
        mark.setFixedSize(36, 36)
        mark.setAlignment(QtCore.Qt.AlignCenter)
        bcol = QtWidgets.QVBoxLayout()
        bcol.setSpacing(0)
        bcol.addWidget(_label("JOJO", "BrandText"))
        bcol.addWidget(_label("STUDIO", "BrandSub"))
        brand.addWidget(mark)
        brand.addLayout(bcol)
        brand.addStretch(1)
        sv.addLayout(brand)
        sv.addSpacing(T.S_20)

        self._stack = QtWidgets.QStackedWidget()
        self._nav_btns = {}
        self._nav_marks = {}
        self._nav_icons = {}
        self._page_for_key = {}
        self.create_page = None
        last_group = None
        for i, (key, label, ic, group) in enumerate(NAV):
            if group != last_group:
                # Three groups spread down the full rail height instead of
                # stacking under the brand. Seven buttons in a 232px column left
                # 445 pixels of nothing between the nav and the status card,
                # which is the single thing on this window that reads as
                # unfinished; the spacers make the same empty pixels say
                # "STUDIO, AUTOMATION, SYSTEM" instead.
                if last_group is not None:
                    sv.addStretch(1)
                sv.addWidget(_label(group.upper(), "NavGroup"))
                sv.addSpacing(T.S_4)
                last_group = group
            page = self._build_page(key, label)
            self._page_for_key[key] = page
            self._stack.addWidget(page)
            roww = _wrap()
            rl = QtWidgets.QHBoxLayout(roww)
            rl.setContentsMargins(0, 0, 0, 0)
            rl.setSpacing(T.S_8)
            mbar = QtWidgets.QFrame()
            mbar.setObjectName("NavMark")
            mbar.setFixedSize(3, 20)
            mbar.setProperty("active", "false")
            btn = QtWidgets.QPushButton(label)
            btn.setProperty("nav", "true")
            btn.setIcon(I.icon(ic, 16, T.MUTED))
            btn.setIconSize(QtCore.QSize(16, 16))
            btn.setCursor(QtCore.Qt.PointingHandCursor)
            btn.clicked.connect(lambda _c, idx=i, k=key: self._go(idx, k))
            rl.addWidget(mbar)
            rl.addWidget(btn, 1)
            sv.addWidget(roww)
            self._nav_btns[key] = btn
            self._nav_marks[key] = mbar
            self._nav_icons[key] = ic
            sc = QtGui.QShortcut(QtGui.QKeySequence(f"Ctrl+{i + 1}"), self)
            sc.activated.connect(lambda idx=i, k=key: self._go(idx, k))
        # The live card: is it running, what shipped, what is next, what went
        # out last. All four are read from files the machine already writes.
        foot = QtWidgets.QFrame()
        foot.setObjectName("SideCard")
        fl = QtWidgets.QVBoxLayout(foot)
        fl.setContentsMargins(T.S_12, T.S_8, T.S_12, T.S_8)
        fl.setSpacing(T.S_4)
        self._side_state = _label("Idle", "RowLabel")
        fl.addWidget(self._side_state)
        self._side_meta = _label("", "SideFoot", wrap=True)
        # An empty box under "Idle" reads as a broken panel, so the card opens
        # with the one true thing worth knowing while nothing runs.
        try:
            _r, _p, _q, _f = C.get_stats()
            self._side_meta.setText(
                f"{_r} rendered, {_q} queued"
                if _r is not None and _q is not None else "shelf not read yet")
        except Exception:  # noqa: BLE001
            pass
        fl.addWidget(self._side_meta)
        fl.addSpacing(T.S_4)
        divider(fl)

        def _srow(key):
            row = QtWidgets.QHBoxLayout()
            row.setSpacing(T.S_8)
            row.addWidget(_label(key, "KvKey"))
            val = _label("–", "SideFoot", wrap=True)
            val.setAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            row.addWidget(val, 1)
            fl.addLayout(row)
            return val

        # The card stays anchored to the bottom of the rail -- it is the one
        # live thing on the window, and it belongs where the eye already looks
        # for it. What moved is everything above it: the nav groups now fill the
        # column instead of leaving 445 pixels of bare canvas between the last
        # button and this box.
        self._side_next = _srow("Next up")
        self._side_last = _srow("Last out")
        self._refresh_side()
        sv.addStretch(1)
        sv.addSpacing(T.S_16)
        sv.addWidget(foot)

        outer.addWidget(side)
        outer.addWidget(self._stack, 1)

        # ---- footer ----
        bar = self.statusBar()
        bar.setFixedHeight(T.FOOTER_H)
        self._dot = QtWidgets.QLabel()
        self._dot.setPixmap(I.pixmap("dot", 8, T.FAINT))
        bar.addWidget(self._dot)
        self._status = QtWidgets.QLabel("Ready.")
        bar.addWidget(self._status, 1)
        self._hint = QtWidgets.QLabel(f"Ctrl+1…{len(NAV)} switch pages")
        self._hint.setStyleSheet(f"color:{T.FAINT};background:transparent;")
        bar.addPermanentWidget(self._hint)

        self.controller.busy.connect(self._on_busy)
        self.controller.status.connect(self.set_status_text)
        self._pulse = 0
        self._pulse_timer = QtCore.QTimer(self)
        self._pulse_timer.setInterval(700)
        self._pulse_timer.timeout.connect(self._tick)
        self._busy = False

        self._go(0, "Make")
        try:
            self.create_page.apply_defaults(self.controller.restore_settings())
        except Exception:  # noqa: BLE001
            pass

    def showEvent(self, event):
        super().showEvent(event)
        if not self._fit_done:
            self._fit_done = True
            QtCore.QTimer.singleShot(0, self._fit_to_avail)

    def _fit_to_avail(self):
        """Keep the whole window, frame included, inside the work area.

        Only the height can overflow on a normal panel, and the frame is the part
        the caller of resize() cannot see, so the frame is measured from the
        window itself instead of guessed at. Shrinking the window costs him
        nothing he can notice -- the page body scrolls -- while a window that runs
        under the taskbar hides the bottom card behind something he cannot move.
        """
        try:
            scr = self.screen().availableGeometry()
            fw = self.frameGeometry().width() - self.width()
            fh = self.frameGeometry().height() - self.height()
            w = min(self.width(), scr.width() - max(0, fw))
            h = min(self.height(), scr.height() - max(0, fh))
            if (w, h) != (self.width(), self.height()):
                self.resize(max(T.WINDOW_MIN_W, w), max(T.WINDOW_MIN_H, h))
        except Exception:  # noqa: BLE001
            pass

    def _fit_report(self, tag="boot"):
        """Write what the layout was really given, from the process he runs.

        Three guesses about his window have already been wrong, because a probe
        started by hand is not the shipped process: the launcher, the order the
        DPI declaration lands in, and the real output directory all change the
        numbers. This dumps them from inside the running app when JOJO_FIT_LOG is
        set, so the width the page was handed and the width the columns were
        drawn at can be read side by side.
        """
        if not os.environ.get("JOJO_FIT_LOG"):
            return
        try:
            import ctypes
            from ctypes import wintypes
            scr = QtWidgets.QApplication.primaryScreen()
            rc = wintypes.RECT()
            ctypes.windll.user32.GetWindowRect(int(self.winId()), ctypes.byref(rc))
            lines = [
                f"{tag} screen {scr.geometry().width()}x{scr.geometry().height()} "
                f"avail {scr.availableGeometry().width()}x"
                f"{scr.availableGeometry().height()} dpr "
                f"{scr.devicePixelRatio()} scale {scr.logicalDotsPerInch() / 72:.2f}",
                f"{tag} window logical {self.width()}x{self.height()} device "
                f"{rc.right - rc.left}x{rc.bottom - rc.top} dpr "
                f"{self.devicePixelRatio()}",
            ]
            for key, page in sorted(self._page_for_key.items()):
                for sa in page.findChildren(QtWidgets.QScrollArea):
                    fit = getattr(sa, "_fit", None)
                    if fit is None:
                        continue
                    host = sa.widget()
                    body = host.layout()
                    cols = []
                    for j in range(body.count()):
                        it = body.itemAt(j)
                        col = it.widget() if it else None
                        if col is None:
                            continue
                        cols.append(
                            f"[w{col.width()} right"
                            f"{col.mapTo(host, QtCore.QPoint(col.width(), 0)).x()}]")
                    lines.append(
                        f"   {key:8s} shown={page.isVisible()} vp="
                        f"{sa.viewport().width()} host={host.width()} "
                        f"stacked={fit._stacked} over={fit.overflow()} "
                        f"need={fit.needed()} bar="
                        f"{sa.horizontalScrollBar().maximum()} {' '.join(cols)}")
            with open(C.OUTPUT_DIR / ".fit_log.txt", "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines) + "\n")
        except Exception as e:  # noqa: BLE001
            try:
                with open(C.OUTPUT_DIR / ".fit_log.txt", "a", encoding="utf-8") as fh:
                    fh.write(f"fit report failed {type(e).__name__}: {e}\n")
            except OSError:
                pass

    def _build_page(self, key, label):
        if key == "Make":
            p = CreatePage(self.controller, self)
            self.create_page = p
            return p
        if key == "Clips":
            from clip_page import ClipsPage
            return ClipsPage(self.controller, self)
        if key == "Ideas":
            return TopicsPage(self.controller, self)
        if key == "Channel":
            return ChannelPage(self.controller, self)
        if key == "Grow":
            return GrowPage(self.controller, self)
        if key == "Crew":
            return CrewPage(self.controller, self)
        if key == "Settings":
            return SettingsPage(self.controller, self)
        # Every page the nav offers is built above. If NAV ever gains a key
        # without one, the window says which wire is missing rather than
        # painting a card that pretends to work.
        w, body = page_shell("workspace", label,
                             "This page has no controls wired up yet.", [])
        sa, col = scroll_column()
        body.addWidget(sa, 1)
        col.addWidget(make_card(
            label, f"NAV carries the key \"{key}\" but _build_page has no "
                   "builder for it.",
            "Nothing is hidden here: the wiring is missing, not the feature."))
        return w

    def closeEvent(self, event):
        clips = self._page_for_key.get("Clips")
        if clips is not None and not clips.prepare_close():
            event.ignore()
            return
        super().closeEvent(event)

    def set_status_text(self, text):
        self._status.setText(text)

    def go_settings(self, section="accounts"):
        self._go(len(NAV) - 1, "Settings")
        try:
            self._page_for_key["Settings"]._show(section)
        except Exception:  # noqa: BLE001
            pass

    def _on_busy(self, busy):
        self._busy = bool(busy)
        self._side_state.setText("Rendering" if busy else "Idle")
        self._refresh_side()
        if not busy:
            self._dot.setPixmap(I.pixmap("dot", 8, T.SUCCESS))
            self._side_meta.setText("last run finished")
            QtCore.QTimer.singleShot(2600, self._idle_dot)
        else:
            self._side_meta.setText("streaming to the Activity card")
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()

    def _idle_dot(self):
        if not self._busy:
            self._dot.setPixmap(I.pixmap("dot", 8, T.FAINT))

    def _tick(self):
        if not self._busy:
            self._pulse_timer.stop()
            return
        self._pulse += 1
        col = T.ACCENT if self._pulse % 2 else T.ACCENT_PRESSED
        self._dot.setPixmap(I.pixmap("dot", 8, col))

    def _refresh_side(self):
        """The sidebar card, read from the files it already writes. Never
        starts a run, a scout or a probe -- the same rule every page follows on
        the way in."""
        try:
            _pl = C.today_plan()
            if str(_pl.get("kind") or "") == "empty":
                self._side_next.setText("nothing on the shelf")
            else:
                _t = str(_pl.get("topic") or "").strip() or "top of the shelf"
                _lane = str(_pl.get("lane") or "").strip() or "auto"
                _hold = C.plan_hold_note(_pl)
                self._side_next.setText(
                    f"{_lane} · " + (_t[:32] + "…" if len(_t) > 32 else _t)
                    + (f" \u2014 {_hold}" if _hold else ""))
        except Exception:  # noqa: BLE001
            self._side_next.setText("not read yet")
        try:
            _lp, _lt, _lid = C.last_ship()
            if not _lp:
                self._side_last.setText("nothing shipped")
            else:
                _n = str(_lt or "").strip() or os.path.splitext(
                    os.path.basename(_lp))[0]
                _when = ""
                try:
                    import datetime as _dtS
                    _when = _dtS.datetime.fromtimestamp(
                        os.path.getmtime(_lp)).strftime("%H:%M")
                except Exception:  # noqa: BLE001
                    _when = ""
                self._side_last.setText(
                    (_n[:28] + "…" if len(_n) > 28 else _n)
                    + (f" · {_when}" if _when else ""))
        except Exception:  # noqa: BLE001
            self._side_last.setText("not read yet")

    def _go(self, idx, key):
        self._refresh_side()
        self._stack.setCurrentIndex(idx)
        for k, b in self._nav_btns.items():
            on = (k == key)
            b.setProperty("active", "true" if on else "false")
            b.setIcon(I.icon(self._nav_icons[k], 16,
                             T.INK if on else T.MUTED))
            _repolish(b)
            m = self._nav_marks[k]
            m.setProperty("active", "true" if on else "false")
            _repolish(m)
        # A page that can answer "what is true right now" answers it on the way
        # in. Two pages used to be refreshed and the rest showed whatever was
        # on screen when the app opened, so Ideas kept saying "Scout first" and
        # Crew kept an idle badge while a shift was running. File reads only:
        # no page refresh may start a scout, a render or a probe beyond the
        # account probe Channel already owns.
        page = self._page_for_key.get(key)
        fn = getattr(page, "refresh", None)
        if callable(fn):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                self.set_status_text(f"{key} page could not refresh: {e}")


def build_app():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    app.setApplicationName("JOJO Studio")
    app.setStyleSheet(qss())
    return app


def _boot_proc_guard():
    """The child-process hygiene the Tk entry point always ran on start.

    A failed ffmpeg used to raise an OS popup that blocked the whole render
    queue, and stale ffmpeg from a killed render kept holding the output files.
    That protection lived in app.py's import block, so moving the entry point
    has to carry it across or the UI fix quietly costs the product real
    behaviour.
    """
    try:
        from proc import silence_popups, reap_stale_workers
        silence_popups()
        try:
            from proc import silence_consoles
            silence_consoles()  # moviepy/ffmpeg cmd flashes per cut
        except Exception:  # noqa: BLE001
            pass

        def _reap():
            # Powershell scan takes seconds, so it runs beside the window,
            # never ahead of it.
            try:
                reap_stale_workers()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=_reap, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass


def _crash_dump():
    """Leave the traceback where a person can read it.

    pythonw has no console, so an exception raised while building the window
    vanishes unless it is written down -- which is why buyers were told
    "install the packages" while the real reason was a missing file.
    """
    import traceback
    try:
        with open("run_error.txt", "a", encoding="utf-8") as f:
            f.write("\n=== JOJO Studio crashed on start ===\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


def main():
    _boot_proc_guard()
    try:
        app = build_app()
        w = Studio()
    except BaseException:
        _crash_dump()
        raise
    w.show()
    w._fit_report("shown")
    QtCore.QTimer.singleShot(1400, lambda: w._fit_report("settled"))
    if len(sys.argv) > 2 and sys.argv[1] == "--stress":
        _stress(app, w, sys.argv[2])
        return
    if len(sys.argv) > 2 and sys.argv[1] == "--shots":
        _shots(app, w, sys.argv[2])
        return
    # First-run: open the setup wizard only on a copy that cannot ship yet,
    # after the window is up, never blocking it.
    try:
        import wizard_qt
        QtCore.QTimer.singleShot(700, lambda: wizard_qt.maybe_open(w))
    except Exception:  # noqa: BLE001
        pass
    sys.exit(app.exec())


def _cycle(app, w, outdir, prefix, sizes=None):
    os.makedirs(outdir, exist_ok=True)
    n = 0
    for size in (sizes or [(1240, 848)]):
        w.resize(*size)
        app.processEvents()
        for idx in range(len(NAV)):
            w._go(idx, NAV[idx][0])
            for _ in range(6):
                app.processEvents()
            time.sleep(0.05)
            app.processEvents()
            w.grab().save(os.path.join(
                outdir, f"{prefix}{size[0]}x{size[1]}_{n:02d}_"
                        f"{NAV[idx][0]}.png"))
            n += 1
    return n


def _stress(app, w, outdir):
    n = 0
    for cycle in range(3):
        n += _cycle(app, w, outdir, f"c{cycle}_")
    print(f"stress: {n} switch screenshots -> {outdir}")
    w.close()


def _shots(app, w, outdir):
    n = _cycle(app, w, outdir, "s", sizes=[(1240, 848), (1080, 700)])
    print(f"shots: {n} page screenshots -> {outdir}")
    w.close()


if __name__ == "__main__":
    main()
