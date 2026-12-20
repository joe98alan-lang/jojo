"""JOJO Studio - modern desktop interface for the faceless video pipeline.

Run:  python app.py   (or double-click "JOJO Studio" on the Desktop)
"""
import os
import sys

# A desktop app is never a test suite. Measured 2026-12-18: Studio was
# restarted from a shell that still carried JOJO_TEST=1 from a suite run, and
# every failure the live machine then lived through was filed into the test
# sink instead of the ledger -- an instrument reading a sick machine as
# silent. Only a sandboxed run (one that moved the state dir, which is what
# run_tests.py does for every child) keeps the flag.
if not (os.environ.get("JOJO_STATE_DIR", "") or "").strip():
    os.environ.pop("JOJO_TEST", None)

# Qt is the shipped interface. Tk has no double-buffered backing store for
# child windows on Windows, which is what produced the page-frame duplication
# and flicker -- no amount of patching fixes that, so app_qt replaced it.
# This runs BEFORE the tkinter/customtkinter imports below, so a machine that
# has PySide6 but no customtkinter still opens. Existing launchers (the Desktop
# shortcut, the .bat files, the frozen Tesla exe) all point at app.py, so the
# handover needs no shortcut edits anywhere.
#   JOJO_UI=tk  forces the old Tk build for side-by-side comparison.
if __name__ == "__main__" and os.environ.get("JOJO_UI", "").lower() != "tk":
    try:
        import PySide6  # noqa: F401
    except ImportError:
        PySide6 = None
    if PySide6 is not None:
        import app_qt
        app_qt.main()
        raise SystemExit(0)

import asyncio
import io
import json
import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, filedialog
from pathlib import Path

import customtkinter as ctk

from content_gen import BRAND_HANDLE

BASE_DIR = Path(__file__).resolve().parent
os.chdir(BASE_DIR)  # all relative asset paths resolve from here
sys.path.insert(0, str(BASE_DIR))
try:
    from proc import silence_popups, reap_stale_workers
    silence_popups()  # failed child processes log+retry instead of OS popups
    try:
        from proc import silence_consoles
        silence_consoles()  # moviepy/ffmpeg cmd flashes per cut
    except Exception:  # noqa: BLE001
        pass

    def _boot_reap():
        # Stale ffmpeg reap = Powershell scan (~seconds). Fires alongside
        # window creation, never ahead of it: full eager UI, zero lazy
        # pop-in, result logged when done.
        try:
            _n = reap_stale_workers()
            if _n:
                print(f"Cleaned up {_n} stale render process(es).")
        except Exception:  # noqa: BLE001
            pass

    try:
        threading.Thread(target=_boot_reap, daemon=True).start()
    except Exception:  # noqa: BLE001
        pass
except Exception:  # noqa: BLE001
    pass

ctk.set_appearance_mode("dark")
try:
    # NOVA theme: single source for the desktop face (assets/nova-theme.json
    # mirrors the 8 locked tokens). A bad theme file must NEVER break boot
    # (proven: old platform-lists CTkFont format vs customtkinter 6.x
    # bricked every launch) — verify structure after load, else stock.
    import os as _osT
    _theme_fp = str(BASE_DIR / "assets" / "nova-theme.json")
    if _osT.path.exists(_theme_fp):
        ctk.set_default_color_theme(_theme_fp)
        try:
            from customtkinter.windows.widgets.theme.theme_manager import (
                ThemeManager as _TM)
            _cf = (_TM.theme or {}).get("CTkFont") or {}
            # Structure only: no font instantiation before the root window
            # exists ("too early" false-rejects good themes). Widget
            # creation is the real proof and happens at boot below.
            if not isinstance(_cf, dict) or "family" not in _cf:
                raise RuntimeError(
                    f"CTkFont malformed ({type(_cf).__name__})")
            # Backfill: any widget/key NOVA doesn't define falls back to
            # stock, so a partial theme can never KeyError boot (proven:
            # text_color_disabled, top_fg_color, button_length...). NOVA
            # wins everywhere it speaks; stock covers the silence.
            # CTkFont platform lists stay excluded (old format, bricked
            # boot on customtkinter 6.x — family/size/weight rule now).
            import json as _jsT
            import os as _osT2
            import customtkinter as _ctkT
            _stock_fp = _osT2.path.join(_osT2.path.dirname(
                _ctkT.__file__), "assets", "themes", "blue.json")
            _stock = _jsT.loads(open(_stock_fp, encoding="utf-8").read())
            _filled = 0
            for _w, _kv in _stock.items():
                if not isinstance(_kv, dict):
                    continue
                _nw = _TM.theme.get(_w)
                if not isinstance(_nw, dict):
                    continue
                for _k, _v in _kv.items():
                    if _k not in _nw:
                        if _w == "CTkFont" and _k in (
                                "macOS", "Windows", "Linux"):
                            continue
                        _nw[_k] = _v
                        _filled += 1
            if _filled:
                print(f"   Theme backfilled {_filled} stock key(s) "
                      f"under NOVA.")
        except Exception as _te:  # noqa: BLE001
            print(f"WARNING: nova-theme rejected ({_te}) — stock dark "
                  f"face instead. Fix assets/nova-theme.json.")
            try:
                ctk.set_default_color_theme("blue")
            except Exception:  # noqa: BLE001
                pass
except Exception:  # noqa: BLE001
    pass

OUTPUT_DIR = BASE_DIR / "output"
SETTINGS_FILE = BASE_DIR / "app_settings.json"
DRAFT_FILE = BASE_DIR / "draft.json"

# Money-channel scope: Fitness/Food/Movies/Stories cut — a money
# audience doesn't click gym meals or ghost stories. Motivation stays:
# wealth-mindset converts on money channels. Templates for cut niches
# sleep in code, harming nothing.
NICHES = ["Auto", "Finance", "Business", "Tech", "Motivation"]
# The lanes the machine can actually ship, in the order the director rotates
# them. app.py's list used to be hand-maintained next to director.NICHES, and
# the two had already drifted (Auto sat in the menu with no lane behind it;
# Fitness, Food, Movies, Stories existed in the writer with no menu entry).
try:
    from director import NICHES as _DIRECTOR_NICHES
    NICHES = [str(n) for n in _DIRECTOR_NICHES if n]
except Exception:  # noqa: BLE001
    pass

# Topic-box placeholders that name a real subject, not "your topic".
# _sync_topic_hint read self._NICHE_EXAMPLES, an attribute no version of this
# file ever defined, so the hint fell through the except and said nothing.
NICHE_EXAMPLES = {
    "Finance": "e.g. 3 ways to earn without showing your face",
    "Business": "e.g. the boring business that prints cash",
    "Tech": "e.g. the AI tool that replaces 4 hours a day",
    "Motivation": "e.g. the 2-minute rule that kills snoozing",
    "Fitness": "e.g. what 8,000 steps do in 30 days",
    "Food": "e.g. dinner under 3 dollars with 5 ingredients",
    "Movies": "e.g. the detail you missed in that one scene",
    "Stories": "e.g. the legend behind that haunted village",
    "Auto": "e.g. the tyre check that saves 400 dollars",
    "Travel": "e.g. the airport rule nobody tells first-timers",
    "Psychology": "e.g. why you forget names in 10 seconds",
    "History": "e.g. the road you drive on is 2,000 years old",
    "Sports": "e.g. the player they released at 15",
    "People": "e.g. the year before she became famous",
    "Animals": "e.g. the bird that navigates by magnetism",
    "Facts": "e.g. the object invented by a mistake",
    "Culture": "e.g. the calendar with thirteen months",
}
LOG_MAX_LINES = 4000
STAGES = ["Script", "Voice", "Clips", "Render", "Sound", "Merge", "Uploaded"]


def _enable_crisp_rendering():
    """Declare DPI awareness BEFORE any window exists for sharp text."""
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor v2
        except Exception:  # noqa: BLE001
            ctypes.windll.user32.SetProcessDPIAware()  # system-DPI fallback
    except Exception:  # noqa: BLE001
        pass


_enable_crisp_rendering()


def _mark_app_running() -> None:
    """Leave my pid so the phone portal knows I'm open (and never opens
    a second me). Stale locks die on their own via liveness check.
    Never raises."""
    try:
        (OUTPUT_DIR / ".app.pid").write_text(str(os.getpid()),
                                             encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _unmark_app_running() -> None:
    """Remove my pid lock on clean exit. Never raises."""
    try:
        _p = OUTPUT_DIR / ".app.pid"
        try:
            if _p.read_text(encoding="utf-8").strip() == str(os.getpid()):
                _p.unlink()
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        pass


def notify(title: str, message: str, raw: bool = False) -> bool:
    """Branded notification, per-OS (N-1). Windows: tray balloon, then
    plyer, then ToastManager. macOS: osascript UNNotification. Linux:
    libnotify notify-send. Nowhere-to-toast (sale SSH box, headless):
    silent log fallback — documented, never a silent Mac.
    Messages pass through the friendly translator — toasts speak human.
    raw=True skips translation (codes stay codes, for ?raw=1 callers).
    Returns True when a bell actually rang (Q-1); total failure logs
    to .errors.jsonl and returns False — the UI badges it, never
    assumes. Never raises."""
    if not raw:
        try:
            from studio_agents import friendly as _frN
            message = _frN(message)
        except Exception:  # noqa: BLE001
            pass
    import sys as _sysN
    _plat = _sysN.platform
    if _plat == "win32":
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:  # noqa: BLE001
            pass
        try:  # tray balloon carries the mascot icon, never says "python"
            tray = getattr(notify, "_tray", None)
            if tray is not None:
                tray.notify(message, title)
                return True
        except Exception:  # noqa: BLE001
            pass
        try:
            from plyer import notification
            icon = str(BASE_DIR / "assets" / "app.ico")
            notification.notify(title=title, message=message,
                                app_name="JOJO Studio", app_icon=icon,
                                timeout=10)
            return True
        except Exception:  # noqa: BLE001
            pass
        try:  # fallback: built-in Windows toast via PowerShell, no packages
            import subprocess
            safe_t = title.replace('"', "").replace("'", "")
            safe_m = message.replace('"', "").replace("'", "")
            ps = (
                "try { Add-Type -AssemblyName System.Runtime.WindowsRuntime } catch {}; "
                "$xml = \"<toast><visual><binding template='ToastGeneric'>"
                "<text>" + safe_t + "</text><text>" + safe_m + "</text>"
                "</binding></visual></toast>\"; "
                "$doc = New-Object Windows.Data.Xml.Dom.XmlDocument; "
                "$doc.LoadXml($xml); "
                "$toast = New-Object Windows.UI.Notifications.ToastNotification $doc; "
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("
                "'JOJO Studio').Show($toast)"
            )
            _r = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps],
                capture_output=True, timeout=20,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    elif _plat == "darwin":
        try:  # macOS: UNNotification via osascript, no packages.
            import subprocess as _spM
            _t = str(title or "").replace('"', "")
            _m = str(message or "").replace('"', "")
            _r = _spM.run(
                ["osascript", "-e",
                 f'display notification "{_m}" with title "{_t}"'],
                capture_output=True, timeout=15)
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    else:
        try:  # Linux: libnotify, no packages.
            import subprocess as _spL
            _r = _spL.run(
                ["notify-send", "JOJO Studio",
                 f"{title}: {message}"],
                capture_output=True, timeout=15)
            if _r.returncode == 0:
                return True
        except Exception:  # noqa: BLE001
            pass
    # Silent log fallback: nowhere rang. Logged, returned False —
    # the caller badges it (status bell-with-slash), never assumes.
    try:
        from safe_state import append_jsonl as _ajN
        _ajN(str(OUTPUT_DIR / ".errors.jsonl"),
             {"at": __import__("datetime").datetime.now().isoformat(
                 timespec="seconds"),
              "where": "notify", "bell": "unrung",
              "title": str(title or "")[:80],
              "platform": _plat}, bound=200)
    except Exception:  # noqa: BLE001
        pass
    return False


def notify_status(status_set, title: str, message: str,
                  status_text: str = "") -> bool:
    """notify + status line: say out loud whether the desktop alert
    actually fired, because a silent notification is indistinguishable
    from a finished job. Returns the ring."""
    try:
        _rang = bool(notify(title, message))
    except Exception:  # noqa: BLE001
        _rang = False
    try:
        _mark = "Alert sent: " if _rang else "Logged only: "
        status_set(_mark + (status_text or message))
    except Exception:  # noqa: BLE001
        pass
    return _rang


def open_file(path: str) -> None:
    """Open a file/folder with the OS default app. Windows/macOS/Linux.
    One answer for all three lives in proc.open_path; this stays as the
    name the rest of this file already calls."""
    from proc import open_path
    open_path(path)


class LogWriter(io.TextIOBase):
    def __init__(self, q: queue.Queue, logfile: str = ""):
        self.q = q
        self.logfile = logfile

    def write(self, s):
        if s:
            self.q.put(s)
            if self.logfile:
                try:
                    with open(self.logfile, "a", encoding="utf-8",
                              errors="replace") as f:
                        f.write(s)
                except Exception:  # noqa: BLE001
                    pass
        return len(s)

    def flush(self):
        pass


class FriendlyVar(tk.StringVar):
    """Status-line text speaks human: every set() passes through the
    friendly translator. Q-2: the raw code rides along (self.code +
    get_raw()) — kind words on screen, grep-ability intact, same law
    as toast raw mode. Never raises out of set()."""

    def set(self, value):
        try:
            self.code = str(value or "")
        except Exception:  # noqa: BLE001
            pass
        try:
            from studio_agents import friendly as _frS
            value = _frS(value)
        except Exception:  # noqa: BLE001
            pass
        try:
            super().set(value)
        except Exception:  # noqa: BLE001
            pass

    def get_raw(self) -> str:
        """The untranslated code last set. Never raises."""
        try:
            return str(getattr(self, "code", "") or "")
        except Exception:  # noqa: BLE001
            return ""


class ToolTip:
    """Simple tooltip for CTk widgets. Shows on hover, hides on leave."""
    def __init__(self, widget, text: str, delay: int = 500):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip_window = None
        self.after_id = None
        widget.bind("<Enter>", self._on_enter)
        widget.bind("<Leave>", self._on_leave)
        widget.bind("<ButtonPress>", self._on_leave)
    
    def _on_enter(self, event=None):
        self.after_id = self.widget.after(self.delay, self._show)
    
    def _on_leave(self, event=None):
        if self.after_id:
            self.widget.after_cancel(self.after_id)
            self.after_id = None
        self._hide()
    
    def _show(self):
        if self.tip_window:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip_window = ctk.CTkToplevel(self.widget)
        self.tip_window.wm_overrideredirect(True)
        self.tip_window.wm_geometry(f"+{x}+{y}")
        self.tip_window.attributes("-topmost", True)
        label = ctk.CTkLabel(self.tip_window, text=self.text,
                             font=FONT_SMALL,
                             text_color=INK, padx=S_8, pady=S_4,
                             fg_color=RAISED, corner_radius=R_CTRL,
                             text_color_disabled=FAINT)
        label.pack()
        # Auto-hide after 5 seconds
        self.widget.after(5000, self._hide)
    
    def _hide(self):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


# ============================================================
# Design tokens live in theme.py — one file, four surfaces, four text
# levels, one 4pt grid. tools/style_guard.py fails the build if a literal
# colour, size, radius or pad is typed into this file again.
# ============================================================
from theme import *  # noqa: F401,F403
from theme import (  # explicit, so the names below are not shadowed by star
    CANVAS, SIDEBAR, SURFACE, RAISED, OVERLAY, HOVER, HAIRLINE,
    HAIRLINE_STRONG, INK, BODY, MUTED, FAINT,
    ACCENT, ACCENT_HOVER, ACCENT_PRESSED, ACCENT_SOFT, ON_ACCENT,
    PRIMARY, PRIMARY_HOVER, PRIMARY_PRESSED, ON_PRIMARY,
    SUCCESS, SUCCESS_BG, WARNING, WARNING_BG, DANGER, DANGER_BG,
    DANGER_BORDER, INFO, INFO_BG, DISABLED_BG, DISABLED_TEXT,
    FONT_FAMILY, MONO_FAMILY, FONT_DISPLAY, FONT_H1, FONT_BODY,
    FONT_BODY_BOLD, FONT_SMALL, FONT_CAPTION, FONT_EYEBROW, FONT_STAT,
    FONT_MONO, FONT_MONO_SMALL,
    S_2, S_4, S_8, S_12, S_16, S_20, S_24, S_32, S_40,
    CARD_PAD_X, CARD_PAD_Y, CARD_GAP, ROW_GAP, PAGE_PAD_X, PAGE_PAD_Y,
    CONTENT_MAX, FIELD_MAX, RAIL_W, SIDEBAR_WIDTH, TOPBAR_H, FOOTER_H,
    R_CTRL, R_CARD, R_MODAL, R_PILL, H_SM, H_MD, H_LG, H_HERO,
    WINDOW_MIN_W, WINDOW_MIN_H,
)

# ============================================================
# Helper widgets (module level, never raise)
# ============================================================
def jcard(parent, accent=False):
    """Card frame with optional accent border.

    width/height 0 because CTkFrame defaults to 200x200 and draws that as a
    request through its background canvas: every card on every page asked for
    200px of height whatever sat inside it, so a two-line summary shipped
    with a third of the card empty. Zero means 'be the content'.
    """
    try:
        return ctk.CTkFrame(parent, width=0, height=0, fg_color=SURFACE,
                            border_width=1,
                            border_color=ACCENT if accent else HAIRLINE,
                            corner_radius=R_CARD)
    except Exception as e:  # noqa: BLE001
        _jlog("jcard", e)
        return ctk.CTkFrame(parent, fg_color=SURFACE)


# One dict per style, and the dict is the ONLY place a colour is decided.
# jbtn used to write the colours inline in seven branches and then splat the
# caller's kwargs on top of them: a call that passed text_color (the example
# topic chips did) hit "got multiple values for keyword argument", the bare
# except swallowed it, and the fallback built an unthemed CTkButton -- five
# stock-blue pills sitting in the middle of a dark screen.
_JBTN_STYLES = {
    "primary": dict(fg_color=PRIMARY, hover_color=PRIMARY_HOVER,
                    border_width=0, text_color=ON_PRIMARY, _bold=True),
    "accent": dict(fg_color=ACCENT, hover_color=ACCENT_HOVER,
                   border_width=0, text_color=ON_ACCENT, _bold=True),
    "secondary": dict(fg_color=RAISED, hover_color=OVERLAY,
                      border_width=0, text_color=INK, _bold=False),
    "ghost": dict(fg_color="transparent", hover_color=HOVER,
                  border_width=0, text_color=BODY, _bold=False),
    "outline": dict(fg_color="transparent", hover_color=HOVER,
                    border_width=1, border_color=HAIRLINE_STRONG,
                    text_color=BODY, _bold=False),
    "danger": dict(fg_color=DANGER_BG, hover_color=DANGER_HOVER,
                   border_width=1, border_color=DANGER_BORDER,
                   text_color=DANGER, _bold=False),
    "disabled": dict(fg_color=DISABLED_BG, hover_color=DISABLED_BG,
                     border_width=0, text_color=DISABLED_TEXT,
                     state="disabled", _bold=False),
}


def jbtn(parent, text, style, command, height=H_LG, **kw):
    """Button. Every style sets all four states; none of them falls through
    to customtkinter's stock blue, which is how unstyled widgets used to
    appear in the middle of a dark screen.

    A caller may override any of them (``fg_color=``, ``font=``, ``state=``)
    and the override wins -- merging the dicts instead of passing the same
    keyword twice is what keeps an override from becoming a silent blue.
    """
    st = _JBTN_STYLES.get(style)
    if st is None:
        _jlog(f"jbtn {text!r} unknown style={style!r}", ValueError("style"))
        st = _JBTN_STYLES["outline"]
    st = dict(st)
    _bold = st.pop("_bold")
    props = dict(text=text, command=command, height=height,
                 corner_radius=R_CTRL, anchor="center",
                 font=FONT_BODY_BOLD if _bold else FONT_BODY)
    props.update(st)
    props.update(kw)
    try:
        return ctk.CTkButton(parent, **props)
    except Exception as e:  # noqa: BLE001
        # Only a value customtkinter itself rejects can reach here. Fall back
        # to a themed button, never to the library default.
        _jlog(f"jbtn {text!r} style={style!r}", e)
        return ctk.CTkButton(parent, text=text, command=command,
                             height=height, fg_color=RAISED,
                             hover_color=OVERLAY, border_width=0,
                             text_color=INK, font=FONT_BODY)


def jbadge(parent, text, kind="neutral"):
    """Status badge: text on its own tinted ground, never a bare hue."""
    try:
        colors = {
            "ok": (SUCCESS, SUCCESS_BG),
            "warn": (WARNING, WARNING_BG),
            "err": (DANGER, DANGER_BG),
            "info": (INFO, INFO_BG),
            "neutral": (MUTED, RAISED),
        }
        fg, bg = colors.get(kind, colors["neutral"])
        return ctk.CTkLabel(parent, text=text, text_color=fg, fg_color=bg,
                            font=FONT_CAPTION, corner_radius=R_PILL,
                            padx=S_12, pady=S_2)
    except Exception as e:  # noqa: BLE001
        _jlog("jbadge", e)
        return ctk.CTkLabel(parent, text=text)


def jbadge_set(badge, text, kind="neutral"):
    """Repaint an existing badge. Callers used to hand-paste the colour pair
    and got it wrong (a green 'Connected' on a red ground)."""
    try:
        _map = {"ok": (SUCCESS, SUCCESS_BG), "warn": (WARNING, WARNING_BG),
                "err": (DANGER, DANGER_BG), "info": (INFO, INFO_BG),
                "neutral": (MUTED, RAISED)}
        fg, bg = _map.get(kind, _map["neutral"])
        badge.configure(text=text, text_color=fg, fg_color=bg)
    except Exception as e:  # noqa: BLE001
        _jlog("jbadge_set", e)


def jeyebrow(parent, text):
    """The 10px uppercase label above a section. Tk cannot letter-space, so
    the separation comes from case + weight + the faintest text level."""
    return jlabel(parent, str(text).upper(), "eyebrow")


def jdivider(parent, vertical=False):
    f = ctk.CTkFrame(parent, fg_color=HAIRLINE, corner_radius=0)
    if vertical:
        f.configure(width=1)
    else:
        f.configure(height=1)
    return f


def jrow(parent, pack=True):
    """A horizontal line of controls. Rows are the reason the old pages
    looked ragged: buttons were given fixed widths (140/130/110 in one row),
    so the row never lined up. Put buttons in a jrow with no width and they
    size to their words, which is what a real toolbar looks like."""
    r = ctk.CTkFrame(parent, width=0, height=0, fg_color="transparent")
    if pack:
        r.pack(fill="x")
    return r


def jsection(card, title, hint=None, right=None):
    """Standard card header: title on the left, optional action on the right,
    optional one-line hint underneath. Returns the header frame.
    """
    head = ctk.CTkFrame(card, width=0, height=0, fg_color="transparent")
    head.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
    lbl = jlabel(head, title, "h1")
    lbl.pack(side="left")
    if right is not None:
        right.pack(side="right")
    if hint:
        jlabel(card, hint, "muted", fit=True).pack(
            anchor="w", padx=CARD_PAD_X, pady=(S_2, 0))
    return head


def jfield(card, label, control, hint=None, width=FIELD_MAX):
    """Label-over-input, the unit every settings screen is made of."""
    wrap = ctk.CTkFrame(card, width=0, height=0, fg_color="transparent")
    wrap.pack(anchor="w", fill="x", padx=CARD_PAD_X, pady=S_4)
    if label:
        jlabel(wrap, label, "caption").pack(anchor="w", pady=(S_4, S_2))
    if width:
        try:
            control.configure(width=width)
        except Exception:  # noqa: BLE001
            pass
    control.pack(anchor="w", fill="x")
    if hint:
        jlabel(wrap, hint, "faint", fit=True).pack(anchor="w", pady=(S_2, 0))
    return wrap


def jstat(parent, value, caption, delta=None, tone=None):
    """A number, its unit, and optionally how it moved.

    RAISED ground: a stat sits inside a SURFACE card, so it has to be one
    step up the ladder or the tile border is the only thing separating them.
    """
    box = ctk.CTkFrame(parent, width=0, height=0, fg_color=RAISED,
                       border_width=1, border_color=HAIRLINE,
                       corner_radius=R_CARD)
    v = jlabel(box, str(value), "stat")
    box.value_label = v
    v.pack(anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
    c = jlabel(box, str(caption).upper(), "eyebrow")
    c.pack(anchor="w", padx=CARD_PAD_X, pady=(0, S_2))
    if delta is not None:
        _col = tone or (SUCCESS if str(delta).startswith("+") else DANGER)
        d = jlabel(box, str(delta), "small")
        d.configure(text_color=_col)
        d.pack(anchor="w", padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
    else:
        box.configure(height=0)
        c.pack_configure(pady=(0, CARD_PAD_Y))
    return box


def jempty(parent, title, hint, action=None, command=None):
    """The state a page is in before it has anything to show. Most of this
    app's pages shipped a blank grey box instead."""
    box = ctk.CTkFrame(parent, width=0, height=0, fg_color="transparent")
    jlabel(box, title, "h1").pack(anchor="w")
    jlabel(box, hint, "muted", fit=True).pack(anchor="w", pady=(S_4, S_8))
    if action and command:
        jbtn(box, action, "outline", command, height=H_MD).pack(anchor="w")
    return box


def jpage(host, title, subtitle=None, eyebrow=None, actions=None):
    """The page shell: eyebrow, title, one-line subtitle, an action slot on
    the right, then a column every page furniture packs into.

    Pages used to pack their cards straight into the scrollable frame, so a
    one-line API key stretched to 1,450px across the window and the whole app
    read as a web form. The width problem is fixed where it actually shows —
    jfield caps the input, jsplit caps the columns — because a pixel-capped
    column in Tk needs pack_propagate(False), which collapses the height of
    anything inside it.
    Returns (outer, column).
    """
    outer = ctk.CTkFrame(host, width=0, height=0, fg_color="transparent")
    outer.pack(fill="x", pady=(PAGE_PAD_Y, PAGE_PAD_Y))
    col = ctk.CTkFrame(outer, width=0, height=0, fg_color="transparent")
    col.pack(fill="x")
    head = ctk.CTkFrame(col, width=0, height=0, fg_color="transparent")
    head.pack(fill="x", pady=(0, CARD_GAP))
    if actions:
        bar = jrow(head, pack=False)
        bar.pack(side="right", anchor="ne")
        for a in actions:
            a.pack(side="left", padx=(S_8, 0))
    left = ctk.CTkFrame(head, width=0, height=0, fg_color="transparent")
    left.pack(side="left", fill="x", expand=True)
    if eyebrow:
        jeyebrow(left, eyebrow).pack(anchor="w", pady=(0, S_4))
    jlabel(left, title, "title").pack(anchor="w")
    if subtitle:
        jlabel(left, subtitle, "muted", fit=True).pack(
            anchor="w", pady=(S_4, 0))
    return outer, col


def jsplit(col, main_weight=3, rail_weight=2):
    """Two columns: the work on the left, the context on the right.

    main is the reading column; rail is capped at RAIL_W so a summary card
    never competes with the form for width.

    Below the width where both columns fit side by side they stack, main on
    top. Squeezing them instead put the rail past the right edge of the window
    at the smallest size the app allows -- "Generate video" hung off the screen
    and the Last video card printed "refilling fo". A page that is long is
    scrollable; a page that is wide is broken.
    """
    grid = ctk.CTkFrame(col, width=0, height=0, fg_color="transparent")
    grid.pack(fill="both", expand=True)
    main = ctk.CTkFrame(grid, width=0, height=0, fg_color="transparent")
    rail = ctk.CTkFrame(grid, width=0, height=0, fg_color="transparent")
    _need = 420 + RAIL_W + S_16
    _state = {}

    def _lay(_e=None):
        try:
            phys = int(grid.winfo_width())
            if phys < 8:
                return
            try:
                logical = int(grid._reverse_widget_scaling(phys))
            except Exception:  # noqa: BLE001
                logical = phys
            stacked = logical < _need
        except Exception:  # noqa: BLE001
            return
        if _state.get("stacked") == stacked:
            return
        _state["stacked"] = stacked
        if stacked:
            grid.grid_columnconfigure(0, weight=1, minsize=0)
            grid.grid_columnconfigure(1, weight=0, minsize=0)
            grid.grid_rowconfigure(0, weight=0)
            grid.grid_rowconfigure(1, weight=0)
            main.grid(row=0, column=0, sticky="nsew")
            rail.grid(row=1, column=0, sticky="nsew", pady=(CARD_GAP, 0))
        else:
            grid.grid_columnconfigure(0, weight=main_weight, minsize=420)
            grid.grid_columnconfigure(1, weight=0, minsize=RAIL_W)
            grid.grid_rowconfigure(0, weight=1)
            grid.grid_rowconfigure(1, weight=0, minsize=0)
            main.grid(row=0, column=0, sticky="nsew", padx=(0, S_16))
            rail.grid(row=0, column=1, sticky="nsew")

    grid.bind("<Configure>", _lay)
    grid.after(60, _lay)
    _lay()
    return main, rail


def jentry(parent, placeholder="", **kw):
    try:
        # Handle 'variable' kwarg by converting to 'textvariable' for CTkEntry
        if 'variable' in kw:
            kw['textvariable'] = kw.pop('variable')
        kw.setdefault("height", H_LG)
        kw.setdefault("corner_radius", R_CTRL)
        kw.setdefault("border_width", 1)
        kw.setdefault("border_color", HAIRLINE)
        kw.setdefault("fg_color", CANVAS)
        kw.setdefault("text_color", INK)
        kw.setdefault("placeholder_text_color", FAINT)
        kw.setdefault("font", FONT_BODY)
        return ctk.CTkEntry(parent, placeholder_text=placeholder, **kw)
    except Exception as e:  # noqa: BLE001
        _jlog("jentry", e)
        return ctk.CTkEntry(parent, placeholder_text=placeholder, **kw)


def jsecret(parent, placeholder=""):
    """Password box plus a Show toggle, as a row the caller packs.

    A key you can never read back is a key you cannot check for the stray
    space or truncated paste that made it fail in the first place.
    """
    row = ctk.CTkFrame(parent, fg_color="transparent", width=0, height=0)
    ent = jentry(row, placeholder=placeholder, show="*")
    ent.pack(side="left", fill="x", expand=True)
    _st = {"on": False}

    def _flip():
        _st["on"] = not _st["on"]
        try:
            ent.configure(show="" if _st["on"] else "*")
            _btn.configure(text="Hide" if _st["on"] else "Show")
        except Exception as e:  # noqa: BLE001
            _jlog("jsecret", e)

    _btn = jbtn(row, "Show", "ghost", _flip, height=H_LG, width=76)
    _btn.pack(side="right", padx=(S_8, 0))
    return row, ent


def _jlog(what, exc):
    """A helper that silently falls back builds a default-styled blue button
    into a dark orange app, and nobody ever finds out why. Log the rejected
    arguments, then still hand back a widget."""
    try:
        with open("run_error.txt", "a", encoding="utf-8") as f:
            f.write(f"[ui-helper] {what}: {exc}\n")
    except Exception:  # noqa: BLE001
        pass


def _install_stamp():
    """The version and build date the installer recorded, or the truth.

    The License card used to read "Version v8", typed by hand: it was wrong
    the day it was written and nothing could ever notice.
    """
    try:
        lines = (Path(BASE_DIR) / "TESLA-BUILD.txt").read_text(
            encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ("(source copy)", "running from files that were not installed "
                                 "by the JOJO setup")
    ver = ""
    built = ""
    for ln in lines:
        if ln.startswith("JOJO TESLA"):
            ver = ln.split()[-1]
        elif ln.startswith("built "):
            built = ln[len("built "):].strip()
    if not ver:
        return ("(source copy)", "no TESLA-BUILD.txt next to these files")
    return ("v" + ver, "built " + built + " by the JOJO setup")


def jmenu(parent, values, variable=None, **kw):
    """One-piece dropdown. CTkComboBox draws its arrow as a separate light
    square bolted onto the field and keeps an unmapped dropdown canvas that
    lands on top of whatever sits above the field, so every menu on the Make
    page had a ghost outline behind its label. OptionMenu is a single widget.

    Same merge rule as jbtn: the theme is the default, a caller keyword wins,
    and the two are never passed to the widget twice.
    """
    kw.setdefault("height", H_LG)
    kw.setdefault("corner_radius", R_CTRL)
    kw.setdefault("width", 0)
    props = dict(fg_color=RAISED, button_color=RAISED,
                 button_hover_color=OVERLAY,
                 dropdown_fg_color=SURFACE,
                 dropdown_hover_color=HOVER,
                 dropdown_text_color=INK,
                 text_color=INK, font=FONT_BODY)
    props.update(kw)
    try:
        return ctk.CTkOptionMenu(parent, values=list(values) or ["-"],
                                 variable=variable, **props)
    except Exception as e:  # noqa: BLE001
        _jlog("jmenu", e)
        return ctk.CTkOptionMenu(parent, values=list(values) or ["-"],
                                 variable=variable,
                                 fg_color=RAISED, button_color=RAISED,
                                 button_hover_color=OVERLAY,
                                 dropdown_fg_color=SURFACE,
                                 dropdown_hover_color=HOVER,
                                 dropdown_text_color=INK,
                                 text_color=INK, font=FONT_BODY,
                                 height=H_LG, corner_radius=R_CTRL, width=0)


def jlabel(parent, text="", kind="body", textvariable=None, **kw):
    """The only label in the product. `kind` picks a size AND a text level —
    that pairing is what makes a screen read as designed instead of typed.

    Old call sites use the names "h3" and "big"; they still work, mapped onto
    the current scale, so no page has to be rewritten in one pass.
    """
    fonts = {
        "title": FONT_DISPLAY,
        "h1": FONT_H1,
        "h3": FONT_H1,          # legacy name for a card header
        "eyebrow": FONT_EYEBROW,
        "caption": FONT_CAPTION,
        "faint": FONT_CAPTION,
        "small": FONT_SMALL,
        "muted": FONT_SMALL,
        "body": FONT_BODY,
        "bold": FONT_BODY_BOLD,
        "big": FONT_STAT,
        "stat": FONT_STAT,
        "mono": FONT_MONO,
        "mono_small": FONT_MONO_SMALL,
    }
    colors = {
        "title": INK,
        "h1": INK,
        "h3": INK,
        "eyebrow": FAINT,
        "caption": MUTED,
        "faint": FAINT,
        "small": MUTED,
        "muted": MUTED,
        "body": BODY,
        "bold": INK,
        "big": INK,
        "stat": INK,
        "mono": BODY,
        "mono_small": MUTED,
    }
    # fit=<pad> asks the label to re-wrap itself to its parent's real width;
    # see jfit. Popped here so CTkLabel never sees an unknown argument.
    _fit = kw.pop("fit", None)
    if _fit is None and kind in ("muted", "body", "bold", "faint",
                                 "caption", "small"):
        # Sentence-length copy wraps by default. A fixed wraplength was chosen
        # for one window size and every other size got the wrong one, which is
        # how "Do not resell, rent, sublicense..." printed as
        # "Do not resell, rent, subli" at the smallest window the app allows.
        _fit = 0
    _font = kw.pop("font", None) or fonts.get(kind, fonts["body"])
    _color = kw.pop("text_color", None) or colors.get(kind, colors["body"])
    kw.setdefault("justify", "left")
    try:
        if textvariable is not None:
            _lbl = ctk.CTkLabel(parent, text="", font=_font,
                                text_color=_color,
                                textvariable=textvariable, **kw)
        else:
            _lbl = ctk.CTkLabel(parent, text=text, font=_font,
                                text_color=_color, **kw)
        if _fit is not None:
            jfit(_lbl, parent, pad=0 if _fit is True else int(_fit))
        return _lbl
    except Exception as e:  # noqa: BLE001
        _jlog(f"jlabel kind={kind!r}", e)
        if textvariable is not None:
            return ctk.CTkLabel(parent, textvariable=textvariable, **kw)
        return ctk.CTkLabel(parent, text=text, **kw)


def jfit(label, host, pad=0, minimum=72):
    """Wrap a label to the width its parent is actually given.

    A fixed wraplength is the reason body copy clipped on a small window and
    broke into ragged two-word lines on a wide one: the number was chosen for
    one size and every other size got the wrong one.

    The parent is a bad ruler, though, and that is what hung Settings >
    Privacy: update() never returned because the width swung 484 <-> 962 every
    180ms forever (measured in scratch/probe_fit.py). The page column is a grid
    cell whose cap is a *minsize*, Tk has no max-width, and a label that is not
    packed fill=x is exactly as wide as the text it holds -- so an unwrapped
    sentence pushes the column from 1097 to 1598, the wider column asks for a
    wider wrap, and the label measures its own answer.

    Within one window size the wrap therefore only ever shrinks: the capped
    reading is the true one and always arrives, so the loop lands on it in two
    passes. Only the toplevel is wide enough to be allowed to widen it again,
    because no child can move it.
    """
    def _on(event=None):
        try:
            phys = int(host.winfo_width())
            # The slave's own packing is part of the room it is given. A label
            # packed padx=CARD_PAD_X inside a 742px card has 702 of it, and
            # wrapping to the full 742 cut the tail of the sentence. pack/grid
            # padx is device pixels -- Tk does not scale it -- so subtract it
            # before the width is turned back into logical units.
            try:
                _m = label.winfo_manager()
                _pd = (label.pack_info() if _m == "pack"
                       else label.grid_info() if _m == "grid"
                       else {}).get("padx", 0)
                if isinstance(_pd, (tuple, list)):
                    phys -= int(_pd[0]) + int(_pd[1])
                elif _pd not in (None, ""):
                    # A single value is symmetric: pack padx=22 costs 44.
                    phys -= 2 * int(_pd)
            except Exception:  # noqa: BLE001
                pass
            # CTkLabel grids its own tkinter label with padx equal to the
            # corner radius, so the widget is wider than the text inside it by
            # twice that. Wrapping to the full room made the label ask for
            # more than the packer had left and the tail of the line was cut
            # ("...every video and pos" for "and posts").
            try:
                phys -= 2 * int(float(label._label.grid_info()
                                      .get("padx", 0) or 0))
            except Exception:  # noqa: BLE001
                pass
            if phys < 8:
                return
            # winfo reports device pixels; CTkLabel.configure(wraplength=N)
            # multiplies N by the DPI scale before it reaches the tkinter
            # label inside. Handing it the raw pixel width asked for a wrap
            # 25% wider than the widget on this 125% laptop, so the text ran
            # off the card edge and cut mid-word instead of wrapping.
            try:
                avail = int(label._reverse_widget_scaling(phys))
            except Exception:  # noqa: BLE001
                avail = phys
            w = avail - pad
            if w < minimum:
                return
            try:
                top = int(label.winfo_toplevel().winfo_width())
            except Exception:  # noqa: BLE001
                top = -1
            if top != getattr(label, "_jfit_top", None):
                label._jfit_top = top        # the window moved: re-learn
                label._jfit_w = 1 << 30
            if w >= int(getattr(label, "_jfit_w", 1 << 30)) - 2:
                return                       # growing = measuring itself
            label._jfit_w = w
            label.configure(wraplength=w)
        except Exception:  # noqa: BLE001
            pass

    def _remap(_e=None):
        try:
            # A hidden page stops getting Configure events, so the width it
            # reports on the way back is the one it had before being hidden.
            # Re-learn instead of trusting the old answer.
            label._jfit_w = 1 << 30
            label.after(30, _on)
        except Exception:  # noqa: BLE001
            pass
    try:
        host.bind("<Configure>", _on, add="+")
        label.bind("<Map>", _remap, add="+")
        label.after(80, _on)
    except Exception:  # noqa: BLE001
        pass
    return label


def jcheckbox(parent, text, variable, **kw):
    try:
        kw.setdefault("text_color", BODY)
        kw.setdefault("font", FONT_BODY)
        kw.setdefault("checkbox_width", 18)
        kw.setdefault("checkbox_height", 18)
        kw.setdefault("corner_radius", S_4)
        kw.setdefault("fg_color", ACCENT)
        kw.setdefault("hover_color", ACCENT_HOVER)
        kw.setdefault("checkmark_color", ON_ACCENT)
        kw.setdefault("border_color", HAIRLINE_STRONG)
        kw.setdefault("border_width", 0)
        return ctk.CTkCheckBox(parent, text=text, variable=variable, **kw)
    except Exception as e:  # noqa: BLE001
        _jlog("jcheckbox", e)
        return ctk.CTkCheckBox(parent, text=text, variable=variable, **kw)


def jflow(parent, gap=S_8, **pack_kw):
    """A row of widgets that wraps onto the next line instead of clipping.

    Tk has no flow layout, so the usual answer is a fixed grid of equal
    columns -- and that is what cut the example topics in half at an 1,100px
    window ("...ing Routine for Su"): three columns of 264 logical pixels, none
    of them wide enough for the words inside. Here every item keeps the width
    it asks for and the row breaks where the box ends, so the chip is whole or
    it is on the next line.
    """
    box = ctk.CTkFrame(parent, fg_color="transparent", width=0, height=0)
    items = []

    def _relayout(_e=None):
        try:
            avail = int(box.winfo_width())
            if avail < 24:
                return
            g = int(box._apply_widget_scaling(gap))
            x = y = row_h = 0
            for w in items:
                try:
                    ww = int(w.winfo_reqwidth())
                    wh = int(w.winfo_reqheight())
                except Exception:  # noqa: BLE001
                    continue
                if x > 0 and x + g + ww > avail:
                    x, y = 0, y + row_h + g
                    row_h = 0
                # tkinter.Frame.place: CTk's own place() refuses a width
                # argument, and x/y alone are all that is needed here.
                tk.Frame.place(w, x=x, y=y)
                x += ww + g
                row_h = max(row_h, wh)
            _h = y + row_h
            try:
                _h = int(box._reverse_widget_scaling(_h))
            except Exception:  # noqa: BLE001
                pass
            if int(box.cget("height") or 0) != _h:
                box.configure(height=_h)
        except Exception:  # noqa: BLE001
            pass

    def _add(w):
        items.append(w)
        box.after(12, _relayout)
        return w

    box.jadd = _add
    box.bind("<Configure>", _relayout)
    box.pack(fill="x", **pack_kw)
    return box


def jtip(widget, text):
    """Attach the tooltip that has existed in this file since the first commit
    and was never used once. Hovering a control and not knowing what it does
    is the single loudest "this is not a finished product" signal there is.
    """
    try:
        ToolTip(widget, text)
    except Exception as e:  # noqa: BLE001
        _jlog("jtip", e)
    return widget


# ============================================================
# What this install has actually shipped
# ============================================================
# The Storage page used to read a stats.json that no line of code ever
# wrote, and get_stats then returned literal zeros for three of its four
# tiles whatever the truth. Every number below is measured from a ledger the
# pipeline appends to while it runs, so a zero now means the thing genuinely
# has not happened.

def _uploads_ledger() -> list:
    try:
        rows = json.loads((OUTPUT_DIR / ".uploads.json").read_text(
            encoding="utf-8"))
        return rows if isinstance(rows, list) else []
    except Exception:  # noqa: BLE001
        return []


def _jsonl_count(name: str) -> int:
    try:
        p = OUTPUT_DIR / name
        if not p.exists():
            return 0
        return sum(1 for ln in p.read_text(encoding="utf-8",
                                           errors="replace").splitlines()
                   if ln.strip())
    except Exception:  # noqa: BLE001
        return 0


def record_failed_run(stage: int, why: str) -> None:
    """One row per render that did not produce a video.

    The app already knows: main.py prints PIPELINE FAILED once and the pills
    go red. That knowledge used to die with the window, so the product could
    never tell its owner how many videos it lost."""
    try:
        import datetime as _dt
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        _row = {"ts": _dt.datetime.now().isoformat(timespec="seconds"),
                "stage": int(stage), "why": str(why or "")[:180]}
        with open(OUTPUT_DIR / ".failed_runs.jsonl", "a",
                  encoding="utf-8") as _f:
            _f.write(json.dumps(_row) + "\n")
    except Exception:  # noqa: BLE001
        pass


def _shipped_stems() -> set:
    out = set()
    for _r in _uploads_ledger():
        if not isinstance(_r, dict):
            continue
        for _k in ("file", "run_id"):
            _v = str(_r.get(_k) or "").strip()
            if _v:
                out.add(_v)
    return out


def get_stats():
    """ready, published, queued, failed — all measured."""
    _shipped = _shipped_stems()
    _ready = 0
    try:
        for _p in OUTPUT_DIR.glob("*_final.mp4"):
            _stem = _p.stem
            _base = _stem[:-6] if _stem.endswith("_final") else _stem
            if _p.name in _shipped or _stem in _shipped or _base in _shipped:
                continue
            _ready += 1
    except Exception:  # noqa: BLE001
        _ready = 0
    return (_ready, len(_uploads_ledger()),
            _jsonl_count(".ship_queue.jsonl"),
            _jsonl_count(".failed_runs.jsonl"))


class AppState:
    """Unified state for JOJO Studio to prevent UI-Pipeline desync.
    Centralizes all configuration and runtime flags.
    """
    def __init__(self):
        self.niche = "Auto"
        self.voice = "English Female - Ava (default, internet)"
        self.watermark = True
        self.visual = True
        self.clips = 2
        self.thumb_style = "auto"
        self.stagger = False
        self.fast = False
        self.reels_upload = False
        self.review = False
        self.upload = False
        self.brand_handle = ""
        self.voice_fallback = False
        self.topic = ""
        self.video_title = ""
        self.reels_url = ""

    def update(self, **kwargs):
        for key, value in kwargs.items():
            if hasattr(self, key):
                setattr(self, key, value)

    def to_dict(self):
        return self.__dict__.copy()

    def from_dict(self, data):
        self.update(**data)


class Studio(ctk.CTk):


    def __init__(self):
        super().__init__()
        # One complete face, never construction: the window stays hidden
        # while widgets build, then appears once (deiconify at the end of
        # __init__). No splash, no gray flash, no pop-in rows — same
        # widgets, same animations, single reveal.
        try:
            self.withdraw()
        except Exception:  # noqa: BLE001
            pass
        # N-2 cold-boot trace: t0 at first line, interactive when the
        # Make page answers, per-page first-build times. <3s or it shows.
        import time as _tB
        self._boot_marks = {"t0": _tB.time()}
        self.title("JOJO Studio")
        # CTk multiplies geometry() by the display scale. On a 125% 1920x1080
        # desktop the plain 1120x780 ask became 1400x975 and the window
        # manager centred it at y=102, putting the bottom edge at 1077+ --
        # flush past the screen, so the footer row sat where nothing can be
        # clicked. Size and place from the real screen instead of a fixed ask.
        _f = (self.winfo_fpixels("1i") / 96.0) or 1.0
        _sw, _sh = self.winfo_screenwidth(), self.winfo_screenheight()
        _w = max(760, min(1120, int((_sw - 24) / _f)))
        _h = max(520, min(780, int((_sh - 84) / _f)))
        # Centre it: +0+0 parked a 1400px window hard in the top-left corner,
        # which reads as a dialog that escaped from somewhere.
        _px, _py = int(_w * _f), int(_h * _f)
        _x = max(0, (_sw - _px) // 2)
        _y = max(0, ((_sh - _py) // 2) - 24)
        self.geometry(f"{_w}x{_h}+{_x}+{_y}")
        # minsize is scaled by CTk too, so 1100x700 asked for 1375x875 real
        # pixels on a 125% screen and 1100x700 on a 1366x768 laptop - taller
        # than that screen, so the footer row could never be reached. The
        # floor must sit under the size we just chose.
        self.minsize(min(900, _w), min(560, _h))
        self.configure(fg_color=CANVAS)

        # A button command that raises inside Tk's callback loop used to
        # vanish with no output at all — which is exactly "the buttons don't
        # work" with nothing to show for it. Now every such failure lands in
        # run_error.txt and on screen.
        self.report_callback_exception = self._on_callback_error

        # Keyboard shortcuts
        self.bind("<Control-Return>", lambda e: self.run_pipeline())  # Ctrl+Enter = Generate
        self.bind("<Command-Return>", lambda e: self.run_pipeline())  # Cmd+Enter = Generate (Mac)
        self.bind("<Control-n>", lambda e: self._show_page("Make"))  # Ctrl+N = New video
        self.bind("<Command-n>", lambda e: self._show_page("Make"))  # Cmd+N = New video (Mac)
        self.bind("<Control-i>", lambda e: self._show_page("Ideas"))  # Ctrl+I = Ideas
        self.bind("<Command-i>", lambda e: self._show_page("Ideas"))  # Cmd+I = Ideas (Mac)
        self.bind("<Control-y>", lambda e: self._show_page("Channel"))  # Ctrl+Y = Channel/YouTube
        self.bind("<Command-y>", lambda e: self._show_page("Channel"))  # Cmd+Y = Channel (Mac)
        self.bind("<Control-g>", lambda e: self._show_page("Grow"))  # Ctrl+G = Grow
        self.bind("<Command-g>", lambda e: self._show_page("Grow"))  # Cmd+G = Grow (Mac)
        self.bind("<Control-k>", lambda e: self._show_page("Crew"))  # Ctrl+K = Crew
        self.bind("<Command-k>", lambda e: self._show_page("Crew"))  # Cmd+K = Crew (Mac)
        self.bind("<Control-s>", lambda e: self._save_draft())  # Ctrl+S = Save draft
        self.bind("<Command-s>", lambda e: self._save_draft())  # Cmd+S = Save draft (Mac)
        self.bind("<Escape>", lambda e: self._on_escape())  # Escape = Stop/Clear

        self.log_q: queue.Queue = queue.Queue()
        self.last_output: str = ""
        self.worker: threading.Thread | None = None
        self.run_start: float = 0.0
        self.session_start: float = time.time()  # scoreboard = this launch only
        self.stop_event = threading.Event()  # set by STOP button, read by batch loop
        self.resume_state = None  # (topics_remaining, cfg) after a STOP halt
        # Q-2 Tooth 5 boot resurrection (background): power cut -> ships
        # late, narrated in the log. Never blocks startup.
        try:
            def _boot_sweep():
                try:
                    from main import sweep_ships as _swA
                    _res = _swA() or {}
                    if _fired := _res.get("fired"):
                        self.log_q.put(
                            f"\nBoot sweep: {len(_fired)} late ship(s) "
                            f"complete.\n")
                    elif _res.get("waiting"):
                        self.log_q.put(
                            f"\nBoot sweep: "
                            f"{len(_res['waiting'])} ship(s) waiting.\n")
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=_boot_sweep, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

        # ---------- sidebar + pages (reference: left rail nav) ----------
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        side = ctk.CTkFrame(body, width=SIDEBAR_WIDTH, fg_color=SIDEBAR,
                            corner_radius=0, border_width=0)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        # Brand: mark + wordmark stacked, no floating subtitle line.
        brand = ctk.CTkFrame(side, fg_color="transparent")
        brand.pack(fill="x", padx=S_16, pady=(S_20, S_20))
        ctk.CTkLabel(brand, text="J", width=28, height=28, corner_radius=R_CTRL,
                     fg_color=ACCENT, text_color=ON_ACCENT,
                     font=FONT_H1).pack(side="left")
        _word = ctk.CTkFrame(brand, fg_color="transparent")
        _word.pack(side="left", padx=(S_12, 0))
        ctk.CTkLabel(_word, text="JOJO", font=FONT_H1,
                     text_color=INK).pack(anchor="w")
        ctk.CTkLabel(_word, text="STUDIO", font=FONT_EYEBROW,
                     text_color=FAINT).pack(anchor="w")
        # Nav: icon + word per row. The rail used to be six bold text rows in
        # a 700px-tall column with nothing else in it, which is the single
        # loudest "unfinished" signal in the app. The current page is marked
        # by a 3px accent bar in its own column -- a border on the button
        # would shift its text by a pixel the moment it became current.
        self._nav_btns = {}
        self._nav_marks = {}
        self._nav_icons = {}
        nav = ctk.CTkFrame(side, fg_color="transparent")
        nav.pack(fill="x", padx=S_12)
        nav.grid_columnconfigure(1, weight=1)
        _row = 0
        import icons as _ic
        for _cap, _items in (
                ("Workspace", (("Make", "Create", "plus"),
                               ("Ideas", "Topics", "search"),
                               ("Channel", "Library", "film"))),
                ("Automation", (("Grow", "Growth", "chart"),
                                ("Crew", "Autopilot", "clock"))),
                ("Account", (("Settings", "Settings", "sliders"),))):
            ctk.CTkLabel(nav, text=_cap.upper(), font=FONT_EYEBROW,
                         text_color=FAINT, anchor="w").grid(
                             row=_row, column=0, columnspan=2,
                             sticky="ew", pady=(S_20, S_8), padx=(S_12, 0))
            _row += 1
            for _key, _label, _glyph in _items:
                _mark = ctk.CTkFrame(nav, width=3, height=16, corner_radius=R_PILL,
                                     fg_color="transparent", border_width=0)
                _mark.grid(row=_row, column=0, sticky="w", padx=(S_4, 0))
                b = ctk.CTkButton(nav, text=f"  {_label}", anchor="w",
                                  height=H_MD,
                                  corner_radius=R_CTRL, border_width=0,
                                  fg_color="transparent", hover_color=HOVER,
                                  text_color=BODY, font=FONT_BODY,
                                  image=_ic.icon(_glyph, 18, MUTED),
                                  compound="left",
                                  command=lambda n=_key: self._show_page(n))
                b.grid(row=_row, column=1, sticky="ew",
                       padx=(S_8, 0), pady=S_2)
                self._nav_btns[_key] = b
                self._nav_marks[_key] = _mark
                self._nav_icons[_key] = _glyph
                _row += 1
                jtip(b, {"Make": "Write, voice and render a video",
                         "Ideas": "Find topics people are searching for",
                         "Channel": "Everything JOJO has finished",
                         "Grow": "Turn a winner into the next video",
                         "Crew": "Run the whole day in one press",
                         "Settings": "Accounts, defaults and license"}[_key])
        _sfoot = ctk.CTkFrame(side, fg_color="transparent")
        _sfoot.pack(side="bottom", fill="x", padx=S_16, pady=(0, S_12))
        _ssep = ctk.CTkFrame(side, height=1, fg_color=HAIRLINE,
                             corner_radius=0)
        _ssep.pack(side="bottom", fill="x")
        _sfoot_row = ctk.CTkFrame(_sfoot, fg_color="transparent",
                                  width=0, height=0)
        _sfoot_row.pack(fill="x")
        self.nav_dot = ctk.CTkLabel(_sfoot_row, text="  Idle  ", height=26,
                                    corner_radius=R_CTRL, fg_color=RAISED,
                                    text_color=MUTED, font=FONT_CAPTION)
        self.nav_dot.pack(side="left")
        ctk.CTkLabel(_sfoot_row, text="v8", font=FONT_CAPTION,
                     text_color=FAINT).pack(side="right")
        # _update_sidebar_status paints this chip; it was written against a
        # name that never existed, so the 2s poll died silently every time.
        self.sidebar_status_label = self.nav_dot
        # One footer line, not two: the storage count on its own row sat
        # below the rule and read as a second, orphaned status bar.
        self.head_stat = ctk.CTkLabel(_sfoot_row, text="", font=FONT_CAPTION,
                                      text_color=FAINT)
        self.head_stat.pack(side="right", padx=(0, S_8))

        main = ctk.CTkFrame(body, fg_color="transparent")
        main.pack(side="left", fill="both", expand=True)
        # The old topbar was a lowercase phrase ("faceless video factory")
        # floating above the page title. Marketing copy belongs on the site,
        # not in the chrome; the storage count lives in the rail footer.


        self._pages = {}
        # One container the six pages share, so a page is never un-mapped to
        # put another one there. Mapping is what makes Tk repaint: every
        # navigation used to pack_forget five pages and pack one, and the
        # screen recording caught the new page arriving in pieces -- first the
        # empty card outlines, then their titles, then the body text, over
        # 100-200 ms. That is the "pages break when I click" the owner watches.
        # Stacked and raised, each page keeps the pixels it already painted.
        self._page_stack = ctk.CTkFrame(main, fg_color="transparent")
        self._page_stack.pack(fill="both", expand=True)
        for name in ("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"):
            pg = None
            # Every page scrolls, not just the two long ones: Ideas, Grow,
            # Crew and Settings were plain frames, so on a short window their
            # content ran past the bottom edge with no way to reach it.
            try:
                pg = ctk.CTkScrollableFrame(
                    self._page_stack, fg_color=CANVAS,
                    scrollbar_fg_color=CANVAS,
                    scrollbar_button_color=HAIRLINE_STRONG,
                    scrollbar_button_hover_color=OVERLAY)
            except Exception:  # noqa: BLE001
                pg = None
            if pg is None:
                pg = ctk.CTkFrame(self._page_stack, fg_color="transparent")
            # Placed, all six, at the same rectangle, and kept there. Only one
            # is ever raised, so the other five are fully covered rather than
            # mapped on top -- which is the bleed-through this replaced.
            try:
                pg.place(x=0, y=0, relwidth=1, relheight=1)
            except Exception:  # noqa: BLE001
                pg.pack_forget()
            self._pages[name] = pg
        # N-2 true lazy boot: Make builds now (interactive <3s), the
        # rest build on first visit via _ensure_page. The old code
        # built everything eagerly AND pre-marked all built (the lazy
        # path was dead). Scheduler starts at boot (page-independent).
        self._built_pages = {"Make"}
        # Use v2 builder with fallback for initial Make page

        # Initialize variables needed by _build_create_v2
        import tkinter as tk
        self.niche = tk.StringVar(value=NICHES[0])
        self.voice_label = tk.StringVar(value="English Female - Ava (default, internet)")
        self.watermark = tk.BooleanVar(value=True)
        self.visual = tk.BooleanVar(value=True)
        self.clips_str = tk.StringVar(value="2")
        self.thumb_style = tk.StringVar(value="auto")
        self.stagger = tk.BooleanVar(value=False)
        self.fast = tk.BooleanVar(value=False)
        self.reels_upload = tk.BooleanVar(value=False)
        self.review = tk.BooleanVar(value=False)
        self.upload = tk.BooleanVar(value=False)
        # v1's Make page draws this checkbox; v2 does not, but _save_settings
        # and selected_voice read it either way. Without it every save threw
        # and the whole settings write was silently lost.
        self.voice_fallback = tk.BooleanVar(value=False)
        # Same trap twice more: _restore_settings reads self.clips and
        # _save_settings reads self.brand_handle, both created only by the v1
        # page. The abort at self.clips.get() is what wiped upload/review/
        # brand_handle back to defaults on every launch.
        self.clips = tk.IntVar(value=2)
        self.brand_handle = tk.StringVar(value=BRAND_HANDLE)
        self.topic = None
        self.video_title = None
        self._settings_frames = {}
        self._settings_menu_buttons = {}

        try:
            self._build_create_v2(self._page_host("Make"))
            self._page_source = {"Make": "v2"}
        except Exception as e:
            import traceback
            with open("run_error.txt", "a", encoding="utf-8") as f:
                f.write(f"[Make] v2 failed at startup: {e}\n{traceback.format_exc()}\n")
            self._page_source = {"Make": f"FAILED: {e}"}
            self._build_page_error("Make", e)
        self._show_page("Make")
        # v1 painted the last-video card at the end of its own builder; v2
        # never did, so the panel stayed empty until another page happened to
        # refresh it. Same guarded helper, now on the shared boot path.
        try:
            _lv = sorted(OUTPUT_DIR.glob("*_final.mp4"),
                         key=lambda p: p.stat().st_mtime, reverse=True)
            self._refresh_last_card(_lv[0] if _lv else None)
        except Exception as _eL:  # noqa: BLE001
            try:
                with open("run_error.txt", "a", encoding="utf-8") as f:
                    f.write(f"[last-card] {type(_eL).__name__}: {_eL}\n")
            except Exception:  # noqa: BLE001
                pass
        try:
            self.after(60000, self._series_tick)
        except Exception:  # noqa: BLE001
            pass
        # Write UI proof after 4 seconds
        try:
            self.after(4000, self._write_ui_proof)
        except Exception:  # noqa: BLE001
            pass

        # ---------- footer: one status line; the bar only exists while
        # a run is actually measuring something ----------
        # The status bar lives in the content column, not the window: packed
        # on the root it started under the sidebar, so the app's one global
        # message did not line up with anything on screen.
        self.foot = foot = ctk.CTkFrame(main, fg_color="transparent")
        foot.pack(side="bottom", fill="x", padx=PAGE_PAD_X, pady=(0, S_12))
        _sep = ctk.CTkFrame(main, height=1, fg_color=HAIRLINE, corner_radius=0)
        _sep.pack(side="bottom", fill="x")
        self.progress = ctk.CTkProgressBar(foot, mode="determinate",
                                           progress_color=ACCENT,
                                           fg_color=RAISED, height=4,
                                           corner_radius=R_PILL)
        self.progress.set(0)
        self.status_row = ctk.CTkFrame(foot, fg_color="transparent")
        self.status_row.pack(fill="x", pady=(S_8, 0))
        self.pulse_dot = ctk.CTkLabel(self.status_row, text="●", width=14,
                                      font=FONT_CAPTION, text_color=FAINT)
        self.pulse_dot.pack(side="left")
        self.progress_step = ctk.CTkLabel(self.status_row, text="", anchor="w",
                                          font=FONT_CAPTION,
                                          text_color=FAINT)
        self.progress_step.pack(side="left", padx=(S_8, 0))
        self.progress_pct = ctk.CTkLabel(self.status_row, text="", width=44,
                                         anchor="e", font=FONT_CAPTION,
                                         text_color=FAINT)
        self.progress_pct.pack(side="right")
        self.status = FriendlyVar(value="Pick a topic, then press "
                                        "Generate video.")
        ctk.CTkLabel(self.status_row, textvariable=self.status, anchor="w",
                     font=FONT_SMALL,
                     text_color=BODY).pack(side="left", fill="x", expand=True,
                                           padx=(S_12, 0))


        self.app_state = AppState()
        self._restore_settings()
        # Window first, chores second: history scan + tray spawn used to
        # block the first paint by seconds. They fill in right after.
        self.after(120, self._poll_log)
        self.after(250, self._deferred_startup)
        self._phone_seen = ""
        self.after(5000, self._phone_poll)
        _mark_app_running()
        try:
            import time as _tB2
            self._boot_marks["interactive"] = _tB2.time()
            self._boot_trace_write("init")
        except Exception:  # noqa: BLE001
            pass
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.bind("<Unmap>", self._on_minimize)
        # Keyboard: Ctrl+G generate, Ctrl+P play last. Same guards as the
        # buttons (busy renders refuse, missing files explain) — shortcuts
        # call the same handlers, never parallel paths.
        try:
            self.bind_all("<Control-p>", lambda _e: self.play_last())
        except Exception:  # noqa: BLE001
            pass
        # Reveal: the face is fully built above, but "built" is not "painted".
        # deiconify() maps ~750 child windows and Windows erases each one with
        # its class brush before Tk gets to it, so the screen showed the
        # construction: a white rectangle where the page would be, then the
        # rail, then the title, then the cards, over a second and a half. That
        # is the launch the owner sees. Map the window fully transparent,
        # force the paint cycle while nothing is visible, and only then raise
        # the alpha -- one appearance, no construction theater.
        try:
            self.update_idletasks()
            self._reveal_ready = False
            try:
                self.attributes("-alpha", 0.0)
                self._reveal_ready = True
            except Exception:  # noqa: BLE001
                pass          # no per-pixel alpha -> fall back to plain reveal
            self.deiconify()
            if self._reveal_ready:
                for _ in range(4):
                    self.update_idletasks()
                    self.update()
                self.attributes("-alpha", 1.0)
        except Exception:  # noqa: BLE001
            pass
        # Belt-and-braces: a second reveal tick. If anything above misfires,
        # the app must still appear -- an invisible running app is worse than
        # a flicker, so this restores the alpha as well as the window.
        try:
            self.after(500, self._ensure_visible)
        except Exception:  # noqa: BLE001
            pass
        # Every page but Make still builds on first visit, which means the
        # first click on Settings runs a 400-widget builder synchronously and
        # the app stops answering mid-click. Build the rest now, one page per
        # tick, while they are unmapped -- the user never sees them being made.
        try:
            self.after(400, self._prebuild_pages)
        except Exception:  # noqa: BLE001
            pass

    def _ensure_visible(self):
        """The window must be on screen and opaque, whatever happened above."""
        for _call in (self.deiconify, lambda: self.attributes("-alpha", 1.0)):
            try:
                _call()
            except Exception:  # noqa: BLE001
                pass

    def _prebuild_pages(self):
        """Build the lazy pages one per tick after the window is up.

        Never raises: a page that fails to pre-build still gets its normal
        first-visit attempt, and _ensure_page already logs the reason.
        """
        queue = getattr(self, "_prebuild_queue", None)
        if queue is None:
            queue = self._prebuild_queue = ["Ideas", "Channel", "Grow",
                                            "Crew", "Settings"]
        if not queue:
            return
        try:
            self._ensure_page(queue.pop(0))
        except Exception:  # noqa: BLE001
            pass
        if queue:
            try:
                self.after(120, self._prebuild_pages)
            except Exception:  # noqa: BLE001
                pass

    def _phone_poll(self):
        """Phone-action ear: new server results toast + refresh history.
        Self-reschedules every 5s. Never raises."""
        try:
            self.after(5000, self._phone_poll)
        except Exception:  # noqa: BLE001
            return
        try:
            _pf = OUTPUT_DIR / ".phone_result.json"
            if not _pf.exists():
                return
            _raw = _pf.read_text(encoding="utf-8")
            if _raw == getattr(self, "_phone_seen", ""):
                return
            self._phone_seen = _raw
            _d = json.loads(_raw or "{}")
            _action = str(_d.get("action", "phone action"))
            _ok = bool(_d.get("ok"))
            _detail = str(_d.get("detail", ""))[:100]
            _working = str(_d.get("state", "")) == "working"
            if _working:
                # A running job is progress, not news: status only, never
                # a completion toast for work that just started.
                try:
                    self.status.set(f"Phone {_action}: working — {_detail}")
                except Exception:  # noqa: BLE001
                    pass
                return
            try:
                notify(f"JOJO phone: {_action} "
                       f"{'done' if _ok else 'FAILED'}", _detail)
            except Exception:  # noqa: BLE001
                pass
            try:
                # The bar is read at a glance; the raw detail string is
                # written by the phone side and carries path jargon like
                # "fix -> your file". Full text goes to the log instead.
                self.status.set(
                    f"Phone {_action}: "
                    f"{'done' if _ok else 'needs your attention'}")
            except Exception:  # noqa: BLE001
                pass
            try:
                if _detail:
                    self.log_q.put(f"[phone {_action}] {_detail}\n")
            except Exception:  # noqa: BLE001
                pass
            for _fn in (self.refresh_history, self.crew_talk,
                        self._refresh_head_stat):
                try:
                    self.after(0, _fn)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

    def _deferred_startup(self):
        """Heavy-enough chores that must not block the first paint."""
        try:
            from proc import silence_popups
            silence_popups()  # child crashes log+retry, never OS dialogs
        except Exception:  # noqa: BLE001
            pass
        try:
            self.refresh_history()
            self._refresh_head_stat()
            if self._history_paths():
                self._set_btn(self.btn_play, True)
                self._set_btn(self.btn_upload_last, True)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._welcome_summary()
        except Exception:  # noqa: BLE001
            pass
        try:
            # Model prewarm waits for a settled box: loading CLIP + voice
            # weights competes with the UI thread on this 4GB box and made
            # boot feel broken. 20s after boot, and only if no render
            # started — first render then pays seconds once, UI stays
            # smooth always. Same models, same speed-up, polite timing.
            self.after(20000, self._maybe_prewarm)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._start_tray()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._boot_trace_write("deferred-done")
        except Exception:  # noqa: BLE001
            pass

    def _maybe_prewarm(self):
        """Start model prewarm only on an idle box (see _deferred_startup).
        Never raises."""
        try:
            _w = getattr(self, "worker", None)
            if _w is not None and _w.is_alive():
                self.after(30000, self._maybe_prewarm)
                return
            threading.Thread(target=self._prewarm_models,
                             daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def _prewarm_models(self):
        """Speed 4: CLIP + clone voice load while you read the welcome text,
        not mid-render. Background thread, silent, never raises. First video
        stops paying 15-40s of download tax."""
        try:
            from visual_matcher import prewarm
            prewarm()
        except Exception:  # noqa: BLE001
            pass
        try:
            from tts_engine import prewarm_voice as _pwv2
            _pwv2()
        except Exception:  # noqa: BLE001
            pass

    def _welcome_summary(self):
        """v2: launch never greets with an empty log. Studio state in 4
        lines — videos, last render, uploads, next tip. Read-only, never
        raises (log widget may not exist yet in tests)."""
        try:
            vids = list(OUTPUT_DIR.glob("*_final.mp4"))
            gb = sum(p.stat().st_size for p in vids) / 1e9
            last = max(vids, key=lambda p: p.stat().st_mtime).name \
                if vids else "none yet"
            from main import load_uploads
            n_up = len(load_uploads())
            # Ages: every number carries its freshness, or it is theater.
            try:
                import datetime as _dtW
                _ages = []
                for _p, _lbl in (
                        (OUTPUT_DIR / ".forge" / "outcomes.jsonl",
                         "outcomes"),
                        (OUTPUT_DIR / ".uploads.json", "ledger")):
                    try:
                        _ag = (_dtW.datetime.now() - _dtW.datetime.
                               fromtimestamp(_p.stat().st_mtime))
                        _h = int(_ag.total_seconds() // 3600)
                        _ages.append(f"{_lbl} {_h}h old")
                    except Exception:  # noqa: BLE001
                        _ages.append(f"{_lbl} missing")
                _age_line = "; ".join(_ages)
            except Exception:  # noqa: BLE001
                _age_line = "ages unknown"
            try:
                import hashlib as _hl
                _build = _hl.md5((BASE_DIR / "app.py").read_bytes()).hexdigest()[:8]
            except Exception:  # noqa: BLE001
                _build = "?"
            # Sale hygiene: master-SHA banner + stale warning. The buyer
            # never runs stale blind; >7d files a receipt, loudly.
            try:
                from proc import build_stamp as _bs
                _st = _bs() or {}
                if str(_st.get("sha", "unknown")) == "unknown":
                    _stamp_line = "Master: unknown (not a git checkout?)"
                else:
                    _stamp_line = (f"Master {_st.get('sha')} "
                                   f"({_st.get('date')}, "
                                   f"{_st.get('age_d')}d old)")
                    if _st.get("stale"):
                        _stamp_line += (" — STALE (>7d): pull before "
                                        "shipping blind")
                        try:
                            from failreceipt import emit_note as _emitS
                            _emitS("build",
                                   f"stale checkout: {_st.get('sha')} "
                                   f"{_st.get('age_d')}d old",
                                   "pull before shipping blind", -1.0, "")
                        except Exception:  # noqa: BLE001
                            pass
            except Exception:  # noqa: BLE001
                _stamp_line = "Master: unknown"
            self._append(
                f"JOJO Studio ready — {len(vids)} videos ({gb:.1f} GB), "
                f"{n_up} uploaded.\n"
                f"Latest: {last}\n"
                f"Freshness: {_age_line}\n"
                f"Build {_build} (after any update: close + reopen the app, "
                f"or you keep running yesterday's code).\n"
                f"{_stamp_line}\n"
                f"Tip: fill Topic, hit GENERATE. Shorts land in "
                f"output/ + {self._archive_label()}.\n")
        except Exception:  # noqa: BLE001
            pass

    def _archive_label(self) -> str:
        """Where finished videos are copied, in the words the owner sees.
        It used to print "D:/JOJO Finished Videos" on every platform, so a
        Mac owner was told their finals were on a Windows drive."""
        try:
            from safe_state import archive_dir
            return str(archive_dir())
        except Exception:  # noqa: BLE001
            return "the archive folder"

    def _boot_trace_write(self, event: str) -> None:
        """Append one boot-trace row: event + seconds since t0. Cold boot
        <3s interactive or the trace says so. Never raises."""
        try:
            import time as _tB3
            from safe_state import append_jsonl as _ajB
            _t0 = float((self._boot_marks or {}).get("t0", _tB3.time()))
            _ajB(str(OUTPUT_DIR / ".boot_trace.jsonl"),
                 {"event": str(event)[:40],
                  "t_s": round(_tB3.time() - _t0, 2)}, bound=100)
        except Exception:  # noqa: BLE001
            pass


    def _show_progress(self, step_name="", pct=None):
        """Bring up the bar for the duration of a run. It used to live in the
        footer permanently, so an idle app shipped with a dead grey line and
        an orange nub across the bottom of every page."""
        try:
            if not self.progress.winfo_ismapped():
                self.progress.pack(fill="x", pady=(0, 4), before=self.status_row)
            self.progress_step.configure(text=step_name)
            if pct is not None:
                self.progress.configure(mode="determinate")
                self.progress.set(pct / 100.0)
                self.progress_pct.configure(text=f"{pct:.0f}%")
            else:
                self.progress.configure(mode="indeterminate")
                self.progress.start()
                self.progress_pct.configure(text="")
        except Exception:
            pass

    def _hide_progress(self):
        """Drop the bar, keep the status line. Hiding the whole footer used to
        take the running message with it."""
        try:
            self.progress.stop()
            self.progress.pack_forget()
            self.progress.set(0)
            self.progress_step.configure(text="")
            self.progress_pct.configure(text="")
        except Exception:
            pass

    def _update_sidebar_status(self):
        """Repaint the sidebar state chip every 2s."""
        try:
            working = bool(self.worker and self.worker.is_alive())
            self.sidebar_status_label.configure(
                text="  Working  " if working else "  Idle  ",
                text_color=ACCENT_SOFT if working else MUTED)
        except Exception:
            pass
        # Safety net for the accounts probe: if the settings page was
        # rebuilt the instant an answer arrived, the 300ms chain is gone and
        # the parked result would sit unread forever.
        self._drain_account_probe()
        try:
            self.after(2000, self._update_sidebar_status)
        except Exception:
            pass

    def _apply_chip(self, topic, niche):
        """Apply a chip selection to the form."""
        self.topic.delete(0, "end")
        self.topic.insert(0, topic)
        self.niche.set(niche)
        self._update_run_state()
        self._toast("Applied: {} ({})".format(topic, niche), "info")

    def _confirm_clear_batch(self):
        """Confirm clearing the batch queue."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Clear All", "Remove all topics from the batch queue?"):
            self.batch.delete("1.0", "end")
            self._fill_topic_cards([])
            self._toast("Batch cleared", "info")

    def test_ai_key(self):
        """Test the Gemini AI key."""
        key = self.ai_key.get().strip()
        if not key:
            self._toast("Please enter a key first", "warning")
            return
        
        def _work():
            try:
                from script_ai import available
                # We set the env var temporarily for the check
                os.environ["GEMINI_API_KEY"] = key
                if available():
                    self.after(0, lambda: self._toast("AI Key valid!", "success"))
                    self.after(0, lambda: jbadge_set(self.ai_badge,
                                                     "Key set", "ok"))
                else:
                    self.after(0, lambda: self._toast("AI Key invalid", "error"))
                    self.after(0, lambda: jbadge_set(self.ai_badge,
                                                     "Key rejected", "err"))
            except Exception as e:
                _msg = f"AI test error: {e}"
                self.after(0, lambda: self._toast(_msg, "error"))
        
        threading.Thread(target=_work, daemon=True).start()

    def test_ig_connection(self):
        """Probe exactly the typed snapshot, never the saved/all-account state."""
        user = self.ig_user.get().strip()
        token = self.ig_token.get().strip()
        if not user or not token:
            self._toast("User ID and Token required", "warning")
            return
        self.ig_badge.configure(text="Testing...", fg_color=WARNING_BG,
                                text_color=WARNING)
        self._start_account_probe(("ig",), (user, token), notify=True)

    def _confirm_disconnect_yt(self):
        """Forget only the local login; Google's grant is not revoked."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno(
                "Disconnect YouTube",
                "Forget the saved YouTube login on this computer?\n\n"
                "This sets this computer's saved login aside (kept on disk as "
                "token.json.dead-...); it does not revoke the grant at Google. "
                "Every JOJO copy on this machine shares one login, so this "
                "disconnects them all. You can reconnect later."):
            try:
                from upload_engine import disconnect
                self._account_runner().invalidate("yt")
                self._youtube_connecting = False
                disconnect()
                self.yt_badge.configure(text="Not connected", fg_color=DANGER_BG,
                                        text_color=DANGER)
                self.yt_channel_label.configure(text="Local login forgotten")
                self._set_yt_connected(False)
                self._toast("Local YouTube login forgotten; Google grant not revoked",
                            "info")
            except Exception:  # noqa: BLE001
                self._toast("Could not remove the local YouTube token", "error")

    def _disconnect_ig(self):
        """Clear the saved fields and process state, not just the widgets."""
        try:
            from reels_engine import save_credentials
            save_credentials("", "")
            self._account_runner().invalidate("ig")
            self.ig_user.delete(0, "end")
            self.ig_token.delete(0, "end")
            self.ig_badge.configure(text="Not connected", fg_color=DANGER_BG,
                                    text_color=DANGER)
            if getattr(self, "ig_detail", None) is not None:
                self.ig_detail.configure(text="Instagram credentials cleared.")
            self._toast("Instagram credentials cleared from .env and this process",
                        "info")
        except Exception as e:  # noqa: BLE001
            self._toast(f"Disconnect failed: {e}", "error")


    def _write_ui_proof(self):
        """Write UI proof to file."""
        try:
            lines = [f"__file__ = {__file__}"]
            lines.append("SIDEBAR BUTTONS:")
            for name, btn in self._nav_btns.items():
                try:
                    txt = btn.cget("text")
                    lines.append(f"  {name}: {txt}")
                except Exception:
                    lines.append(f"  {name}: <error>")
            lines.append("PAGE SOURCES:")
            for page, src in getattr(self, "_page_source", {}).items():
                lines.append(f"  {page}: {src}")
            with open("ui_proof.txt", "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
        except Exception as e:
            with open("run_error.txt", "a", encoding="utf-8") as f:
                f.write(f"_write_ui_proof failed: {e}\n")

    def _page_host(self, page_key):
        """The capped, left-aligned column every page builds into.

        Tk has no max-width, so pages packed straight into the scroll frame
        stretched one API-key field across 1,450px and the whole app read as a
        web form. The first answer here was a three-column grid whose middle
        column carried the cap -- and a grid column's minsize is a *floor*, so
        content that asked for more than the cap got more: measured at an
        1,100px window the column was 1,247 device wide inside a page 1,072
        wide, which is 186 device px of the Make page sitting past the right
        edge of the window, and the same for every card that "filled" it.

        place() is the one geometry manager that can force a width: a placed
        slave ignores its children's request for the axes it is given and
        still follows the requested height for the axis it is not. So the
        column is placed at exactly the capped width, re-derived on every
        resize, and the page grows tall instead of wide.
        """
        hosts = getattr(self, "_page_hosts", None)
        if hosts is None:
            hosts = self._page_hosts = {}
        if page_key in hosts:
            return hosts[page_key]
        frame = self._pages[page_key]
        wrap = ctk.CTkFrame(frame, width=0, height=0, fg_color="transparent")
        wrap.pack(fill="both", expand=True)
        wrap.pack_propagate(False)   # height comes from _fit, not from slaves
        col = ctk.CTkFrame(wrap, width=0, height=0, fg_color="transparent")

        def _px(_v, _w=wrap):
            # winfo and place deal in device pixels; every layout constant in
            # this file is logical. On the 125% laptop the two mixed made each
            # "1,000px" column read as 800 logical -- 20% narrower than
            # designed, with its cards hanging off the window.
            try:
                return int(_w._apply_widget_scaling(_v))
            except Exception:  # noqa: BLE001
                return int(_v)

        def _fit(_e=None, _wrap=wrap, _col=col):
            try:
                _avail = _wrap.winfo_width() - 2 * _px(PAGE_PAD_X)
                _cap = max(_px(360), min(_px(CONTENT_MAX), _avail))
                # tkinter.Frame.place, not col.place: CTkBaseClass.place()
                # raises on a width argument ("must be passed to the
                # constructor"), which is the one thing this needs. Under the
                # library the widget is still a tkinter.Frame, and Tk forces
                # the width while leaving the height to follow content.
                tk.Frame.place(_col, x=_px(PAGE_PAD_X), y=0, width=_cap)
                _h = int(_col.winfo_reqheight())
                try:
                    _hl = int(_wrap._reverse_widget_scaling(_h))
                except Exception:  # noqa: BLE001
                    _hl = _h
                if int(_wrap.cget("height")) != _hl:
                    _wrap.configure(height=_hl)
                # The scrollable frame works its scrollregion out of the
                # bounding box of its canvas items, and it only does that when
                # the inner frame is configured. Changing the wrap's height
                # here does not configure the inner frame, so after a builder
                # that grows a page -- chips wrapping to more rows, a longer
                # form -- the wheel ran out of scrollregion and the bottom of
                # the page became unreachable. Re-measure it from here.
                try:
                    _cv = frame._parent_canvas
                    _cv.configure(scrollregion=_cv.bbox("all"))
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass

        wrap.bind("<Configure>", _fit)
        col.bind("<Configure>", _fit)
        _fit()
        hosts[page_key] = col
        return col

    def _ensure_page(self, name: str):
        """Build a lazy page on demand. Use the definitive builder only."""
        try:
            if not hasattr(self, "_page_source"):
                self._page_source = {}
            if name not in self._built_pages:
                builder = {"Make": self._build_create_v2,
                           "Ideas": self._build_topics,
                           "Channel": self._build_channel,
                           "Grow": self._build_growth,
                           "Crew": self._build_crewpage,
                           "Settings": self._build_settings_v2}.get(name)

                page_key = {"Create": "Make", "Topics": "Ideas",
                            "Library": "Channel", "Growth": "Grow",
                            "Autopilot": "Crew", "Settings": "Settings"}.get(name, name)

                # Claim the page before building it, not after. A builder that
                # raised halfway left the name unclaimed, so the next visit ran
                # it again into the same frame and the page drew twice - two
                # "Settings" titles stacked with nothing between them. That is
                # the duplication, and it costs a partial page, never a double.
                self._built_pages.add(name)
                if builder:
                    try:
                        builder(self._page_host(page_key))
                        self._page_source[page_key] = builder.__name__
                    except Exception as e:  # noqa: BLE001
                        self._page_source[page_key] = f"FAILED {e}"
                        raise
                else:
                    self._page_source[page_key] = "missing"

                try:
                    self._boot_trace_write(f"page:{name}")
                except Exception:
                    pass
                if page_key == "Channel":
                    self._restore_channel_fields()
        except Exception as e:  # noqa: BLE001
            # A blank page used to be invisible: this except-pass hid the
            # dead Settings builder for weeks. Name it in the log instead.
            import traceback
            try:
                with open("run_error.txt", "a", encoding="utf-8") as f:
                    f.write(f"[page:{name}] builder failed: {e}\n"
                            f"{traceback.format_exc()}\n")
            except Exception:  # noqa: BLE001
                pass
            try:
                self._build_page_error(name, e)
            except Exception:  # noqa: BLE001
                pass

    def _build_page_error(self, page_key, err):
        """One honest card where a page builder failed to build: say the page
        is broken and where the reason is. A blank grey panel is what this
        used to leave behind, and it read as 'no content yet'."""
        host = self._page_host(page_key)
        _, col = jpage(host, "This page did not open",
                       "JOJO could not build it. The reason is in run_error.txt "
                       "next to the app.", eyebrow="Problem")
        card = jcard(col)
        card.pack(fill="x", pady=(0, CARD_GAP))
        box = ctk.CTkTextbox(card, font=FONT_MONO_SMALL, height=110,
                             fg_color=CANVAS, text_color=DANGER,
                             border_width=1, border_color=DANGER_BORDER,
                             corner_radius=R_CTRL, wrap="word")
        box.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        box.insert("1.0", f"{page_key}: {err}")
        box.configure(state="disabled")

    def _restore_channel_fields(self):
        """Apply saved Reels URL once the Channel page exists. Your keys
        live in .env (auto-loaded); the pasted URL lives in settings.
        Never raises."""
        try:
            if not SETTINGS_FILE.exists():
                return
            s = json.loads(SETTINGS_FILE.read_text())
            box = getattr(self, "reels_url", None)
            if box is not None and s.get("reels_url"):
                try:
                    if not (box.get() or "").strip():
                        box.delete(0, "end")
                        box.insert(0, s["reels_url"])
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

    def _show_page(self, name: str):
        # Lazy pages: Ideas/Channel/Grow build on first visit, never at boot.
        # Map display names to internal page keys
        key_map = {"Create": "Make", "Topics": "Ideas",
                   "Library": "Channel", "Growth": "Grow",
                   "Autopilot": "Crew", "Settings": "Settings"}
        page_key = key_map.get(name, name)
        self._ensure_page(page_key)
        target = self._pages.get(page_key)
        if target is None:
            return
        # Raise the target above the other five, which stay exactly where they
        # are. Nothing is un-mapped, so nothing has to be repainted: the page
        # the owner clicks is already drawn and simply comes forward. The
        # pack_forget/pack pair this replaced handed Tk a frame with nothing
        # mapped and then rebuilt a page of ~150 widgets from scratch on every
        # click, and the screen recording shows it -- empty card outlines
        # first, their titles next, the body text last.
        def _face(w):
            """The window that actually sits in the stack.

            CTkScrollableFrame is not the visible widget: it lives inside its
            own canvas, and the child of our container is _parent_frame.
            Raising the wrong one raises nothing.
            """
            return getattr(w, "_parent_frame", None) or w

        try:
            _face(target).tkraise()
        except Exception:  # noqa: BLE001
            try:
                target.pack(fill="both", expand=True)
            except Exception:  # noqa: BLE001
                pass
        # A page built underneath another never got an expose, so its button
        # labels were not drawn yet; the first raise repaints them and the
        # screen recording caught a beat of empty tab outlines on the first
        # click into Settings. Go briefly transparent, let the running mainloop
        # paint the raised page, then come back -- the same trick the launch
        # reveal uses. It must NOT call update() here: _show_page runs inside a
        # click callback, and a synchronous update() re-enters the mainloop and
        # re-fires pending events (it hung the drive harness outright). Only the
        # first visit pays; after that the raise shows finished pixels.
        if not hasattr(self, "_painted_pages"):
            self._painted_pages = set()
        if page_key not in self._painted_pages:
            self._painted_pages.add(page_key)
            if getattr(self, "_reveal_ready", False):
                try:
                    self.attributes("-alpha", 0.0)

                    def _come_back():
                        try:
                            self.attributes("-alpha", 1.0)
                        except Exception:  # noqa: BLE001
                            pass
                    self.after(60, _come_back)
                except Exception:  # noqa: BLE001
                    try:
                        self.attributes("-alpha", 1.0)
                    except Exception:  # noqa: BLE001
                        pass
            else:
                try:
                    self.update_idletasks()
                except Exception:  # noqa: BLE001
                    pass
        try:
            self.update_idletasks()
        except Exception:  # noqa: BLE001
            pass
        # Re-pin the scroll content to the width it now has. A hidden
        # CTkScrollableFrame stops receiving Configure events, so its inner
        # window keeps the width of whatever size it was last visible at -
        # that is why Growth and Autopilot body copy ran off the right edge
        # after a resize while the page was in the background.
        # The library already does this itself: _parent_canvas is bound to
        # <Configure> and that handler is _fit_frame_dimensions_to_canvas, and
        # mapping the page after it was hidden is exactly a resize, so the
        # event arrives. Calling it by hand on top of that re-set the canvas
        # window item's width a second time, which remaps the page's inner
        # frame -- and a remapped frame is drawn after the rest of the window,
        # so every navigation flashed an empty panel first. Measured: the
        # settled geometry is identical with the call removed.
        for n, btn in self._nav_btns.items():
            import icons as _ic2
            _on = (n == page_key)
            try:
                btn.configure(
                    fg_color=RAISED if _on else "transparent",
                    text_color=INK if _on else BODY,
                    image=_ic2.icon(self._nav_icons[n], 18,
                                   ACCENT if _on else MUTED))
            except Exception:  # noqa: BLE001
                pass
            try:
                self._nav_marks[n].configure(
                    fg_color=ACCENT if _on else "transparent")
            except Exception:  # noqa: BLE001
                pass

    def _save_draft(self):
        """Save current Make form as draft. Never raises."""
        try:
            draft = {
                "niche": self.niche.get(),
                "topic": self.topic.get(),
                "title": self.video_title.get(),
                "voice": self.voice_label.get(),
                "upload": self.upload.get(),
                "reels_upload": self.reels_upload.get(),
                "stagger": self.stagger.get(),
                "watermark": self.watermark.get(),
                "visual": self.visual.get(),
                "fast": self.fast.get(),
                "clips": self.clips_str.get(),
                "brand_handle": self.brand_handle.get(),
                "thumb_style": self.thumb_style.get(),
            }
            import json as _json
            DRAFT_FILE.write_text(_json.dumps(draft, indent=2))
            self._toast("Draft saved", "success")
        except Exception:  # noqa: BLE001
            self._toast("Save failed", "error")

    def _on_escape(self):
        """Escape key: stop current run or clear form. Never raises."""
        try:
            if self.worker and self.worker.is_alive():
                self.stop_event.set()
                self._toast("Stopping current run...", "warning")
            else:
                # Clear topic field
                self.topic.delete(0, "end")
                self._toast("Cleared", "info")
        except Exception:  # noqa: BLE001
            pass

    # Toast notification system (top-right, auto-dismiss)
    def _toast(self, message: str, kind: str = "info", duration: int = 3000):
        """Show a toast notification. kind: info|success|warning|error"""
        tones = {
            "info": (INFO_BG, INFO),
            "success": (SUCCESS_BG, SUCCESS),
            "warning": (WARNING_BG, WARNING),
            "error": (DANGER_BG, DANGER),
        }
        bg, accent = tones.get(kind, tones["info"])

        toast = ctk.CTkFrame(self, fg_color=bg, corner_radius=R_CARD,
                             border_width=1, border_color=accent)
        # Position top-right
        toast.place(relx=1.0, rely=0.0, anchor="ne", x=-S_16, y=S_16)

        ctk.CTkLabel(toast, text=message, font=FONT_BODY,
                     text_color=INK, padx=S_16, pady=S_8).pack()
        
        # Animate in
        toast.lift()
        
        # Auto-dismiss
        def dismiss():
            try:
                toast.destroy()
            except Exception:
                pass
        self.after(duration, dismiss)

    def _on_callback_error(self, exc, val, tb):
        """Tk calls this for any exception raised by a widget callback.

        Without it a dead button is indistinguishable from a slow one. The
        toast is throttled so a failing 4-per-second poller can't spam.
        """
        import traceback
        try:
            detail = "".join(traceback.format_exception(exc, val, tb))
        except Exception:  # noqa: BLE001
            detail = f"{exc.__name__}: {val}"
        try:
            with open("run_error.txt", "a", encoding="utf-8") as f:
                f.write(f"[callback] {detail}\n")
        except Exception:  # noqa: BLE001
            pass
        import time as _t
        now = _t.time()
        msg = str(val)[:90]
        if (getattr(self, "_last_cb_msg", None) != msg
                or now - getattr(self, "_last_cb_at", 0.0) > 8.0):
            self._last_cb_msg = msg
            self._last_cb_at = now
            try:
                self._toast(f"Button failed: {msg}", "error", 6000)
            except Exception:  # noqa: BLE001
                pass

    # ================= CREATE =================
    def _update_run_state(self):
        """Generate is gray until Topic has text (checked 4 times a second)."""
        try:
            busy = bool(self.worker and self.worker.is_alive())
            if not busy:
                ok = bool(self.topic.get().strip())
                want = "normal" if ok else "disabled"
                if str(self.btn_run.cget("state")) != want:
                    self._set_btn(self.btn_run, ok)
                hint = "" if ok else "Add a topic to continue"
                # An empty label still costs a line, and on the Create page
                # that line was a permanent hole under the Generate button.
                # It appears with the message and leaves with it - which
                # means the show/hide cannot live inside a text-changed
                # check, because at boot the text is already "".
                try:
                    if hint:
                        if self._run_hint.cget("text") != hint:
                            self._run_hint.configure(text=hint)
                        if not self._run_hint.winfo_ismapped():
                            self._run_hint.pack(
                                **getattr(self._run_hint, "_pack_kw", {}))
                    elif self._run_hint.winfo_ismapped():
                        self._run_hint.pack_forget()
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass
        try:
            self.after(250, self._update_run_state)
        except Exception:  # noqa: BLE001
            pass


    def _toggle_log(self):
        """Show/hide the raw log. Never raises."""
        try:
            if self._details_visible.get():
                self.log.pack(fill="both", expand=True, padx=S_12, pady=(0, S_12))
            else:
                self.log.pack_forget()
        except Exception:  # noqa: BLE001
            pass

    def _details_show(self):
        """Force Details open (failures must never point at a hidden log)."""
        try:
            self._details_visible.set(True)
            self._toggle_log()
        except Exception:  # noqa: BLE001
            pass

    def _apply_advanced_visibility(self):
        """Static layout: control rows always visible, never relaid out
        (every show/hide mechanism tore). At boot GENERATE may not exist
        yet — plain pack then lands in identical order. Never raises."""
        try:
            show = True  # static layout: always visible, never relaid out
            if True:
                for _fr, _pad in ((self._opts_frame, 2),
                                  (self._opts2_frame, (0, 2)),
                                  (self._brand_frame, (0, 2))):
                    try:
                        _fr.pack(fill="x", padx=S_12, pady=_pad,
                                 before=self.btn_run)
                    except Exception:  # noqa: BLE001
                        try:
                            _fr.pack(fill="x", padx=S_12, pady=_pad)
                        except Exception:  # noqa: BLE001
                            pass
                try:
                    self.update_idletasks()
                    _h = 0
                    for _fr in (self._opts_frame, self._opts2_frame,
                                self._brand_frame):
                        _h += int(_fr.winfo_reqheight() or 0)
                    self._adv_gap_h = max(_h, 60)
                except Exception:  # noqa: BLE001
                    pass
            else:  # unreachable: static layout hides nothing, ever
                pass
            try:
                # One synchronous layout+paint.
                self.update_idletasks()
            except Exception:  # noqa: BLE001
                pass
            try:
                self.btn_run.focus_set()
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def trial_demos(self):
        """3 free demos, fast mode, no upload. One click trial. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            topics = ["Are Gumball Machines a Good Side Hustle?",
                      "How I Make $100,000+ Per Week",
                      "Balloon gift business idea"]
            _tniche = self.niche.get()
            if _tniche == "Auto":
                _tniche = "Finance"
            cfg = {"niche": _tniche, "upload": False,
                   "reels_upload": False, "reels_url": "",
                   "clips": 1, "voice": self.selected_voice(),
                   "title": None,
                   "watermark": self._watermark(),
                   "stagger": False, "review": False,
                   "visual": self.visual.get(), "fast": True}
            self._save_settings()
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()
            self._append("\n>>> Trial: 3 free demos (fast, no upload) <<<\n")
            self.worker = threading.Thread(target=self._work,
                                           args=(topics, cfg), daemon=True)
            self.worker.start()
        except Exception as e:  # noqa: BLE001
            try:
                messagebox.showerror("Trial failed", str(e))
            except Exception:  # noqa: BLE001
                pass
            try:
                self._busy(False)
            except Exception:  # noqa: BLE001
                pass

    def _quick_target(self) -> str:
        """Selected history video, else last output, else '' (with a hint).
        Respects the Channel library selection — never silently edits the
        wrong video when several exist. Never raises."""
        try:
            hist = getattr(self, "history", None)
            if hist is not None and hist.winfo_exists():
                sel = hist.curselection()
                paths = self._history_paths()
                if sel and paths and sel[0] < len(paths):
                    return str(paths[sel[0]])
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.last_output and os.path.exists(self.last_output):
                return self.last_output
        except Exception:  # noqa: BLE001
            pass
        try:
            self.status.set("Generate a video first — nothing to edit yet.")
        except Exception:  # noqa: BLE001
            pass
        return ""

    def quick_retitle(self):
        """Retitle last video (instant, no render). Never raises out."""
        try:
            target = self._quick_target()
            if not target:
                return
            from tkinter import simpledialog
            title = simpledialog.askstring("Retitle", "New title:",
                                           initialvalue="")
            if not title or not title.strip():
                return
            from quick_edit import cmd_meta
            cmd_meta(target, title=title.strip())
            self.status.set("Title updated.")
            self._append(f"\nRetitled: {os.path.basename(target)}\n")
        except Exception as e:  # noqa: BLE001
            self._append(f"\nRetitle failed: {e}\n")

    def quick_rethumb(self):
        """Rebuild thumbnail (seconds). Never raises out."""
        try:
            target = self._quick_target()
            if not target:
                return
            from quick_edit import cmd_rethumb
            style = "money"
            try:
                style = self.thumb_style.get() or "money"
                if style == "auto":
                    # W-3: auto resolves OUT LOUD. Pipeline audits both
                    # styles and ships the winner; one-tap rethumb takes
                    # the niche default. Declared here, never silent.
                    style = "money"
                    self._append("\nThumb style auto → money "
                                 "(niche default; pipeline audits "
                                 "money+clean, winner ships).\n")
            except Exception:  # noqa: BLE001
                pass
            cmd_rethumb(target, style=style)
            self.status.set("Thumbnail rebuilt.")
        except Exception as e:  # noqa: BLE001
            self._append(f"\nRethumb failed: {e}\n")

    def quick_swap_clip(self):
        """Swap one line's B-roll (fast re-render, no sourcing). Shows the
        8 lines to pick from — never blind numbers. Never raises out."""
        try:
            target = self._quick_target()
            if not target:
                return
            from tkinter import simpledialog
            try:
                from quick_edit import get_lines
                _lines = get_lines(target)
            except Exception:  # noqa: BLE001
                _lines = []
            if _lines:
                _menu = "\n".join(f"{i}: {t[:70]}"
                                  for i, t in enumerate(_lines))
            else:
                _menu = "lines 0-7"
            line = simpledialog.askinteger(
                "Swap clip", f"Which line?\n\n{_menu}\n\nLine number:",
                minvalue=0, maxvalue=max(0, len(_lines) - 1) if _lines else 7)
            if line is None:
                return
            keyword = simpledialog.askstring("Swap clip", "New clip keyword:")
            if not keyword or not keyword.strip():
                return
            self.status.set(f"Swapping line {line} clip...")
            threading.Thread(target=self._swap_clip_work,
                             args=(target, line, keyword.strip()),
                             daemon=True).start()
        except Exception as e:  # noqa: BLE001
            self._append(f"\nSwap failed: {e}\n")

    def _swap_clip_work(self, target: str, line: int, keyword: str):
        """Background recut. Never raises out."""
        try:
            from quick_edit import cmd_recut
            cmd_recut(target, line=line, keyword=keyword)
            self.after(0, lambda: self.status.set("Clip swapped."))
            self.log_q.put(f"\nClip swapped on line {line}.\n")
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nSwap failed: {e}\n")

    def _sync_topic_hint(self):
        """v20: keep the Topic placeholder honest per niche. Never raises."""
        try:
            ex = NICHE_EXAMPLES.get(self.niche.get(), "e.g. your topic")
            self.topic.configure(placeholder_text=ex)
        except Exception:  # noqa: BLE001
            pass

    # ================= TOPICS =================
    def _build_topics(self, f):
        """Topics page. Every control here is named and read by the batch
        pipeline, so the names are load-bearing; only the look changed.
        The Gemini key used to have a second paste field on this page; one
        key, one owner (Settings > AI), or the two fields disagree."""
        _outer, col = jpage(
            f, "Find topics",
            "Scout reads what viewers are actually searching for. "
            "One line in the list below is one video.",
            eyebrow="Workspace")

        # --- Find topics ---
        card = jcard(col)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "Pull a fresh list", "h3").pack(anchor="w", pady=(0, S_4))
        jlabel(body, "Scout reads YouTube and Instagram search, then keeps "
               "what is actually moving.", "muted", anchor="w",
               justify="left", fit=True, wraplength=520).pack(
                   anchor="w", pady=(0, S_12))
        btn_row = jrow(body)
        # One white button per view: scouting is the action, the rest are
        # helpers and must not compete with it.
        self.btn_scout_yt = jbtn(btn_row, "Scout YouTube", "primary",
                                 self.scout_topics, width=150)
        self.btn_scout_yt.pack(side="left")
        self.btn_scout_ig = jbtn(btn_row, "Scout Instagram", "secondary",
                                 self.scout_ig_topics, width=150)
        self.btn_scout_ig.pack(side="left", padx=(S_8, 0))
        self.btn_preview = jbtn(btn_row, "Preview script", "ghost",
                                self.preview_script, width=130)
        self.btn_preview.pack(side="left", padx=(S_8, 0))
        _clr = jbtn(btn_row, "Clear list", "danger", self._clear_batch,
                    width=110)
        _clr.pack(side="left", padx=(S_8, 0))
        jtip(_clr, "Empty the topic list below")
        self._set_btn(self.btn_preview, True)

        # --- The list itself ---
        card = jcard(col)
        card.pack(fill="x", pady=(0, CARD_GAP))
        head = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        head.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(head, "Your topic list", "h3").pack(side="left")
        jlabel(head, "one per line", "eyebrow").pack(side="right")
        self.batch = ctk.CTkTextbox(card, font=FONT_BODY, height=190,
                                    fg_color=CANVAS, text_color=INK,
                                    border_width=1, border_color=HAIRLINE,
                                    corner_radius=R_CTRL, wrap="word")
        self.batch.pack(fill="x", padx=CARD_PAD_X, pady=(S_8, CARD_PAD_Y))
        self._batch_hint()

        # --- Clickable results ---
        card = jcard(col)
        self._cards_card = card
        self._cards_label = jlabel(card, "Tap a topic to render just that one:",
                                   "muted")
        self._cards_label.pack(anchor="w", padx=CARD_PAD_X,
                               pady=(CARD_PAD_Y, 0))
        # A scout run is a SUGGESTION, never a job: these topics only become a
        # batch when he presses this. Auto-queueing them used to turn one typed
        # title into a 15-video rampage (batch box outranks the Topic box).
        self._queue_btn = jbtn(card, "Queue all of these", "secondary",
                               self._queue_scouted, height=H_MD, width=150)
        self._queue_btn.pack(side="right", anchor="ne",
                             padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        # width/height 0 so an empty frame collapses. A bare CTkFrame asks
        # for its default 200x200, which made this card a tall empty box on
        # every Topics visit before a scout ran.
        self._cards_frame = ctk.CTkFrame(card, fg_color="transparent",
                                         width=0, height=0)
        self._cards_frame.pack(fill="x", padx=CARD_PAD_X,
                               pady=(S_8, CARD_PAD_Y))
        card.pack_forget()

    def _batch_hint(self):
        """Paint the empty-list hint, and make it behave like a placeholder.
        It used to sit in the box as normal-weight text, so an empty list
        looked like a topic that was already queued."""
        try:
            self.batch.delete("1.0", "end")
            self.batch.insert("1.0", self._BATCH_HINT)
            self.batch.tag_config("hint", foreground=FAINT)
            self.batch.tag_add("hint", "1.0", "end")
            self.batch.configure(text_color=FAINT)
            self.batch.bind(
                "<Button-1>", lambda _e: self._batch_unhint(), add="+")
        except Exception:  # noqa: BLE001
            pass

    def _batch_unhint(self):
        try:
            if self.batch.get("1.0", "end-1c").strip() == self._BATCH_HINT.strip():
                self.batch.delete("1.0", "end")
            self.batch.configure(text_color=INK)
        except Exception:  # noqa: BLE001
            pass

    def _load_ai_key(self):
        """Paint the AI status from the environment. Safe to call before the
        section exists: every widget it touches is optional."""
        if os.environ.get("JOJO_TEST") != "1":
            try:
                from dotenv import load_dotenv
                load_dotenv(BASE_DIR / ".env")
            except Exception:  # noqa: BLE001
                pass
        has = False
        try:
            has = bool(os.getenv("GEMINI_API_KEY", ""))
        except Exception:  # noqa: BLE001
            pass
        try:
            self.ai_status.set("Writer: on — scripts come from the model."
                               if has else
                               "Writer: off — JOJO falls back to templates.")
        except Exception:  # noqa: BLE001
            pass
        try:
            jbadge_set(self.ai_badge, "Key set" if has else "Key missing",
                       "ok" if has else "err")
        except Exception:  # noqa: BLE001
            pass

    def save_ai_key(self):
        try:
            from dotenv import set_key
            env_file = str(BASE_DIR / ".env")
            Path(env_file).touch(exist_ok=True)
            key = self.ai_key.get().strip()
            set_key(env_file, "GEMINI_API_KEY", key)
            os.environ["GEMINI_API_KEY"] = key
            self.ai_key.delete(0, "end")
            from script_ai import available
            self._load_ai_key()
            self._append("\nExpert script writer %s.\n"
                         % ("enabled" if available() else "key empty"))
            self._toast("Key saved." if key else "Key cleared.",
                        "success" if key else "warning")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Save failed", str(e))

    # ================= CHANNEL =================
    def _build_growth(self, f):
        """Growth page. growth_bars, _growth_hint and growth_box are written
        by the retention and rising-topic code, so only the arrangement
        changed."""
        _, f = jpage(f, "Growth",
                     "Turn what already worked into the next video.",
                     eyebrow="Workspace")

        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "Pull fresh ideas", "h3").pack(anchor="w", pady=(0, S_4))
        jlabel(body, "Rising reads search movement; Clone rewrites your best "
               "performers; Send to Topics hands the list to the writer.",
               "muted", anchor="w", justify="left",
               fit=True).pack(anchor="w", pady=(0, S_12))
        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(anchor="w")
        jbtn(btn_row, "Rising now", "primary", self.growth_rising,
             width=130).pack(side="left", padx=(0, S_8))
        jbtn(btn_row, "Clone winners", "secondary", self.growth_clones,
             width=140).pack(side="left", padx=(0, S_8))
        jbtn(btn_row, "Send to Topics", "secondary", self.growth_to_batch,
             width=140).pack(side="left")

        # Retention bars: decoration over existing data
        self.growth_bars = jcard(f)
        self.growth_bars.pack(fill="x", pady=(0, CARD_GAP))
        _barbody = ctk.CTkFrame(self.growth_bars, fg_color="transparent")
        _barbody.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(_barbody, "How people watch", "h3").pack(anchor="w",
                                                        pady=(0, S_4))
        self._growth_hint = jlabel(
            _barbody,
            "Run Watch retention on the Library page and your top videos "
            "land here as bars.", "muted", anchor="w", justify="left",
            fit=True)
        self._growth_hint.pack(anchor="w")
        # The bars live in their own frame: _fill_growth_bars used to wipe
        # every child of the card, which took the heading and the hint with
        # them, leaving an unlabelled row of bars.
        self._bars_rows = ctk.CTkFrame(_barbody, fg_color="transparent",
                                       width=0, height=0)
        self._bars_rows.pack(fill="x", pady=(S_8, 0))

        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        jlabel(card, "What Growth found", "h3").pack(
            anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        self.growth_box = ctk.CTkTextbox(
            card, font=FONT_BODY, height=140, fg_color=CANVAS,
            text_color=BODY, border_width=1, border_color=HAIRLINE,
            corner_radius=R_CTRL, wrap="word")
        self.growth_box.pack(fill="both", expand=True, padx=CARD_PAD_X,
                             pady=(S_8, CARD_PAD_Y))
        self.growth_box.insert("1.0",
                               "Rising topics and winner sequels appear "
                               "here.\n")
        self.growth_box.configure(state="disabled")
        self._growth_topics: list = []
        self._build_series(f)
        # Series scheduler starts at boot (page-independent); Grow only
        # owns the card, not the clock.

    def _build_crewpage(self, f):
        """Crew interface: the same three groups the phone shows — build,
        check, watch. Widget names (crew_box, talk_box, club_label) are read
        by the crew code, so only the arrangement changed."""
        _, f = jpage(f, "Autopilot",
                     "The crew runs the shift. One button each, and every "
                     "run writes here.", eyebrow="Workspace")

        # ---- build: the one button that ships video ----
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "Working day", "h3").pack(anchor="w", pady=(0, S_4))
        jlabel(body, "Exams, orders, research, the table, four videos and "
               "the clubhouse — in one press. It takes a while; leave the "
               "window open.", "muted", anchor="w", justify="left",
               fit=True).pack(anchor="w", pady=(0, S_12))
        jbtn(body, "Start the working day", "primary",
             self.crew_workday, height=H_HERO, width=220).pack(anchor="w")

        # ---- check: safe, fast, starts nothing new ----
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "Checks", "h3").pack(anchor="w", pady=(0, S_4))
        jlabel(body, "These look at the crew and the numbers. None of "
               "them ship a video.", "muted", anchor="w", justify="left",
               fit=True).pack(anchor="w", pady=(0, S_12))
        grid = ctk.CTkFrame(body, fg_color="transparent")
        grid.pack(fill="x")
        _checks = (("Wake the crew", self.crew_wake_all),
                   ("Certify the ten", self.crew_exam_day),
                   ("Table: ship or fix", self.crew_table),
                   ("KPI score", self.crew_kpi),
                   ("Feed research", self.crew_study))
        for _c in range(3):
            grid.grid_columnconfigure(_c, weight=1, uniform="chk")
        for _i, (_txt, _cmd) in enumerate(_checks):
            _last_row = _i // 3 == 1
            jbtn(grid, _txt, "secondary", _cmd,
                 height=H_LG).grid(row=_i // 3, column=_i % 3,
                                   sticky="ew",
                                   padx=(0, S_8) if _i % 3 != 2 else 0,
                                   pady=(0, 0) if _last_row else (0, S_8))
        self.crew_box = ctk.CTkTextbox(
            body, font=FONT_BODY, height=130, fg_color=CANVAS,
            text_color=BODY, border_width=1, border_color=HAIRLINE,
            corner_radius=R_CTRL, wrap="word")
        self.crew_box.pack(fill="x", pady=(S_12, 0))
        self.crew_box.insert("1.0", "Roll call loading…\n")
        self.crew_box.configure(state="disabled")

        # ---- watch: read-only ----
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        _head = ctk.CTkFrame(body, fg_color="transparent")
        _head.pack(fill="x", pady=(0, S_8))
        jlabel(_head, "What they are saying", "h3").pack(side="left")
        jbtn(_head, "Web console", "ghost", self.crew_open_console,
             width=120, height=H_MD).pack(side="right")
        jbtn(_head, "Refresh", "secondary", self.crew_talk,
             width=100, height=H_MD).pack(side="right", padx=(0, S_8))
        self.talk_box = ctk.CTkTextbox(
            body, font=FONT_MONO_SMALL, height=150, fg_color=CANVAS,
            text_color=BODY, border_width=1, border_color=HAIRLINE,
            corner_radius=R_CTRL, wrap="word")
        self.talk_box.pack(fill="both", expand=True)
        self.talk_box.insert("1.0", "Crew talk appears here.\n")
        self.talk_box.configure(state="disabled")
        self.club_label = tk.StringVar(value="Clubhouse: no scores yet.")
        jlabel(body, "", "muted",
               textvariable=self.club_label).pack(anchor="w",
                                                  pady=(S_8, 0))
        threading.Thread(target=self._crew_refresh,
                         daemon=True).start()
        # Lazy build fills on first visit.
        try:
            self.crew_talk()
        except Exception:  # noqa: BLE001
            pass

    def _crew_say(self, text: str):
        """Append to the crew box. Never raises."""
        try:
            self.crew_box.configure(state="normal")
            self.crew_box.delete("1.0", "end")
            self.crew_box.insert("1.0", text)
            self.crew_box.configure(state="disabled")
        except Exception:  # noqa: BLE001
            pass

    def crew_talk(self):
        """Show what the agents said — baby-steps human language.
        Lazy-page guard: talk_box lives on Crew; early calls skip.
        Never raises out."""
        try:
            if getattr(self, "talk_box", None) is None:
                return
            from studio_agents import read_talk, humanize
            _msgs = read_talk(60) or []
            _lines = [humanize(m) for m in _msgs]
            _lines = [l for l in _lines if l.strip()]
            _txt = ("Crew talk — plain words:\n" + "\n".join(_lines)) \
                if _lines else \
                "No crew chatter yet — wake them first."
            self.talk_box.configure(state="normal")
            self.talk_box.delete("1.0", "end")
            self.talk_box.insert("1.0", _txt)
            self.talk_box.configure(state="disabled")
        except Exception:  # noqa: BLE001
            pass

    def crew_workday(self):
        """One button, whole working day (registered, closable with
        warning). Live phase status. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Working day started — exams, table, produce…")
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()

            def _phase(name, state, detail=""):
                try:
                    _label = {"exams": "exams", "directive": "orders",
                              "study": "study", "brainstorm": "brainstorm",
                              "table": "table", "produce": "producing",
                              "review": "review",
                              "clubhouse": "clubhouse"}.get(name, name)
                    self.after(0, lambda: self.status.set(
                        f"Workday [{_label}]: {state}"
                        f"{' — ' + detail[:60] if detail else ''}"))
                except Exception:  # noqa: BLE001
                    pass

            def _do():
                try:
                    from company import start_workday
                    _r = start_workday(on_phase=_phase)
                    self.log_q.put("\nWORKDAY:\n" + "\n".join(
                        f"  {k}: {v}" for k, v in
                        _r.get("phases", {}).items()) + "\n")
                    self.after(0, lambda: self.status.set("Ready."))
                    self.after(0, lambda: self.crew_talk())
                    self.after(0, lambda: self.refresh_history())
                    self.after(0, lambda: self._busy(False))
                except Exception as e:  # noqa: BLE001
                    self.log_q.put(f"\nWorkday failed: {e}\n")
                    self.after(0, lambda: self._busy(False))
            self.worker = threading.Thread(target=_do, daemon=True)
            self.worker.start()
        except Exception:  # noqa: BLE001
            pass

    def _crew_refresh(self):
        """Roll call + clubhouse, background. Never raises out."""
        try:
            from studio_agents import build_crew, examine, OWNERSHIP
            _c, _ = build_crew()
            _r = examine(_c)
            _lines = ["ROLL CALL — " + time.strftime("%H:%M")]
            for _n in ("foreman", "scout", "script", "voice", "clips",
                         "render", "sound", "merge", "upload", "qa",
                         "fixer"):
                _v = _r.get(_n, {})
                _lines.append(f"{'PASS' if _v.get('pass') else 'STUDY'} {_n}: "
                              f"{_v.get('score', '?')} — "
                              f"{'CERTIFIED' if _v.get('pass') else 'STUDYING'}"
                              f" — {OWNERSHIP.get(_n, '?')}")
            try:
                _ct = (OUTPUT_DIR / ".clubhouse.txt").read_text(
                    encoding="utf-8", errors="replace").strip()
                if _ct:
                    _lines.append("")
                    _lines += _ct.splitlines()[:6]
                    try:
                        self.after(0, lambda: self.club_label.set(
                            _ct.splitlines()[1]
                            if len(_ct.splitlines()) > 1 else _ct[:60]))
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                pass
            _txt = "\n".join(_lines)
            try:
                self.after(0, lambda: self._crew_say(_txt))
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def crew_exam_day(self):
        """Run exams, refresh roll call. Never raises out."""
        try:
            self.status.set("Exam day — crew is sitting exams…")
            threading.Thread(target=self._crew_refresh,
                             daemon=True).start()
            self.after(0, lambda: self.status.set("Ready."))
        except Exception:  # noqa: BLE001
            pass

    def crew_wake_all(self):
        """Foreman wakes all hands. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Waking the crew…")

            def _do():
                try:
                    from studio_agents import build_crew
                    _c, _ = build_crew()
                    _r = _c["foreman"].wake_crew(_c, {}, "desktop wake check")
                    _reps = (_r or {}).get("reports", {}) or {}
                    _okn = sum(1 for _v in _reps.values()
                               if (_v or {}).get("ok"))
                    _idle = ", ".join(
                        _n for _n, _v in _reps.items()
                        if not (_v or {}).get("ok")) or "none"
                    self.log_q.put(
                        f"\nWake: {_okn}/{len(_reps)} ready"
                        f"{f' — {_idle} idle (no work given)' if _idle != 'none' else ''}\n")
                    self.after(0, lambda: self.status.set("Ready."))
                except Exception as e:  # noqa: BLE001
                    self.log_q.put(f"\nWake failed: {e}\n")
            threading.Thread(target=_do, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def crew_table(self):
        """Foreman convenes the Table: QA judges, SHIP or fix. Never raises."""
        try:
            self.status.set("Table convenes — QA judges…")

            def _do():
                try:
                    from company import run_table
                    from director import show as _show
                    try:
                        _d = _show() or {}
                    except Exception:  # noqa: BLE001
                        _d = {}
                    _r = run_table(str((_d or {}).get("topic", "")),
                                   "desktop table")
                    self.log_q.put(f"\nTable: "
                                   f"{str(_r.get('ruling', ''))[:150]}\n")
                    self.after(0, lambda: self.status.set("Ready."))
                    self.after(0, lambda: self.crew_talk())
                except Exception as e:  # noqa: BLE001
                    self.log_q.put(f"\nTable failed: {e}\n")
            threading.Thread(target=_do, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def crew_kpi(self):
        """Score the day 30/30/30/10 + clubhouse. Never raises out."""
        try:
            self.status.set("Scoring the day…")

            def _do():
                try:
                    from company import score_day, clubhouse
                    score_day()
                    _c = clubhouse() or {}
                    _top = ", ".join(n for n, _ in _c.get("top3", []))
                    self.log_q.put(f"\nKPI + clubhouse: {_top}\n")
                    self.after(0, lambda: self.status.set("Ready."))
                    self.after(0, lambda: self._crew_refresh())
                except Exception as e:  # noqa: BLE001
                    self.log_q.put(f"\nKPI failed: {e}\n")
            threading.Thread(target=_do, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def crew_study(self):
        """Feed study pack: fresh research to study rooms. Never raises."""
        try:
            self.status.set("Feeding study rooms…")

            def _do():
                try:
                    from company import study_pack
                    study_pack()
                    self.log_q.put("\nStudy pack fed.\n")
                    self.after(0, lambda: self.status.set("Ready."))
                except Exception as e:  # noqa: BLE001
                    self.log_q.put(f"\nStudy failed: {e}\n")
            threading.Thread(target=_do, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def crew_open_console(self):
        """Serve the web console. The browser does NOT auto-open (house
        no-hijack law: nothing opens unless a finger asked). The URL
        prints to status + log; the user taps it. Never raises out."""
        try:
            def _serve():
                try:
                    from launcher import serve as _serve2
                    _serve2(8787)
                except Exception:  # noqa: BLE001
                    pass
            threading.Thread(target=_serve, daemon=True).start()
            self.status.set("Web console serving: http://localhost:8787/crew "
                            "(open it yourself — no auto-open)")
            self.log_q.put("\nWeb console serving on :8787/crew — "
                           "open it in your browser.\n")
        except Exception:  # noqa: BLE001
            pass

    def _fill_growth_bars(self, stats):
        """Top-6 retention bars. Decoration over existing data — never raises."""
        try:
            rows = getattr(self, "_bars_rows", None)
            if rows is None:
                return
            for w in list(rows.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            _stats = [s for s in (stats or [])[:6]]
            if not _stats:
                return
            try:
                self._growth_hint.pack_forget()
            except Exception:  # noqa: BLE001
                pass
            for s in _stats:
                pct = float(s.get("retention_pct", 0) or 0)
                color = SUCCESS if pct >= 70 else (
                    ACCENT if pct >= 40 else DANGER)
                row = ctk.CTkFrame(rows, fg_color="transparent",
                                   width=0, height=0)
                row.pack(fill="x", pady=S_2)
                ctk.CTkLabel(row, text=f"{s.get('title', '?')[:34]}",
                             font=FONT_SMALL,
                             text_color=BODY).pack(side="left")
                bar = ctk.CTkProgressBar(row, width=140, height=10,
                                         progress_color=color,
                                         fg_color=HAIRLINE)
                bar.pack(side="right", padx=(0, S_8))
                bar.set(min(1.0, max(0.0, pct / 100)))
                ctk.CTkLabel(row, text=f"{pct:.0f}%", width=40,
                             font=FONT_SMALL_BOLD,
                             text_color=color).pack(side="right")
        except Exception:  # noqa: BLE001
            pass


    def _refresh_series_list(self):
        """The saved Series, each with its three actions. Used to render into
        a frame this app never created, so the list — and Delete — were
        invisible. Now the Grow card owns a real list_frame."""
        try:
            frame = getattr(self, "series_list_frame", None)
            if frame is None:
                return
            for w in list(frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            import series as _sz
            all_s = _sz.load_all()
            names = sorted(all_s)
            if not names:
                jlabel(frame, "No Series saved yet. Set up Make, type a name "
                       "above and press Save.", "muted", anchor="w",
                       justify="left", fit=True).pack(anchor="w")
                return
            for name in names:
                cfg = all_s.get(name) or {}
                _sched = (cfg.get("schedule") or "").strip()
                row = ctk.CTkFrame(frame, fg_color=RAISED, width=0, height=0,
                                   border_width=1, border_color=HAIRLINE,
                                   corner_radius=R_CTRL)
                row.pack(fill="x", pady=(0, S_8))
                info = ctk.CTkFrame(row, fg_color="transparent",
                                     width=0, height=0)
                info.pack(side="left", fill="x", expand=True,
                           padx=CARD_PAD_X, pady=S_8)
                jlabel(info, name, "h3").pack(anchor="w")
                jlabel(info,
                       f"{cfg.get('niche') or '—'} · "
                       f"{str(cfg.get('voice') or '—')[:26]} · "
                       f"{(_sched + ' daily') if _sched else 'manual run'}",
                       "caption").pack(anchor="w", pady=(S_2, 0))
                actions = ctk.CTkFrame(row, fg_color="transparent",
                                       width=0, height=0)
                actions.pack(side="right", padx=CARD_PAD_X, pady=S_8)
                jbtn(actions, "Approve", "secondary",
                     lambda n=name: self._approve_series_by_name(n),
                     height=H_MD, width=88).pack(side="left", padx=(0, S_4))
                jbtn(actions, "Run", "secondary",
                     lambda n=name: self._run_series_by_name(n),
                     height=H_MD, width=64).pack(side="left", padx=(0, S_4))
                jbtn(actions, "Delete", "danger",
                     lambda n=name: self._delete_series_by_name(n),
                     height=H_MD, width=74).pack(side="left")
        except Exception:  # noqa: BLE001
            pass

    def _run_series_by_name(self, name: str):
        """Run a series by name."""
        try:
            import series as _sz
            all_s = _sz.load_all()
            cfg = dict(all_s.get(name)) if name in all_s else None
            if cfg is None:
                self._toast(f"Series {name} not found", "error")
                return
            self.series_name.delete(0, "end")
            self.series_name.insert(0, name)
            self.series_run()
        except Exception as e:  # noqa: BLE001
            self._toast(f"Run failed: {e}", "error")

    def _approve_series_by_name(self, name: str):
        """Approve a series by name."""
        try:
            import series as _sz
            ok = _sz.approve_series(name)
            self._toast(f"{name} approved for today" if ok else
                        "Approval failed", "success" if ok else "error")
            self._series_refresh_label()
        except Exception as e:  # noqa: BLE001
            self._toast(f"Approval failed: {e}", "error")

    def _delete_series_by_name(self, name: str):
        """Delete a series by name. Asks first: this throws away the saved
        schedule, and there is no undo."""
        try:
            if not messagebox.askyesno(
                    "Delete this Series?",
                    f"'{name}' and its daily schedule will be removed. You "
                    f"would have to set it up again."):
                return
            import series as _sz
            if _sz.delete_series(name):
                self._toast(f"Deleted {name}", "success")
            else:
                self._toast(f"Delete failed: {name} not found", "error")
            self._series_refresh_label()
        except Exception as e:  # noqa: BLE001
            self._toast(f"Delete failed: {e}", "error")

    def _build_series(self, f):
        """v-Series: one saved show = niche + voice + daily time. Save the
        current Make settings as a Series, run it now, or let the daily
        scheduler fire it while you sleep (app stays open)."""
        import tkinter as _tk
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        _head = jrow(card, pack=False)
        _head.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_2))
        jlabel(_head, "Series autopilot", "h3").pack(side="left")
        self.series_badge = jbadge(_head, "0 saved", "neutral")
        self.series_badge.pack(side="right")
        jlabel(card, "A Series is the same niche, voice and time every day. "
               "Save the settings from Make, and the scheduler ships it while "
               "you sleep.", "muted", anchor="w", justify="left",
               fit=True).pack(anchor="w", padx=CARD_PAD_X, pady=(0, S_12))
        # jflow, not a packed row: entry + three buttons is 996 device px and
        # the page column is 867 at a 1,000px window, so "Approve today" was
        # cut. A wrapping row puts it on the line below instead.
        row = jflow(card, gap=S_8, padx=CARD_PAD_X)
        row.pack_configure(pady=(0, S_12))
        self.series_name = jentry(row, "Series name", width=200)
        row.jadd(self.series_name)
        self.series_time = jentry(row, "HH:MM daily", width=110)
        row.jadd(self.series_time)
        row.jadd(jbtn(row, "Save", "secondary", self.series_save,
                      height=H_LG))
        row.jadd(jbtn(row, "Run now", "secondary", self.series_run,
                      height=H_LG))
        row.jadd(jbtn(row, "Approve today", "secondary", self.series_approve,
                      height=H_LG))
        self.series_status = _tk.StringVar(value="No series yet.")
        # width/height 0: a bare CTkFrame asks for 200x200 and the card turns
        # into a tall empty box before the first series is saved.
        self.series_list_frame = ctk.CTkFrame(card, fg_color="transparent",
                                              width=0, height=0)
        self.series_list_frame.pack(fill="x", padx=CARD_PAD_X,
                                    pady=(0, S_8))
        jlabel(card, "", "muted", textvariable=self.series_status).pack(
            anchor="w", padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
        self._series_refresh_label()

    def _series_cfg_from_ui(self) -> dict:
        return {"niche": self.niche.get(), "voice": self.selected_voice(),
                "clips": max(1, min(4, int(self.clips_str.get() or 2))),
                "upload": self.upload.get(),
                "reels_upload": self.reels_upload.get(),
                "watermark": self._watermark(),
                "stagger": self.stagger.get(), "visual": self.visual.get(),
                "fast": self.fast.get(),
                "count": 2,
                "schedule": self.series_time.get().strip()}

    def series_save(self):
        try:
            import series as _sz
            name = self.series_name.get().strip() or "Untitled"
            ok = _sz.save_series(name, self._series_cfg_from_ui())
            self.series_status.set(
                f"Saved '{name}'." if ok else "Save failed — see log.")
            self._series_refresh_label()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Save failed", str(e))

    def series_approve(self):
        """Morning approval: today's scheduled ships may fire. One tap,
        one day, one series. Never raises out."""
        try:
            import series as _sz
            name = self.series_name.get().strip() or "Untitled"
            ok = _sz.approve_series(name)
            self.series_status.set(
                f"'{name}' approved for today — held ships may fire."
                if ok else "Approval failed — see log.")
            self._append(f"\nSeries '{name}': morning approval "
                         f"{'filed' if ok else 'FAILED'}.\n")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Approval failed", str(e))

    def _series_refresh_label(self):
        try:
            import series as _sz
            names = sorted(_sz.load_all())
            self.series_status.set(
                f"{len(names)} saved." if names else
                "Nothing saved: the buttons above run the settings on Make.")
            _b = getattr(self, "series_badge", None)
            if _b is not None:
                jbadge_set(_b, f"{len(names)} saved" if names else "0 saved",
                           "ok" if names else "neutral")
            self._refresh_series_list()
        except Exception:  # noqa: BLE001
            pass

    def series_run(self):
        """One-click: scout fresh topics for the named (or current) Series
        and batch them through the normal pipeline (guards apply)."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        try:
            import series as _sz
            name = self.series_name.get().strip()
            all_s = _sz.load_all()
            cfg = dict(all_s.get(name)) if name in all_s else None
            if cfg is None:
                cfg = self._series_cfg_from_ui()
                name = name or f"{cfg['niche']} daily"
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Series failed", str(e))
            return
        self.status.set(f"Series '{name}': scouting fresh topics...")
        self._toast(f"Running series: {name}", "info")
        threading.Thread(target=self._series_work,
                         args=(name, cfg), daemon=True).start()

    def _series_work(self, name: str, cfg: dict):
        try:
            import series as _sz
            topics = _sz.resolve_topics(cfg)
            if not topics:
                self.log_q.put(f"\nSeries '{name}': scout found nothing.\n")
                self.after(0, lambda: self.status.set("Series: no topics."))
                return
            self.log_q.put(f"\n>>> Series '{name}': {len(topics)} topic(s) <<<\n")
            _sz.mark_run(name)
            # Hand to the normal batch path (STOP/RESUME/stagger all apply).
            self.after(0, lambda: self._series_launch(name, topics, cfg))
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nSeries failed: {e}\n")

    def _series_launch(self, name: str, topics: list, cfg: dict):
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self._save_settings()
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()
            full = {"niche": cfg["niche"], "upload": cfg["upload"],
                    "reels_upload": cfg.get("reels_upload", False),
                    "reels_url": self._reels_url_str(),
                    "clips": cfg["clips"], "voice": cfg.get("voice"),
                    "title": None, "watermark": cfg.get("watermark"),
                    "stagger": bool(cfg.get("stagger", False) and
                                    not cfg.get("private_default", True)),
                    "review": False, "visual": cfg.get("visual", True),
                    "fast": cfg.get("fast", False)}
            self._append(f"\n>>> Starting series '{name}' "
                         f"({len(topics)} video(s) [{cfg['niche']}]) <<<\n")
            self.worker = threading.Thread(
                target=self._work, args=(topics, full), daemon=True)
            self.worker.start()
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Series failed", str(e))
            self._busy(False)

    def _series_tick(self):
        """Daily scheduler heartbeat (every 60s): fire due Series when idle.
        App must stay open (tray counts). Never raises, never double-fires."""
        try:
            import series as _sz
            import datetime as _dt
            if not (self.worker and self.worker.is_alive()):
                now = _dt.datetime.now()
                for _name, _cfg in _sz.load_all().items():
                    if _sz.due_now(_cfg, now):
                        _cfg = _sz.leash(_cfg)
                        # Scheduler leash: overnight runs RENDER but never
                        # ship unapproved. Upload stays on only with this
                        # morning's approval file; else local-only.
                        # Scheduler leash: a series only ships unattended when it
                        # was not marked for the morning hold. That hold used to
                        # default ON, which made every scheduled run wait for one
                        # tap from the owner each day -- the check-in he ordered
                        # removed (see series.MORNING_APPROVE_DEFAULT).
                        if _cfg.get("upload") and \
                                _cfg.get("morning_approve",
                                         _sz.MORNING_APPROVE_DEFAULT) and \
                                not _sz.morning_approved(_name):
                            _cfg = dict(_cfg)
                            _cfg["upload"] = False
                            self.log_q.put(
                                f"\n⏰ Series '{_name}' schedule hit — "
                                f"rendering local-only (no morning "
                                f"approval yet; ship waits). \n")
                        self.log_q.put(f"\n⏰ Series '{_name}' schedule hit — "
                                       f"launching.\n")
                        _sz.mark_run(_name)
                        self.after(0, lambda n=_name, c=dict(_cfg):
                                   self._series_launch(n,
                                       _sz.resolve_topics(c), c))
                        break
        except Exception:  # noqa: BLE001
            pass
        try:
            self.after(60000, self._series_tick)
        except Exception:  # noqa: BLE001
            pass

    def _growth_show(self, lines, topics):
        self._growth_topics = topics
        try:
            self.growth_box.configure(state="normal")
            self.growth_box.delete("1.0", "end")
            self.growth_box.insert("1.0", "\n".join(lines))
            self.growth_box.configure(state="disabled")
        except Exception:  # noqa: BLE001
            pass

    def growth_rising(self):
        niche = self.niche.get()
        self.status.set("Scanning for rising topics...")
        threading.Thread(target=self._growth_rising_work, args=(niche,),
                         daemon=True).start()

    def _growth_rising_work(self, niche: str):
        try:
            from scout_engine import scout_with_evidence
            items = scout_with_evidence(niche, 15)
            hot = [(t, e) for t, e in items if "rising" in e.get("why", "")]
            pick = hot or items[:6]
            topics = [t for t, _ in pick]
            lines = ([f"RISING: {t}  [{e['why']}]" for t, e in pick]
                     if hot else
                     [f"· {t}  [{e['why']}] (no risers today — baseline saved, "
                      f"check again tomorrow)" for t, e in pick])
            self.after(0, lambda: self._growth_show(lines, topics))
            self.after(0, lambda: self.status.set("Ready."))
        except Exception as e:  # noqa: BLE001
            self.after(0, lambda: self.status.set("Growth failed - see log."))
            self.log_q.put(f"\nGrowth rising failed: {e}\n")

    def growth_clones(self):
        self.status.set("Reading your winners...")
        threading.Thread(target=self._growth_clones_work, daemon=True).start()

    def _growth_clones_work(self):
        try:
            import googleapiclient.discovery
            from upload_engine import get_credentials
            from analytics_engine import fetch_stats, suggest_clones
            from proc import build_google as _bgC
            creds = get_credentials()
            yt = _bgC("youtube", "v3", creds)
            an = _bgC("youtubeAnalytics", "v2", creds)
            clones = suggest_clones(fetch_stats(yt, an), 6)
            if not clones:
                self.after(0, lambda: self._growth_show(
                    ["No cloneable winners yet — 2+ videos with 5+ views first."],
                    []))
            else:
                topics = [t for t, _ in clones]
                lines = [f"CLONE: {t}  [{r}]" for t, r in clones]
                self.after(0, lambda: self._growth_show(lines, topics))
            self.after(0, lambda: self.status.set("Ready."))
        except Exception as e:  # noqa: BLE001
            self.after(0, lambda: self.status.set("Growth failed - see log."))
            self.log_q.put(f"\nGrowth clones failed: {e}\n")

    def growth_to_batch(self):
        if not getattr(self, "_growth_topics", []):
            messagebox.showinfo("Empty", "Run Rising or Clones first.")
            return
        self.after(0, lambda: self._fill_batch(list(self._growth_topics)))

    # ================= CHANNEL =================
    def _build_channel(self, f):
        """Library page. dash_tiles / history / thumb_strip / reels_url /
        btn_post_reel / btn_retention / btn_preview_voice are all written by
        other methods, so the names are fixed; only the arrangement changed."""
        _outer, col = jpage(
            f, "Library",
            "What JOJO shipped today, where it went, and every finished file.",
            eyebrow="Workspace")

        # --- session scoreboard ---
        card = jcard(col)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "Since you opened the app", "h3").pack(
            anchor="w", pady=(0, S_12))
        tiles = ctk.CTkFrame(body, fg_color="transparent", width=0, height=0)
        tiles.pack(fill="x")
        self.dash_tiles = {}
        # One text colour for every number: four different colours across four
        # tiles read as a traffic jam, not a scoreboard.
        for i, (key, label) in enumerate((("done", "Rendered"),
                                          ("uploaded", "Uploaded"),
                                          ("queued", "Queued"),
                                          ("clips", "Clips on disk"))):
            # uniform + weight: the tiles used to hug their own text, so
            # "Clips on disk" towered over "Queued" and the row read as four
            # unrelated boxes instead of one scoreboard.
            tiles.grid_columnconfigure(i, weight=1, uniform="tiles")
            cell = jstat(tiles, "–", label)
            cell.grid(row=0, column=i, padx=(0, S_8) if i < 3 else 0,
                      sticky="nsew")
            self.dash_tiles[key] = cell.value_label
        self._refresh_dashboard()

        # --- YouTube ---
        card = jcard(col)
        card.pack(fill="x", pady=(0, CARD_GAP))
        body = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        body.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(body, "YouTube", "h3").pack(anchor="w", pady=(0, S_4))
        jlabel(body, "One browser login, then uploads run on their own.",
               "muted", anchor="w", justify="left",
               fit=True, wraplength=560).pack(anchor="w", pady=(0, S_12))
        yt_row = ctk.CTkFrame(body, fg_color="transparent", width=0, height=0)
        yt_row.pack(fill="x")
        # Four fixed-width buttons in a pack row added up to 604px, so the
        # last one hung off the card's right edge on any small window.
        _yt = (("Connect channel", "secondary", self.connect_youtube),
               ("Use a Google file", "ghost", self.import_credentials),
               ("Watch retention", "ghost", self.show_retention),
               ("Preview voice", "ghost", self.preview_voice))
        for _i, (_txt, _style, _cmd) in enumerate(_yt):
            yt_row.grid_columnconfigure(_i, weight=1, uniform="yt")
            _b = jbtn(yt_row, _txt, _style, _cmd, height=H_LG)
            _b.grid(row=0, column=_i, padx=(0, S_8) if _i < 3 else 0,
                    sticky="ew")
            if _txt == "Watch retention":
                self.btn_retention = _b
            elif _txt == "Preview voice":
                self.btn_preview_voice = _b

        # --- Instagram Reels: state + the one action, not the credentials ---
        # The ID and token fields used to be duplicated here and in Settings,
        # and both wrote .env. Settings owns them now; this card reports
        # whether Reels is wired and ships the reel.
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        _rh = jrow(card, pack=False)
        _rh.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(_rh, "Instagram Reels", "h3").pack(side="left")
        self.ig_badge = jbadge(_rh, "Not connected", "err")
        self.ig_badge.pack(side="right")
        jlabel(card, "JOJO cuts a vertical copy of every finished video. "
               "This is the link Meta pulls it from.", "muted", anchor="w",
               justify="left", fit=True).pack(
            anchor="w", padx=CARD_PAD_X, pady=(S_2, S_12))
        self.reels_url = jentry(card, placeholder="public direct .mp4 link")
        jfield(card, "Video link", self.reels_url,
               hint="Press Pull saved link and JOJO mirrors the newest video "
                    "to Dropbox and fills this in.")
        btns = jrow(card, pack=False)
        btns.pack(fill="x", padx=CARD_PAD_X, pady=(S_4, CARD_PAD_Y))
        jbtn(btns, "Pull saved link", "secondary", self.autofill_reels_link,
             height=H_LG, width=140).pack(side="left")
        self.btn_post_reel = jbtn(btns, "Post now", "primary",
                                  self.post_reels, height=H_LG, width=110)
        self.btn_post_reel.pack(side="left", padx=(S_8, 0))
        jbtn(btns, "Reels account settings", "ghost",
             lambda: self._show_page("Settings"),
             height=H_LG).pack(side="left", padx=(S_16, 0))
        self._load_reels_creds()

        # --- finished videos ---
        card = jcard(f)
        card.pack(fill="both", expand=True, pady=(0, S_24))
        head = jrow(card, pack=False)
        head.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(head, "Finished videos", "h3").pack(side="left")
        jlabel(head, "double-click a row to play it", "eyebrow").pack(side="right")
        self.thumb_strip = ctk.CTkScrollableFrame(
            card, fg_color=CANVAS, orientation="horizontal", height=128,
            border_width=1, border_color=HAIRLINE, corner_radius=R_CTRL,
            scrollbar_fg_color=CANVAS, scrollbar_button_color=HAIRLINE_STRONG,
            scrollbar_button_hover_color=OVERLAY)
        self.thumb_strip.pack(fill="x", padx=CARD_PAD_X, pady=(S_8, 0))
        hrow = jrow(card, pack=False)
        hrow.pack(fill="both", expand=True, padx=CARD_PAD_X,
                  pady=(S_8, CARD_PAD_Y))
        # A raw Tk listbox: CTk has no list widget, and a scrolled frame of
        # labels re-lays out on every refresh and loses selection.
        self.history = tk.Listbox(hrow, height=4, font=FONT_SMALL,
                                  bg=CANVAS, fg=BODY, relief="flat",
                                  highlightthickness=1,
                                  highlightbackground=HAIRLINE,
                                  selectbackground=RAISED,
                                  selectforeground=INK, activestyle="none",
                                  borderwidth=0)
        self.history.pack(side="left", fill="both", expand=True)
        self.history.bind("<Double-Button-1>", lambda _e: self.play_selected())
        side = ctk.CTkFrame(hrow, fg_color="transparent", width=0, height=0)
        side.pack(side="left", padx=(S_12, 0))
        for _lbl, _cmd in (("Refresh", self.refresh_history),
                           ("Open folder", self.open_output),
                           ("Health check", self.health_check)):
            jbtn(side, _lbl, "ghost", _cmd, width=120,
                 height=H_MD).pack(pady=(0, S_4))
        try:
            self.refresh_history()
        except Exception:  # noqa: BLE001
            pass

    # ================= helpers =================
    def _refresh_dashboard(self):
        """Realtime scoreboard: DONE / UPLOADED / QUEUED / B-ROLL for THIS
        session (app launch), not lifetime totals. Cheap glob+mtime filter.
        Never raises."""
        try:
            from main import load_uploads
            sess = getattr(self, "session_start", 0.0) or 0.0
            finals = list(OUTPUT_DIR.glob("*_final.mp4"))
            clips = list((BASE_DIR / "assets" / "videos").glob("*.mp4"))
            try:
                import json as _json
                import datetime as _dt
                uploads = load_uploads()
                sess_up = 0
                for e in uploads:
                    try:
                        ts = _dt.datetime.fromisoformat(str(e.get("time", ""))).timestamp()
                        # The card is headed "Since you opened the app", so
                        # only count entries that landed after launch. The
                        # timestamp was parsed and then thrown away, which
                        # made the tile read 58 against 8 rendered videos.
                        if ts >= sess:
                            sess_up += 1
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                sess_up = 0
            try:
                qf = OUTPUT_DIR / ".reels_queue.json"
                queued = len(_json.loads(qf.read_text(encoding="utf-8"))
                            ) if qf.exists() else 0
            except Exception:  # noqa: BLE001
                queued = 0
            tiles = {"done": f"{len(finals):,}",
                     "uploaded": f"{sess_up:,}",
                     "queued": f"{queued:,}",
                     "clips": f"{len(clips):,}"}
            for k, v in tiles.items():
                try:
                    self.dash_tiles[k].configure(text=v)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

        # Orb retired — pills + progress bar carry render state now.
        return

    def _orb_state(self, state, progress=None):
        # Orb retired — pills + progress bar carry render state now.
        # Kept as no-op: _reset_stages/_set_stage still call it.
        # Deleted in a cleanup which caused:
        # "'_tkinter.tkapp' object has no attribute '_orb_state'" on GENERATE.
        # Guard: swallow any AttributeError from tkinter internals.
        try:
            return
        except AttributeError:
            return
        except Exception:
            return

    def _reset_stages(self):
        self.stage_idx = -1
        try:
            self._orb_state("idle", 0.0)
        except Exception:
            pass
        for pill in getattr(self, "stage_pills", []):
            try:
                pill.configure(fg_color=RAISED, border_color=HAIRLINE_STRONG,
                               text_color=MUTED)
            except Exception:  # noqa: BLE001
                pass

    def _set_stage(self, idx: int, failed: bool = False):
        """Light pills: <idx done, ==idx active, >idx dim. Orb mirrors it."""
        self.stage_idx = idx
        n = len(STAGES)
        # v5: footer dot carries state too (solid colors, no blinking —
        # blinking was voted trash). Idle gray, working blue, done green.
        try:
            if failed:
                self.pulse_dot.configure(text_color=DANGER)
            elif idx >= n:
                self.pulse_dot.configure(text_color=SUCCESS)
            elif idx >= 0:
                self.pulse_dot.configure(text_color=ACCENT)
            else:
                self.pulse_dot.configure(text_color=FAINT)
        except Exception:  # noqa: BLE001
            pass
        if failed:
            try: self._orb_state("failed", idx / n)
            except Exception: pass
        elif idx >= n:
            try: self._orb_state("done", 1.0)
            except Exception: pass
        else:
            try: self._orb_state("working", idx / n)
            except Exception: pass
        for i, pill in enumerate(getattr(self, "stage_pills", [])):
            try:
                if failed and i == idx:
                    pill.configure(fg_color=DANGER_BG, border_color=DANGER,
                                   text_color=DANGER)
                elif i < idx:
                    pill.configure(fg_color=SUCCESS_BG,
                                   border_color=SUCCESS,
                                   text_color=SUCCESS)
                elif i == idx:
                    pill.configure(fg_color=ACCENT_SOFT,
                                   border_color=ACCENT,
                                   text_color=ACCENT)
                else:
                    pill.configure(fg_color=RAISED, border_color=HAIRLINE_STRONG,
                                   text_color=MUTED)
            except Exception:  # noqa: BLE001
                pass
        try:
            self.progress.set(min(1.0, max(0.0, idx / len(STAGES))))
        except Exception:  # noqa: BLE001
            pass

    def _scan_stage(self, text: str):
        """Feed pipeline markers from the log into pills + progress."""
        for n in ("1", "2", "3", "4", "5", "6"):
            if f"--- [{n}/6]" in text:
                if n == "1":
                    # A fresh run: let it write its own failure row.
                    self._run_failed_recorded = False
                self._set_stage(int(n) - 1)
                return
        if "--- [7/7]" in text:
            self._set_stage(6)  # upload stage active
            return
        if "Upload successful!" in text:
            self._set_stage(len(STAGES))  # all 7 done, incl. Uploaded
        elif "PIPELINE COMPLETE" in text:
            # Local-only renders skip upload: still all-done, but leave the
            # Uploaded pill honestly dim unless an upload really happened.
            if getattr(self, "stage_idx", -1) < 6:
                self._set_stage(6)
        elif "PIPELINE FAILED" in text or "Budget exceeded" in text:
            self._set_stage(max(0, self.stage_idx), failed=True)
            if not getattr(self, "_run_failed_recorded", False):
                self._run_failed_recorded = True
                record_failed_run(max(0, self.stage_idx), text.strip())

    def _append(self, text: str):
        self.log.configure(state="normal")
        start = self.log.index("end-1c")
        self.log.insert("end", text)
        try:
            self._scan_stage(text)
        except Exception:  # noqa: BLE001
            pass
        try:
            tag = ""
            if "--- [" in text or "PIPELINE COMPLETE" in text or "DONE." in text:
                tag = "stage" if "--- [" in text else "good"
            elif "PIPELINE FAILED" in text or "ERROR" in text or "Traceback" in text:
                tag = "bad"
            elif "WARNING" in text or "■" in text or "reject" in text:
                tag = "warn"
            elif "score" in text and ("/100" in text or "Semantic audit" in text):
                tag = "good"
            if tag:
                self.log.tag_add(tag, start, "end-1c")
        except Exception:  # noqa: BLE001
            pass
        try:
            lines = int(self.log.index("end-1c").split(".")[0])
            if lines > LOG_MAX_LINES:
                self.log.delete("1.0", f"{lines - LOG_MAX_LINES}.0")
        except Exception:  # noqa: BLE001
            pass
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll_log(self):
        try:
            while True:
                msg = self.log_q.get_nowait()
                self._append(msg)
                # Dynamic Status Update: link log markers to status bar
                if "--- [" in msg:
                    stage_num = "".join(filter(str.isdigit, msg))
                    if stage_num:
                        idx = int(stage_num) - 1
                        if 0 <= idx < len(STAGES):
                            self.status.set(f"JOJO is now {STAGES[idx]}ing... ({stage_num}/{len(STAGES)})")
                elif "PIPELINE COMPLETE" in msg:
                    self.status.set("All done. Your video is ready.")
                elif "PIPELINE FAILED" in msg or "ERROR" in msg:
                    self.status.set("Something went wrong. Check the log.")
                    self._details_show()
        except queue.Empty:
            pass
        if self.worker and self.worker.is_alive() \
                and not getattr(self, "_in_break", False):
            el = time.time() - self.run_start
            try:
                self.pulse_dot.configure(text_color=ACCENT)
                self.nav_dot.configure(text="● working", text_color=ACCENT)
            except Exception:  # noqa: BLE001
                pass
            idx = getattr(self, "stage_idx", -1)
            if idx >= 0 and idx < len(STAGES):
                done = idx + 1
                eta = int(el / done * (len(STAGES) - done)) if done > 0 else 0
                # Keep the detailed timer, but use the "Friendly" prefix from the marker
                self.status.set(
                    f"{STAGES[idx]} {done}/{len(STAGES)} · ETA ~{eta}s · "
                    f"{int(el // 60)}:{int(el % 60):02d} elapsed.")
            else:
                self.status.set(f"Working... {int(el // 60)}:{int(el % 60):02d} elapsed. "
                                 f"You can keep using your PC.")
        # Realtime scoreboard: cheap glob+ledger read every ~5s, plus explicit
        # refreshes on run completion. Counters never lie by more than seconds.
        self._poll_n = getattr(self, "_poll_n", 0) + 1
        if self._poll_n % 10 == 0:
            try:
                self._refresh_dashboard()
            except Exception:  # noqa: BLE001
                pass
        self.after(500, self._poll_log)

    # Naming note: finding topics does NOT fill this box any more — it is a
    # job list, and only what he types or explicitly queues belongs to it.
    _BATCH_HINT = ("Topics listed here are all rendered — one per line. "
                   "Leave empty to render the single topic you typed.")

    def _topics(self) -> list[str]:
        # Ideas page is lazy: GENERATE without ever visiting it must still
        # see the batch box. Build on demand, then read.
        # Batch wins over the single Topic box (one line = one video) AND
        # SAYS SO — silent override rendered the wrong video twice
        # (typed pet, batch still held scout lines). Never raises.
        self._ensure_page("Ideas")
        try:
            batch = [line.strip() for line in
                     self.batch.get("1.0", "end").splitlines()
                     if line.strip() and not line.strip().startswith(self._BATCH_HINT)]
        except Exception:  # noqa: BLE001
            batch = []
        if batch:
            try:
                self._batch_source = True
            except Exception:  # noqa: BLE001
                pass
            return batch
        try:
            self._batch_source = False
        except Exception:  # noqa: BLE001
            pass
        try:
            single = self.topic.get().strip()
        except Exception:  # noqa: BLE001
            single = ""
        return [single] if single else []

    def _load_voices(self):
        try:
            from tts_engine import VOICE_CHOICES
            _choices = dict(VOICE_CHOICES)
            # JOJO local voice appears ONLY where it can actually run
            # (Python < 3.12 + packages + reference). Everywhere else the
            # list stays clean — no dead options, ever.
            try:
                from jojo_voice import available as _xv
                if _xv():
                    _choices["Arabic Local XTTS (personal)"] = "xtts-arabic"
            except Exception:  # noqa: BLE001
                pass
            self.voice_box.configure(values=list(_choices.keys()))
            self._voices = _choices
        except Exception:  # noqa: BLE001
            self._voices = {"English Female - Heart (offline)": "kokoro-heart"}
            self.voice_box.configure(values=list(self._voices.keys()))

    def selected_voice(self) -> str:
        # The box is the control: every voice read applies the process env
        # so renders AND previews obey it (.env stays the headless path).
        try:
            import os as _osVF
            if bool(self.voice_fallback.get()):
                _osVF.environ["VOICE_FALLBACK"] = "allow"
            else:
                _osVF.environ.pop("VOICE_FALLBACK", None)
        except Exception:  # noqa: BLE001
            pass
        from tts_engine import voice_from_label
        _key, _note = voice_from_label(self.voice_label.get(),
                                       self._voices)[1:]
        if _note and _note != getattr(self, "_voice_note", None):
            self._voice_note = _note
            print(f"   Voice: {_note}")
        return _key

    def _watermark(self):
        """Brand handle or None (toggle off). Never raises."""
        try:
            if not self.watermark.get():
                return None
            return (self.brand_handle.get() or "").strip() or BRAND_HANDLE
        except Exception:  # noqa: BLE001
            return BRAND_HANDLE

    def _reels_url_str(self) -> str:
        """Reels URL box value, or '' when the Channel page was never
        built (lazy pages). Never raises."""
        try:
            box = getattr(self, "reels_url", None)
            if box is None:
                return ""
            return (box.get() or "").strip()
        except Exception:  # noqa: BLE001
            return ""

    # ---- settings persistence ----
    def _save_settings(self):
        try:
            try:
                _clips_live = max(1, min(4, int(self.clips_str.get() or 2)))
            except Exception:  # noqa: BLE001
                _clips_live = 2
            try:
                self.clips.set(_clips_live)
            except Exception:  # noqa: BLE001
                pass
            # Update central state before saving
            self.app_state.update(
                niche=self.niche.get(),
                voice=self.voice_label.get(),
                clips=_clips_live,
                upload=bool(self.upload.get() and self.review.get()),
                reels_upload=self.reels_upload.get(),
                topic=self.topic.get() if hasattr(self, "topic") and self.topic else "",
                video_title=self.video_title.get() if hasattr(self, "video_title") and self.video_title else "",
                reels_url=self._reels_url_str(),
                # The RESOLVED handle, never the checkbox. run_pipeline() puts
                # "@JojoMoneyTips" in app_state, called _save_settings() right
                # after, and this line overwrote it with True — cfg was then
                # read from app_state, so the pipeline got a bool and every
                # video of a 15-video batch died at the caption step
                # ('bool' object has no attribute 'startswith'), 3 minutes in.
                watermark=self._watermark(),
                stagger=self.stagger.get(),
                review=self.review.get(),
                visual=self.visual.get(),
                fast=self.fast.get(),
                brand_handle=self.brand_handle.get() if hasattr(self, "brand_handle") and self.brand_handle else "",
                thumb_style=self.thumb_style.get(),
                voice_fallback=bool(self.voice_fallback.get()),
            )
            SETTINGS_FILE.write_text(json.dumps({
                **self.app_state.to_dict(),
                "settings_v": 7,
            }))
            # Taste gate on settings save: a shouting saved title files a
            # receipt now instead of dying at the muzzle later.
            try:
                from content_gen import title_taste as _ttS
                _tok, _treas = _ttS(self.video_title.get() or "")
                if (self.video_title.get() or "").strip() and not _tok:
                    from failreceipt import emit as _emitT
                    _emitT("title", f"saved title fails taste: "
                           f"{'; '.join(_treas)[:120]}",
                           "sharpen before ship", -1.0, "")
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass

    def _restore_settings(self):
        try:
            if not SETTINGS_FILE.exists():
                return
            s = json.loads(SETTINGS_FILE.read_text())
            self.app_state.from_dict(s)
            if s.get("niche") in NICHES:
                self.niche.set(s["niche"])
                self._sync_topic_hint()
            if s.get("voice") in (self.voice_box.cget("values") or []):
                self.voice_label.set(s["voice"])
            elif s.get("voice") and getattr(self, "_voices", None):
                # A relabelled list can leave the saved name a ghost
                # (measured: "English Male - Michael", retired only from the
                # labels, never from his settings). Dropping it silently put a
                # different person in the video than the one he chose, so
                # resolve the name and show the label that actually answers it.
                from tts_engine import voice_from_label
                _lab, _key, _note = voice_from_label(
                    s["voice"], self._voices)
                if _lab in (self.voice_box.cget("values") or []):
                    self.voice_label.set(_lab)
                    print(f"   Voice: {_note}")
            try:
                self.voice_fallback.set(bool(s.get("voice_fallback", False)))
            except Exception:  # noqa: BLE001
                pass
            try:
                self.clips.set(max(1, min(4, int(s.get("clips", 2)))))
            except Exception:  # noqa: BLE001
                pass
            self.clips_str.set(str(self.clips.get()))
            self.upload.set(bool(s.get("upload", False)))
            self.reels_upload.set(bool(s.get("reels_upload", False)))
            for key, widget in (("topic", self.topic), ("title", self.video_title)):
                try:
                    if s.get(key):
                        widget.delete(0, "end")
                        widget.insert(0, s[key])
                except Exception:  # noqa: BLE001
                    pass
            try:
                _ru = getattr(self, "reels_url", None)
                if _ru is not None and s.get("reels_url"):
                    _ru.delete(0, "end")
                    _ru.insert(0, s["reels_url"])
            except Exception:  # noqa: BLE001
                pass
            if "watermark" in s:
                self.watermark.set(bool(s["watermark"]))
            if "stagger" in s:
                self.stagger.set(bool(s["stagger"]))
            if "review" in s:
                self.review.set(bool(s["review"]))
            # Migration: H-2 disarms ship-defaults, v7 re-disarms plus
            # save-block. Files older than v7 get upload OFF + review ON
            # once (one click must never equal public slop). Owner-ordered,
            # same pass as widget defaults.
            if s.get("settings_v", 0) < 7:
                self.upload.set(False)
                self.review.set(True)
                self._save_settings()
            if "visual" in s:
                self.visual.set(bool(s["visual"]))
            if "fast" in s:
                self.fast.set(bool(s["fast"]))
            try:
                if s.get("brand_handle"):
                    self.brand_handle.set(s["brand_handle"])
            except Exception:  # noqa: BLE001
                pass
            if s.get("thumb_style") in ("auto", "money", "clean"):
                try:
                    self.thumb_style.set(s["thumb_style"])
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            pass

    def _on_close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askokcancel("Render in progress",
                                          "A video is still rendering in the background.\n"
                                          "Quit anyway? (The render will stop.)"):
                return
        self._save_settings()
        try:
            import windnd as _wd
            if hasattr(_wd, "unhook_dropfiles"):
                _wd.unhook_dropfiles(self.drop_label)
        except Exception:  # noqa: BLE001
            pass
        try:
            tray = getattr(notify, "_tray", None)
            if tray is not None:
                tray.stop()
        except Exception:  # noqa: BLE001
            pass
        _unmark_app_running()
        self.destroy()

    # ================= tray =================
    def _tray_image(self):
        try:
            from PIL import Image
            icon = BASE_DIR / "assets" / "app.ico"
            if icon.exists():
                return Image.open(icon)
        except Exception:  # noqa: BLE001
            pass
        try:
            from PIL import Image as _I
            return _I.new("RGB", (64, 64), (0, 255, 127))
        except Exception:  # noqa: BLE001
            return None

    def _start_tray(self):
        try:
            import pystray
            from pystray import MenuItem as _MI, Menu as _M
            image = self._tray_image()
            if image is None:
                return
            tray = pystray.Icon(
                "JOJO Studio", image, "JOJO Studio",
                menu=_M(
                    _MI("Show", lambda: self.after(0, self._tray_show),
                        default=True),
                    _MI("Quit", lambda: self.after(0, self._tray_quit)),
                ))
            notify._tray = tray
            threading.Thread(target=tray.run, daemon=True).start()
        except Exception:  # noqa: BLE001
            pass

    def _on_minimize(self, _event=None):
        if self.state() == "iconic":
            self.withdraw()
            notify("JOJO Studio", "Running in the background. I'll tap you when done.")

    def _tray_show(self):
        self.deiconify()
        self.lift()

    def _tray_quit(self):
        try:
            tray = getattr(notify, "_tray", None)
            if tray is not None:
                tray.stop()
        except Exception:  # noqa: BLE001
            pass
        self._on_close()

    # ================= actions =================
    def preview_script(self):
        from content_gen import ContentGenerator
        topics = self._topics()
        if not topics:
            messagebox.showwarning("No topic", "Enter a topic or scout some first.")
            return
        gen = ContentGenerator(self.niche.get())
        for t in topics:
            self._append(f"\n=== SCRIPT: {t} ===\n")
            for s in gen.generate_script(t):
                self._append(f"[{s['section']}] {s['text']}\n")
            meta = gen.generate_metadata(t)
            self._append(f"Title: {meta['title']}\n")
        self._show_page("Make")

    def preview_voice(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        if getattr(self, "_preview_busy", False):
            return  # one voice at a time — layers talk over each other
        voice = self.selected_voice()  # snapshot on UI thread
        self._preview_busy = True
        try:
            self._set_btn(self.btn_preview_voice, False)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Rendering voice preview...")
        threading.Thread(target=self._preview_work, args=(voice,), daemon=True).start()

    def _preview_work(self, voice: str):
        try:
            from tts_engine import preview_voice
            out = str(OUTPUT_DIR / ".voice_preview.mp3")
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            asyncio.run(preview_voice(voice, out))
            # B40: play it in process. open_file() handed the mp3 to the OS
            # association, so Groove Music opened over the user's window and
            # took his focus -- which he reads as the product leaving.
            import voice_player as VP
            ok, why = VP.play(out)
            if ok:
                self.log_q.put("\nVoice preview playing here.\n")
            else:
                # Saved but not playing: say exactly that, never "Playing…"
                # while silent.
                self.log_q.put("\nVoice preview saved but could not play "
                               f"in the app: {why or 'no player'} — open "
                               ".voice_preview.mp3 in output/.\n")
            self.after(0, lambda: self.status.set("Ready."))
            self.after(0, lambda: self._preview_done())
        except Exception as e:  # noqa: BLE001
            # Explicit, not silent: a preview that can't speak the voice's
            # own language says so instead of accent-reading (HAX: never
            # let the user mistake a broken demo for the product).
            self.log_q.put(f"\nVoice preview failed: {e}\n")
            self.after(0, lambda: self.status.set("Preview failed - see log."))
            self.after(0, lambda _m=str(e): messagebox.showwarning(
                "Preview unavailable", _m))
            self.after(0, lambda: self._preview_done())

    def _preview_done(self):
        """v22: release the preview guard on every exit path."""
        try:
            self._preview_busy = False
            self._set_btn(self.btn_preview_voice, True)
        except Exception:  # noqa: BLE001
            pass

    def connect_youtube(self):
        """Explicit Connect is the only UI path allowed to launch OAuth."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        generation = self._account_runner().invalidate("yt")
        self._connect_generation = generation
        self._acct_generation = generation
        self._youtube_connecting = True
        self.status.set("Waiting for YouTube login in browser...")
        threading.Thread(target=self._connect_work, args=(generation,),
                         daemon=True).start()

    def _connect_work(self, generation):
        try:
            from upload_engine import (YouTubeSetupRequired,
                                       get_authenticated_service, connection_status)
            from connection_checks import ProbeResult
            get_authenticated_service(timeout=120, force_browser=True)
            result = connection_status(generation=generation)
        except YouTubeSetupRequired as exc:
            result = ProbeResult("youtube", "misconfigured", exc.detail,
                                 generation=generation)
        except Exception as exc:  # noqa: BLE001 - OAuth errors can echo secrets
            from connection_checks import failure_result
            result = failure_result("youtube", exc, generation)
        if result.generation != self._account_runner().generation("yt"):
            return
        self.log_q.put(f"\nYouTube: {result.state} - {result.detail}\n")

        def _done():
            if result.generation != self._account_runner().generation("yt"):
                return
            self._youtube_connecting = False
            self.status.set(f"YouTube: {result.detail}")
            self._apply_account_result("yt", result)

        self.after(0, _done)

    def import_credentials(self):
        """Install a fresh client_secrets.json downloaded from Cloud Console."""
        src = filedialog.askopenfilename(
            title="Select the OAuth client JSON from Google Cloud",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")])
        if not src:
            return
        try:
            from upload_engine import import_secrets
            self._account_runner().invalidate("yt")
            self._youtube_connecting = False
            hint = import_secrets(src)
            self._append(f"\nNew YouTube credentials installed ({hint}).\n"
                         f"Old file backed up. Now click Connect YouTube.\n")
            self.status.set("Credentials installed. Click Connect YouTube.")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Import failed", str(e))

    def _load_reels_creds(self):
        """Fill empty fields from .env; connection checks run separately."""
        try:
            from dotenv import dotenv_values
            values = dotenv_values(BASE_DIR / ".env")
        except Exception:  # noqa: BLE001
            values = {}
        for box, key in ((getattr(self, "ig_user", None), "IG_USER_ID"),
                         (getattr(self, "ig_token", None), "IG_ACCESS_TOKEN")):
            try:
                if box is not None and not box.get().strip():
                    box.insert(0, values.get(key) or "")
            except Exception:  # noqa: BLE001
                pass

    def connect_instagram(self):
        """Open official Meta setup without changing or testing saved credentials."""
        try:
            from reels_engine import open_instagram_setup
            detail = open_instagram_setup()
            self.status.set("Instagram setup opened in the browser.")
            self.ig_badge.configure(text="Meta setup opened", fg_color=WARNING_BG,
                                    text_color=WARNING)
            if getattr(self, "ig_detail", None) is not None:
                self.ig_detail.configure(text=detail)
            self._toast("Meta setup opened. Paste the new ID and token, then Test.",
                        "info")
        except Exception:  # noqa: BLE001
            self._toast("Could not open Meta setup. Use 'Where do I get these?'.",
                        "error")

    def save_reels_creds(self):
        try:
            from reels_engine import save_credentials
            saved = save_credentials(self.ig_user.get().strip(),
                                     self.ig_token.get().strip())
            self._account_runner().invalidate("ig")
            self.ig_badge.configure(text="Testing saved snapshot",
                                    fg_color=WARNING_BG, text_color=WARNING)
            if getattr(self, "ig_detail", None) is not None:
                self.ig_detail.configure(
                    text="Instagram credentials saved; testing the saved snapshot."
                    if saved["configured"] else "Instagram credentials cleared.")
            self._toast("Instagram credentials saved; testing the saved snapshot."
                        if saved["configured"] else "Instagram credentials cleared.",
                        "success")
            self._start_account_probe(("ig",), notify=True)
        except Exception as e:  # noqa: BLE001 - backend errors are sanitized
            self.ig_badge.configure(text="Save failed", fg_color=DANGER_BG,
                                    text_color=DANGER)
            if getattr(self, "ig_detail", None) is not None:
                self.ig_detail.configure(text=str(e))
            messagebox.showerror("Save failed", str(e))

    def autofill_reels_link(self):
        """One-click: mirror latest _final.mp4 to Dropbox, fill public link.
        No phone, no manual upload — Meta pulls straight from Dropbox."""
        try:
            paths = self._history_paths()
            src = self.last_output if self.last_output and os.path.exists(self.last_output) \
                else (str(paths[0]) if paths else "")
            if not src:
                messagebox.showinfo("Nothing yet", "No finished video found.")
                return
            self.status.set("Mirroring to Dropbox...")
            from reels_engine import dropbox_link, reels_spec_check
            ok, detail = reels_spec_check(src)
            if not ok:
                messagebox.showwarning("Not reel-ready", detail)
                return
            url = dropbox_link(src)
            self.reels_url.delete(0, "end")
            self.reels_url.insert(0, url)
            self.status.set("Dropbox link ready — hit Post Last Reel.")
            self._append(f"\nDropbox mirror ready: {url[:90]}...\n")
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Auto-Link failed", str(e)[:400])

    def post_reels(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        if getattr(self, "_reels_busy", False):
            return  # publish already in flight — twins forbidden
        url = self.reels_url.get().strip()
        if not url:
            messagebox.showwarning(
                "No video link",
                "Instagram pulls the file from a PUBLIC direct .mp4 link.\n"
                "Upload the finished mp4 somewhere public (e.g. Dropbox link),\n"
                "paste the link here, then post.")
            return
        paths = self._history_paths()
        if not paths and (not self.last_output or not os.path.exists(self.last_output)):
            messagebox.showinfo("Nothing yet", "No finished video found.")
            return
        # Snapshot for the thread (Tkinter is not thread-safe) + derive the
        # caption from the ACTUAL video file, not a fresh random title.
        src = self.last_output if self.last_output and os.path.exists(self.last_output) \
            else str(paths[0])
        niche = self.niche.get()
        self._reels_busy = True
        try:
            self._set_btn(self.btn_post_reel, False)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Posting reel to Instagram...")
        threading.Thread(target=self._reels_work, args=(url, src, niche),
                         daemon=True).start()

    def _reels_work(self, url: str, video_path: str, niche: str):
        try:
            from reels_engine import post_reel
            from pathlib import Path as _P
            stem = _P(video_path).stem
            if stem.endswith("_final"):
                stem = stem[:-len("_final")]
            # run_id = {safe_topic}_{YYYYMMDD}_{HHMMSS}: strip timestamp tail
            topic = "_".join(stem.split("_")[:-2]) or stem
            topic = topic.replace("_", " ")
            from content_gen import ContentGenerator
            gen = ContentGenerator(niche)
            meta = gen.generate_metadata(topic)
            niche_tags = {
                "fitness": ["reels", "fitness", "workout", "weightloss",
                            "gym", "health"],
                "motivation": ["reels", "motivation", "mindset", "discipline",
                               "success", "goals"],
                "food": ["reels", "food", "cooking", "recipes",
                         "mealprep", "budgetmeals"],
                "movies": ["reels", "movies", "moviefacts", "didyouknow",
                            "hollywood", "cinema"],
                "stories": ["reels", "scarystories", "storytime", "myths",
                            "horror", "mystery"],
            }
            tags = niche_tags.get(niche.lower(),
                                  ["reels", "money", "sidehustle",
                                   "passiveincome", "entrepreneur"])
            caption = f"{meta['title']}\n.\n.\n" + " ".join(f"#{t}" for t in tags[:8])
            # Reel cover: thumbnail png via Dropbox, else Meta freezes
            # frame 0 (black). Cover failure never blocks the post.
            cover_url = None
            try:
                from reels_engine import cover_for_video, dropbox_image_link
                _cover = cover_for_video(video_path)
                if _cover:
                    cover_url = dropbox_image_link(_cover)
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"\n[Reels] cover skipped ({e}) — posting anyway.\n")
            media_id = post_reel(url, caption, cover_url=cover_url)
            self.log_q.put(f"\nReel published! Media id: {media_id}\n")
            self.after(0, lambda: self.status.set("Reel published!"))
            self.after(0, lambda: self._reels_done())
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nReels post failed: {e}\n")
            self.after(0, lambda: self.status.set("Reels failed - see log."))
            self.after(0, lambda: self._reels_done())

    def _reels_done(self):
        """v21: release the publish guard on every exit path."""
        try:
            self._reels_busy = False
            self._set_btn(self.btn_post_reel, True)
        except Exception:  # noqa: BLE001
            pass

    def _scout_busy(self, busy: bool):
        """v18: scout pair paints together; double-tap can't fork runs."""
        try:
            self._set_btn(self.btn_scout_yt, not busy)
            self._set_btn(self.btn_scout_ig, not busy)
        except Exception:  # noqa: BLE001
            pass

    def scout_topics(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting trending topics...")
        self._scout_busy(True)
        self._toast("Scouting YouTube topics...", "info")
        threading.Thread(target=self._scout_work, args=(niche, "youtube"),
                         daemon=True).start()

    def scout_ig_topics(self):
        """Instagram-native scout: reels seeds + reels scoring. Same demand
        source (stated honestly), different rules — IG topics compete on
        hooks and brevity, not search intent."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting IG topics...")
        self._scout_busy(True)
        threading.Thread(target=self._scout_work, args=(niche, "instagram"),
                         daemon=True).start()

    def _scout_work(self, niche: str, platform: str = "youtube"):
        try:
            from scout_engine import scout_with_evidence
            items = scout_with_evidence(niche, 15, platform)
            topics = [t for t, _ in items]
            tag = "IG" if platform == "instagram" else "YT"
            if not topics:
                self.log_q.put(f"\nScout ({tag}) found nothing (network?). Try again.\n")
            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n" +
                               "\n".join(lines) + "\n")
                self.after(0, lambda: self._offer_scouted(topics))
            self.after(0, lambda: self.status.set("Ready."))
            self.after(0, lambda: self._scout_busy(False))
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nScout failed: {e}\n")
            self.after(0, lambda: self.status.set("Scout failed - see log."))
            self.after(0, lambda: self._scout_busy(False))

    def _reveal(self, w):
        """Scroll this widget's page until it is inside the viewport.

        Scout results used to land at y=855 in an 841px page: built, mapped,
        and completely below the fold, so pressing Scout YouTube looked like
        nothing happened. Any new content that appears below what he is
        already looking at goes through here or it does not count as shown."""
        try:
            if w is None:
                return
            p = w
            while p is not None and not hasattr(p, "_parent_canvas"):
                p = p.master
            if p is None:
                return
            cvs = p._parent_canvas
            w.update_idletasks()
            cvs.update_idletasks()
            view_h = cvs.winfo_height()
            _reg = cvs.bbox("all")
            total = (_reg[3] if _reg else 0) or 0
            if view_h <= 0 or total <= view_h:
                return
            top = w.winfo_rooty() - cvs.winfo_rooty()
            if 0 <= top and top + w.winfo_height() <= view_h:
                return  # already fully on screen
            abs_top = top + cvs.yview()[0] * total
            cvs.yview_moveto(max(0.0, min(1.0, (abs_top - 12) / total)))
        except Exception as e:  # noqa: BLE001
            _jlog("_reveal", e)

    def _offer_scouted(self, topics):
        """Scout results are a SUGGESTION, never a job. They used to land
        straight in the topic list box, which outranks the Topic box — so
        one typed title became a 15-video batch he never asked for. Now
        they only appear as tappable cards plus an explicit queue button."""
        try:
            self._ensure_page("Ideas")
            self._scouted_topics = list(topics or [])
            self._fill_topic_cards(self._scouted_topics)
            try:
                self._queue_btn.configure(
                    text=f"Queue all {len(self._scouted_topics)}")
            except Exception:  # noqa: BLE001
                pass
            self._append(f"\n{len(self._scouted_topics)} demand-proven "
                         f"topics ready. Tap one on the Topics page to "
                         f"render just that one — press "
                         f"'Queue all {len(self._scouted_topics)}' only if "
                         f"you want all of them as a batch.\n")
            # The card lists six; the queue takes all of them. Say so on the
            # card, or six buttons look like the whole find.
            try:
                self._cards_label.configure(
                    text=f"Tap a topic to render just that one "
                         f"(showing {min(6, len(self._scouted_topics))} of "
                         f"{len(self._scouted_topics)}):")
            except Exception:  # noqa: BLE001
                pass
            self._show_page("Ideas")
            # Show them, don't just build them: the results sit under the
            # topic list, off the screen he is looking at.
            self.after(140, lambda: self._reveal(self._cards_card))
            try:
                self._toast(f"{len(self._scouted_topics)} topics ready — "
                            f"tap one, or queue all", "info")
            except Exception:  # noqa: BLE001
                pass
        except Exception as e:  # noqa: BLE001
            _jlog("_offer_scouted", e)

    def _queue_scouted(self):
        """Explicit batch: load the scouted list into the topic list box."""
        try:
            topics = list(getattr(self, "_scouted_topics", []) or [])
            if not topics:
                self._append("\nNothing to queue — find topics first.\n")
                return
            self._fill_batch(topics)
            self.status.set(f"{len(topics)} topics queued — GENERATE will "
                            f"render all {len(topics)}.")
        except Exception as e:  # noqa: BLE001
            _jlog("_queue_scouted", e)

    def _fill_batch(self, topics):
        self._ensure_page("Ideas")
        self.batch.delete("1.0", "end")
        self.batch.configure(text_color=INK)
        self.batch.insert("1.0", "\n".join(topics))
        self._fill_topic_cards(topics)
        self._show_page("Ideas")

    def _fill_topic_cards(self, topics):
        """Tappable topic buttons (max 6). Never raises."""
        try:
            cards_frame = self._cards_frame
            if cards_frame is None:
                return
            for w in list(cards_frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            for t in (topics or [])[:6]:
                jbtn(
                    cards_frame, f"Run this topic: {t[:60]}", "outline",
                    lambda _t=t: self._pick_topic_card(_t),
                    height=H_MD, anchor="w").pack(fill="x", pady=(0, S_4))
            # The card only exists once there is something to tap.
            _cc = getattr(self, "_cards_card", None)
            if _cc is not None:
                if topics:
                    _cc.pack(fill="x", pady=(0, CARD_GAP))
                else:
                    _cc.pack_forget()
        except Exception:  # noqa: BLE001
            pass

    def _pick_topic_card(self, topic: str):
        """One tap: fill Topic, go Make. Never raises."""
        try:
            self.topic.delete(0, "end")
            self.topic.insert(0, topic)
            self._show_page("Make")
            self.status.set(f"Topic set: {topic[:60]} — hit GENERATE.")
        except Exception:  # noqa: BLE001
            pass

    def _clear_batch(self):
        """Empty the topic list. Destructive, so it asks first: this box is
        where a scouted list of thirty topics lives, and one stray click used
        to throw it away with no warning and no undo."""
        try:
            _txt = self.batch.get("1.0", "end-1c").strip()
            if _txt and _txt != self._BATCH_HINT.strip():
                if not messagebox.askyesno(
                        "Clear the topic list?",
                        "This removes every topic in the list. They cannot be "
                        "brought back except by scouting again."):
                    return
            self._batch_hint()
            self._fill_topic_cards([])
        except Exception:  # noqa: BLE001
            pass

    def show_retention(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        if getattr(self, "_retention_busy", False):
            return  # fetch already in flight — quota is not free
        self._retention_busy = True
        try:
            self._set_btn(self.btn_retention, False)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Fetching retention data...")
        threading.Thread(target=self._retention_work, daemon=True).start()

    def _retention_work(self):
        try:
            import googleapiclient.discovery
            from upload_engine import get_credentials
            from analytics_engine import fetch_stats, report_text
            from proc import build_google as _bgR
            creds = get_credentials()
            yt = _bgR("youtube", "v3", creds)
            an = _bgR("youtubeAnalytics", "v2", creds)
            _stats = fetch_stats(yt, an)  # one quota hit, reused below
            self.log_q.put(report_text(_stats))
            try:
                self.after(0, lambda ss=list(_stats): self._fill_growth_bars(ss))
            except Exception:  # noqa: BLE001
                pass
            # Flywheel: winners teach the scout. Cached 24h; needs 2+
            # feed-tested videos or it abstains and scoring stays generic.
            try:
                from analytics_engine import channel_signals
                _sig = channel_signals(_stats)
                if _sig:
                    self.log_q.put(f"\nFlywheel updated: {len(_sig)} winner "
                                   f"signal(s) steering the scout.\n")
                else:
                    self.log_q.put("\nFlywheel: still hungry — needs 2+ videos "
                                   "with 5+ views each.\n")
            except Exception as e:  # noqa: BLE001
                self.log_q.put(f"\nFlywheel skipped ({e}).\n")
            self.after(0, lambda: self.status.set("Ready."))
            self.after(0, lambda: self._retention_done())
        except Exception as e:  # noqa: BLE001
            msg = str(e)
            hint = ("\nHint: enable 'YouTube Analytics API' in Cloud Console "
                    "-> Library, then Connect YouTube once for the new permission.\n"
                    if "403" in msg or "disabled" in msg.lower() else "\n")
            self.log_q.put(f"\nRetention failed: {msg}{hint}")
            self.after(0, lambda: self.status.set("Retention failed - see log."))
            self.after(0, lambda: self._retention_done())

    def _retention_done(self):
        """v19: release the in-flight guard on every exit path."""
        try:
            self._retention_busy = False
            self._set_btn(self.btn_retention, True)
        except Exception:  # noqa: BLE001
            pass

    def health_check(self):
        def work():
            try:
                from health import run_all
                self.log_q.put("\n--- HEALTH CHECK ---\n")
                ok_all = True
                for name, ok, detail in run_all():
                    self.log_q.put(f"[{'OK' if ok else 'FAIL'}] {name}: {detail}\n")
                    ok_all = ok_all and ok
                self.after(0, lambda: self.status.set(
                    "Health: all systems go." if ok_all
                    else "Health: issues found - see log."))
            except Exception:  # noqa: BLE001
                self.log_q.put("Health check crashed; see the account probes.\n")
        threading.Thread(target=work, daemon=True).start()

    def _set_btn(self, btn, enabled: bool):
        """v15: buttons paint their state, not just their label. Saturated
        buttons go real-disabled (grey bg + grey text) instead of muddy
        brand-color + grey text (the 'broken, not disabled' look).
        Secondary inset buttons keep their bg. Originals recorded on first
        call, restored on enable. Never raises."""
        try:
            if not hasattr(self, "_btn_paint"):
                self._btn_paint = {}
            key = id(btn)
            if key not in self._btn_paint:
                self._btn_paint[key] = (btn.cget("fg_color"),
                                        btn.cget("text_color"))
            if enabled:
                bg, tx = self._btn_paint[key]
                btn.configure(state="normal", fg_color=bg, text_color=tx)
            else:
                bg, _tx = self._btn_paint[key]
                _dark = {str(c).upper() for c in
                         (CANVAS, SURFACE, RAISED, OVERLAY, HOVER, HAIRLINE,
                          HAIRLINE_STRONG, DISABLED_BG, "transparent")}
                _vals = bg if isinstance(bg, (tuple, list)) else (bg,)
                if any(str(v).upper() in _dark for v in _vals):
                    # Already a dark button: Tk's own disabled state reads
                    # correctly, repainting it would only flatten the ladder.
                    btn.configure(state="disabled")
                else:
                    btn.configure(state="disabled", fg_color=DISABLED_BG,
                                  text_color=DISABLED_TEXT)
        except Exception:  # noqa: BLE001
            try:
                btn.configure(state="disabled" if not enabled else "normal")
            except Exception:  # noqa: BLE001
                pass

    def _busy(self, busy: bool):
        self._set_btn(self.btn_run, not busy)
        try:
            self._set_btn(self.btn_preview, not busy)
        except Exception:
            pass
        # STOP is live for the whole run (mid-render clicks halt after the
        # current video — killing ffmpeg mid-encode would corrupt output).
        # RESUME only lights up after a STOP halt with videos remaining.
        try:
            self._set_btn(self.btn_stop, busy)
        except Exception:  # noqa: BLE001
            pass
        if busy:
            self._reset_stages()
            try:
                self.progress.set(0)
            except Exception:  # noqa: BLE001
                pass
        else:
            try:
                self.pulse_dot.configure(text_color=FAINT)
            except Exception:  # noqa: BLE001
                pass
            try:
                self.nav_dot.configure(text="● idle", text_color=MUTED)
            except Exception:  # noqa: BLE001
                pass

    def request_stop(self):
        """STOP works any time a batch runs: the current video halts at the
        next safe checkpoint (between stages, never mid-encode), then the
        batch halts. RESUME continues the remaining topics."""
        if not (self.worker and self.worker.is_alive()):
            return
        if self.stop_event.is_set():
            return  # already stopping — one log line, no spam
        self.stop_event.set()
        try:
            self._set_btn(self.btn_stop, False)
        except Exception:  # noqa: BLE001
            pass
        self._append("\n■ STOP requested — halting at next safe checkpoint...\n")
        self.status.set("Stopping...")

    def resume_batch(self):
        """Continue the topics left over from a STOP halt."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        state = self.resume_state
        if not state:
            return
        topics, cfg = state
        if not topics:
            return
        self.resume_state = None
        try:
            self._set_btn(self.btn_resume, False)
        except Exception:  # noqa: BLE001
            pass
        self.stop_event.clear()
        self._busy(True)
        self.run_start = time.time()
        self._append(f"\n>>> Resuming {len(topics)} video(s) [{cfg['niche']}] <<<\n")
        self.worker = threading.Thread(target=self._work, args=(topics, cfg), daemon=True)
        self.worker.start()

    def run_pipeline(self):
        # Belt and braces: under pythonw there is no console, so any error
        # here must become a visible popup, never a silent dead button.
        try:
            self.status.set("Starting...")
            self.update_idletasks()

            topics = self._topics()
            if not topics:
                # Handle Director auto-choose on UI thread to keep it simple
                try:
                    from director import issue as _issue_d
                    _d = _issue_d() or {}
                    _t = str((_d or {}).get("topic") or "").strip()
                    if _t:
                        topics = [_t]
                        try:
                            self.niche.set(str((_d or {}).get("niche") or "Finance"))
                        except Exception: pass
                        self._append(f"\nDirector chose: [{self.niche.get()}] {_t}\n")
                except Exception as _e:
                    self._append(f"\nDirector auto-choose failed ({_e})\n")

                if not topics:
                    messagebox.showwarning("No topic", "Director could not choose — type one.")
                    return

            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress. Minimize and keep working.")
                return

            # Snapshot UI state into AppState before threading
            try:
                clips = max(1, min(4, int(self.clips_str.get() or 2)))
            except Exception:
                clips = 2

            # Sync UI to AppState object
            self.app_state.update(
                niche=self.niche.get(),
                upload=self.upload.get(),
                reels_upload=self.reels_upload.get(),
                reels_url=self._reels_url_str(),
                clips=clips,
                voice=self.selected_voice(),
                video_title=self.video_title.get().strip() if hasattr(self, "video_title") and self.video_title else "",
                watermark=self._watermark(),
                stagger=self.stagger.get(),
                review=self.review.get(),
                visual=self.visual.get(),
                fast=self.fast.get()
            )

            self._save_settings()
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()

            # Use AppState as the single source of truth for the worker
            cfg = self.app_state.to_dict()

            # Launch the background worker
            self.worker = threading.Thread(target=self._work, args=(topics, cfg), daemon=True)
            self.worker.start()

        except Exception as e:  # noqa: BLE001
            import traceback as _tb
            _tb.print_exc()
            try:
                messagebox.showerror("Generate failed", f"Could not start the render:\n{e}")
            except Exception: pass
            self._busy(False)


    def _auto_niche_for(self, topic: str) -> str:
        """Niche label for a USER-TYPED topic. Never replaces the topic —
        Auto means 'detect my niche', not 'scout a different video'.
        Scores each money niche by fit-gate + keyword hits; ties go Finance.
        Never raises."""
        try:
            from scout_engine import _NICHE_FIT, _niche_fit
            low = (topic or "").lower()
            best, best_key = "Finance", (-1, -1)
            for n in ("Finance", "Business", "Tech", "Motivation"):
                needs = _NICHE_FIT.get(n.lower(), ())
                hits = sum(1 for w in needs if w and w in low)
                key = (1 if _niche_fit(topic, n) else 0, hits)
                if key > best_key:
                    best, best_key = n, key
            return best
        except Exception:  # noqa: BLE001
            return "Finance"

    def _resolve_auto(self) -> tuple:
        """Auto niche: scout all 4 money niches, crown the hottest topic
        (already labeled with its niche). Only the YouTube channel blocks
        — local drafts are re-shootable. ~400 quota units. Never raises —
        returns (niche, [topic]) or (None, [])."""
        try:
            from scout_engine import scout_with_evidence
            from content_gen import topic_twins
            from main import load_youtube_titles
            _shipped = load_youtube_titles()
            best, best_n = None, None
            for _n in ("Finance", "Business", "Tech", "Motivation"):
                try:
                    _items = scout_with_evidence(_n, 5, "youtube")
                except Exception:  # noqa: BLE001
                    continue
                for _t, _e in _items:
                    try:
                        if topic_twins(_t, _shipped):
                            continue  # crown nothing already aired
                    except Exception:  # noqa: BLE001
                        pass
                    if best is None or _e.get("score", 0) > best[1].get(
                            "score", 0):
                        best, best_n = (_t, _e), _n
            if best is None:
                return None, []
            self.log_q.put(f"\nAuto picked [{best_n}]: {best[0]} "
                           f"(score {best[1].get('score')}).\n")
            return best_n, [best[0]]
        except Exception:  # noqa: BLE001
            return None, []

    def _run_auto_batch(self, topics=None):
        """Auto batch: user topics keep their words, Auto only labels the
        niche per topic (best-fit). Scout-fresh picks happen ONLY when no
        topics were typed (old behavior preserved as fallback).
        Guarded by the worker check like every other entry point."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo(
                    "Busy", "A run is already in progress.")
                return
            from scout_engine import scout_with_evidence
            from content_gen import topic_twins
            from main import load_youtube_titles
            _shipped = load_youtube_titles()
            jobs = []
            if topics:
                # YOUR words win: label each, never replace.
                for _t in topics:
                    _n = self._auto_niche_for(_t)
                    self.log_q.put(f"\nAuto niche [{_n}] for your topic: {_t}\n")
                    jobs.append((_n, _t))
            else:
                for _n in ("Finance", "Business", "Tech", "Motivation"):
                    try:
                        _items = scout_with_evidence(_n, 5, "youtube")
                    except Exception:  # noqa: BLE001
                        continue
                    for _t, _e in _items:
                        try:
                            if topic_twins(_t, _shipped):
                                continue
                        except Exception:  # noqa: BLE001
                            pass
                        try:
                            from scout_engine import _niche_fit as _nf
                            if not _nf(_t, _n):
                                continue  # off-channel viral — never batch it
                        except Exception:  # noqa: BLE001
                            pass
                        jobs.append((_n, _t))
                        break
            if not jobs:
                messagebox.showwarning("Auto found nothing",
                                       "Scout came back empty. Try again.")
                return
            try:
                _clips = max(1, min(4, int(self.clips_str.get() or 2)))
            except Exception:  # noqa: BLE001
                _clips = 2
            base = {"upload": self.upload.get(),
                    "reels_upload": self.reels_upload.get(),
                    "reels_url": self._reels_url_str(),
                    "clips": _clips, "voice": self.selected_voice(),
                    "watermark": self._watermark(),
                    "stagger": self.stagger.get(),
                    "visual": self.visual.get(),
                    "fast": self.fast.get()}
            self._save_settings()
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()
            self._append(f"\n>>> Auto batch: {len(jobs)} video(s), "
                         f"one per niche <<<\n")
            self.worker = threading.Thread(
                target=self._work_auto, args=(jobs, base), daemon=True)
            self.worker.start()
        except Exception as e:  # noqa: BLE001
            try:
                messagebox.showerror("Auto batch failed", str(e))
            except Exception:  # noqa: BLE001
                pass
            self._busy(False)

    def _work_auto(self, jobs: list, base: dict):
        """Sequential per-niche renders through the normal pipeline (STOP,
        voice rotation, stagger and ledgers all apply). Mirrors _work."""
        old_out, old_err = sys.stdout, sys.stderr
        import datetime as _dt
        _logname = f".app_{_dt.date.today().isoformat()}.log"
        sys.stdout = sys.stderr = LogWriter(
            self.log_q, str(OUTPUT_DIR / _logname))
        try:
            from main import run_automation_pipeline
            from tts_engine import rotate_voice
            results, taken, taken_lines = [], [], []
            for idx, (_niche, _topic) in enumerate(jobs):
                if self.stop_event.is_set():
                    break
                try:
                    _v = base["voice"]
                    if len(jobs) > 1:
                        try:
                            _v = rotate_voice(_niche, idx, base["voice"])
                        except Exception:  # noqa: BLE001
                            pass
                    _cfg_title = None
                    _fast = bool(base.get("fast", False)) or int(base.get("clips", 2) or 2) <= 1
                    try:
                        self._company_pre(_topic, _niche, _v)
                    except Exception:  # noqa: BLE001
                        pass
                    _r = asyncio.run(run_automation_pipeline(
                        _niche, _topic, base["upload"], base["clips"], _v,
                        _cfg_title, taken, base["watermark"], None,
                        taken_lines, None, base.get("visual", True),
                        self.stop_event, _fast))
                    try:
                        self._company_post(_topic, _r)
                    except Exception:  # noqa: BLE001
                        pass
                except RuntimeError as e:
                    if "STOPPED_BY_USER" in str(e):
                        self.log_q.put("■ Run halted by STOP.\n")
                        break
                    raise
                results.append({"topic": _topic, "output": _r})
                if _topic != jobs[-1][1]:
                    self.log_q.put("\n--- 10s break before next video ---\n")
                    import time as _t2
                    _t2.sleep(10)
                    if self.stop_event.is_set():
                        break
            ok = [r for r in results if r and r.get("output")]
            if ok:
                self.last_output = ok[-1]["output"]
                self.log_q.put(f"\nDONE. Latest: {self.last_output}\n")
                notify("JOJO Studio: auto batch ready",
                       f"{len(ok)}/{len(jobs)} video(s) finished.")
                self.after(0, self._on_success)
                self.after(0, lambda: self.status.set(
                    f"Complete: {len(ok)}/{len(jobs)} video(s)."))
            else:
                self.after(0, lambda: self.status.set("Run failed - see log."))
                self.after(0, self._details_show)
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nERROR: {e}\n")
            self.after(0, lambda: self.status.set("Run failed - see log."))
            self.after(0, self._details_show)
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            self.after(0, lambda: self._busy(False))

    def _run_pipeline_inner(self):
        topics = self._topics()
        if not topics:
            # Autonomy: empty Topic means employees choose. Director
            # scouts + issues fresh, no manual scout/pick needed.
            try:
                from director import issue as _issue_d
                _d = _issue_d() or {}
                _t = str((_d or {}).get("topic") or "").strip()
                if _t:
                    topics = [_t]
                    try:
                        self.niche.set(str((_d or {}).get("niche")
                                           or "Finance"))
                    except Exception:  # noqa: BLE001
                        pass
                    self._append(f"\nDirector chose: [{self.niche.get()}] "
                                 f"{_t}\n")
            except Exception as _e:  # noqa: BLE001
                self._append(f"\nDirector auto-choose failed ({_e})\n")
            if not topics:
                messagebox.showwarning("No topic",
                                       "Director could not choose — type one.")
                return
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress. Minimize and keep working.")
            return
        if self.niche.get() == "Auto":
            if len(topics) > 1:
                # Auto batch: YOUR topics, each labeled with its best-fit
                # niche. Data labels, batch scale kept, words untouched.
                self._run_auto_batch(topics)
                return
            # Single topic + Auto: keep the typed topic, only detect niche.
            # Scouting a different video here is what burned users (typed X,
            # app rendered gumball). Never replace user words.
            _niche = self._auto_niche_for(topics[0])
            try:
                self.niche.set(_niche)
            except Exception:  # noqa: BLE001
                pass
            self._append(f"\nAuto niche [{_niche}] for your topic "
                         f"(kept your words).\n")
        # Snapshot ALL ui state here (UI thread) - Tkinter is not thread-safe.
        try:
            clips = max(1, min(4, int(self.clips_str.get())))
        except Exception:  # noqa: BLE001
            clips = 2
        self.clips.set(clips)
        cfg = {"niche": self.niche.get(), "upload": self.upload.get(),
               "reels_upload": self.reels_upload.get(),
               "reels_url": self._reels_url_str(),
               "clips": clips,
               "voice": self.selected_voice(),
               "title": self.video_title.get().strip() or None,
               "watermark": self._watermark(),
               "stagger": self.stagger.get(),
               "review": self.review.get(),
               "visual": self.visual.get(),
               "fast": self.fast.get()}
        self._save_settings()
        self._busy(True)
        self.stop_event.clear()
        # Fresh run supersedes any old resume snapshot.
        self.resume_state = None
        try:
            self._set_btn(self.btn_resume, False)
        except Exception:  # noqa: BLE001
            pass
        self.run_start = time.time()
        try:
            if getattr(self, "_batch_source", False):
                self._append(f"\n>>> Starting {len(topics)} video(s) [{cfg['niche']}] "
                             f"<<<\n(batch box — {len(topics)} line(s); "
                             f"Topic box ignored. Clear batch to use Topic.)\n")
            else:
                self._append(f"\n>>> Starting {len(topics)} video(s) [{cfg['niche']}] <<<\n")
        except Exception:  # noqa: BLE001
            self._append(f"\n>>> Starting {len(topics)} video(s) [{cfg['niche']}] <<<\n")
        self.worker = threading.Thread(target=self._work, args=(topics, cfg), daemon=True)
        self.worker.start()

    def _work(self, topics: list[str], cfg: dict):
        old_out, old_err = sys.stdout, sys.stderr
        # Disk log: every run appends to output/.app.log so diagnosis never
        # needs a GUI paste again. Rotation: fresh file per day.
        import datetime as _dt
        _logname = f".app_{_dt.date.today().isoformat()}.log"
        sys.stdout = sys.stderr = LogWriter(
            self.log_q, str(OUTPUT_DIR / _logname))
        try:
            from main import run_automation_pipeline
            results = asyncio.run(self._run_all(run_automation_pipeline, topics, cfg))
            ok = [r for r in results if r]
            stopped = self.stop_event.is_set()
            remaining = topics[len(results):]
            if stopped and remaining:
                # STOP halt: current video finished safely, rest wait for RESUME.
                self.resume_state = (remaining, cfg)
                self.log_q.put(f"\n■ Stopped: {len(ok)}/{len(topics)} done, "
                               f"{len(remaining)} remaining — hit RESUME to continue.\n")
                notify("JOJO Studio: batch stopped",
                       f"{len(ok)}/{len(topics)} done, {len(remaining)} waiting. RESUME when ready.")
                self.after(0, lambda: self.status.set(
                    f"Stopped: {len(ok)}/{len(topics)} done, {len(remaining)} waiting."))
                self.after(0, lambda: self._set_btn(self.btn_resume, True))
                if ok:
                    self.last_output = ok[-1]
                    self.after(0, self._on_success)
            elif ok:
                self.last_output = ok[-1]
                self.log_q.put(f"\nDONE. Latest: {self.last_output}\n")
                _st = f"Complete: {len(ok)}/{len(topics)} video(s)."
                try:
                    _stt = self.status.set
                except Exception:  # noqa: BLE001
                    _stt = None
                if _stt is not None:
                    self.after(0, lambda: notify_status(
                        _stt, "JOJO Studio: videos ready",
                        f"{len(ok)}/{len(topics)} video(s) finished.", _st))
                else:
                    notify("JOJO Studio: videos ready",
                           f"{len(ok)}/{len(topics)} video(s) finished.")
                self.after(0, self._on_success)
            else:
                notify("JOJO Studio: run failed",
                       "No videos finished. Open the app to see the log.")
                self.after(0, lambda: self.status.set("Run failed - see log."))
                self.after(0, self._details_show)
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nERROR: {e}\n")
            notify("JOJO Studio: run crashed",
                   "The render stopped with an error. Open the app to see it.")
            self.after(0, lambda: self.status.set("Run failed - see log."))
            self.after(0, self._details_show)
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            self.after(0, lambda: self._busy(False))

    def _auto_reel(self, video_path: str, cfg: dict):
        """Auto-upload to Reels after a render. The law moved to
        reels_engine.auto_post on 2026-12-15 so the headless crew ships the
        same half the app does; this is the app's voice on that one owner."""
        try:
            from reels_engine import auto_post
            return auto_post(video_path,
                             reels_url=str((cfg or {}).get("reels_url") or ""),
                             log=lambda m: self.log_q.put(m + "\n"))
        except Exception as e:  # noqa: BLE001
            try:
                from reels_engine import queue_for_reels
                queue_for_reels(video_path or "", "", str(e)[:120])
            except Exception:  # noqa: BLE001
                pass
            self.log_q.put(f"[Reels] failed, queued: {e}\n")

    def _company_pre(self, topic: str, niche: str, voice=None) -> None:
        """Company commands desktop JOJO before cameras roll: Foreman
        directive + pre-debate + Table ruling, fully JARVIS-monitored
        (phases file + JARVIS bus + rooms + live status + Talk).
        Never raises, never blocks the render."""
        try:
            from studio_agents import build_crew, debate
            from company import run_table, log_room, _phase as _jphase
            try:
                _jphase("produce", "working",
                        f"JARVIS: desktop cameras warming — {str(topic)[:80]}")
            except Exception:  # noqa: BLE001
                pass
            try:
                self.after(0, lambda _t=topic: self.status.set(
                    f"Company orders: {_t[:60]} — table convenes"))
            except Exception:  # noqa: BLE001
                pass
            try:
                log_room("table", f"desktop JOJO ordered: {topic}"[:120])
            except Exception:  # noqa: BLE001
                pass
            _crew, _bus = build_crew(run_exams=False)
            _directive = (f"produce '{topic}' [{niche}] — desktop JOJO "
                          f"obeys company")
            try:
                _fm = _crew.get("foreman")
                if _fm is not None:
                    _fm.say("all", "directive", _directive[:200])
            except Exception:  # noqa: BLE001
                pass
            try:
                _pre = debate(_crew, {"topic": topic,
                                      "voice": voice or niche,
                                      "script": [], "coverage": 8,
                                      # Plan-only pre-debate (mirrors the
                                      # crew path): no draft exists, so
                                      # Script judges demand, not ink —
                                      # otherwise every desktop run opens
                                      # with an auto-FIX plus rebuttal
                                      # theater before any work exists.
                                      "plan_only": True},
                              topic=f"plan: {topic}")
                if not _pre.get("ship", True):
                    _vetoes = "; ".join(
                        f"{n}: {w}" for n, w in _pre.get("vetoes", []))[:150]
                    self.log_q.put(f"[Company] pre-debate FIX — {_vetoes}\n")
            except Exception as _e:  # noqa: BLE001
                self.log_q.put(f"[Company] pre-debate skipped ({_e})\n")
            try:
                _t = run_table(topic, "desktop JOJO table")
                self.log_q.put(
                    f"[Company] Table: {str(_t.get('ruling', ''))[:150]}\n")
            except Exception as _e:  # noqa: BLE001
                self.log_q.put(f"[Company] table skipped ({_e})\n")
            try:
                self.after(0, self.crew_talk)
            except Exception:  # noqa: BLE001
                pass
        except Exception as _e:  # noqa: BLE001
            try:
                self.log_q.put(f"[Company] pre skipped ({_e})\n")
            except Exception:  # noqa: BLE001
                pass

    def _company_post(self, topic: str, output) -> None:
        """Company filters desktop JOJO after the file lands: QA inspects,
        crew post-debates, lessons + history filed, JARVIS seals the phase
        on every side (bus + rooms + workday file + status + Talk).
        Never raises."""
        try:
            from studio_agents import (build_crew, debate, journal, teach,
                                       record_history)
            if not output:
                try:
                    teach("crew", f"pipeline failed on '{str(topic)[:60]}'")
                    record_history("fail",
                                   f"pipeline failed on '{str(topic)[:60]}'")
                except Exception:  # noqa: BLE001
                    pass
                self.log_q.put("[Company] logged fail lesson\n")
                try:
                    from company import log_room as _lr2, _phase as _jp2
                    _jp2("produce", "failed",
                         f"JARVIS: desktop failed — {str(topic)[:80]}")
                    _lr2("table", f"desktop JOJO failed: {topic}"[:120])
                except Exception:  # noqa: BLE001
                    pass
                try:
                    self.after(0, lambda _t=topic: self.status.set(
                        f"Company: failed — {_t[:60]}"))
                    self.after(0, self.crew_talk)
                except Exception:  # noqa: BLE001
                    pass
                return
            try:
                _crew, _bus = build_crew(run_exams=False)
            except Exception:  # noqa: BLE001
                return
            try:
                _crew.get("merge", None) and _crew["merge"].say(
                    "all", "handoff", f"one file: {output}"[:200])
            except Exception:  # noqa: BLE001
                pass
            try:
                _qa = _crew.get("qa")
                _insp = _qa.inspect_final(str(output)) if _qa else {
                    "ok": True, "notes": []}
            except Exception:  # noqa: BLE001
                _insp = {"ok": True, "notes": ["QA abstained"]}
            for _n in (_insp.get("notes", []) or []):
                try:
                    self.log_q.put(f"[QA] {_n[:200]}\n")
                except Exception:  # noqa: BLE001
                    pass
            if not _insp.get("ok"):
                try:
                    teach("QA", f"rejected '{str(topic)[:40]}': "
                                f"{'; '.join(_insp.get('notes', []))}"[:250])
                except Exception:  # noqa: BLE001
                    pass
                self.log_q.put("[Company] verdict: fix (QA rejected)\n")
                try:
                    from company import log_room as _lr3, _phase as _jp3
                    _jp3("produce", "failed",
                         f"JARVIS: QA rejected — {str(topic)[:80]}")
                    _lr3("table", f"desktop JOJO QA-fix: {topic}"[:120])
                except Exception:  # noqa: BLE001
                    pass
                try:
                    self.after(0, self.crew_talk)
                except Exception:  # noqa: BLE001
                    pass
                return
            try:
                from pathlib import Path as _P
                _ctx = {"final_path": str(output),
                        "title": _P(str(output)).stem, "topic": topic,
                        "coverage": 8}
                _post = debate(_crew, _ctx,
                               topic=f"shipped: {_P(str(output)).name}")
            except Exception:  # noqa: BLE001
                _post = {"ship": True, "vetoes": [], "votes": {}}
            try:
                _qa2 = _crew.get("qa")
                if _qa2 is not None:
                    _rev = _qa2.review_final(str(output), str(topic))
                    self.log_q.put(
                        f"[QA] viewer score {_rev.get('score')}/100, "
                        f"{'watch' if _rev.get('watch') else 'scroll'}\n")
                    _qa2.learn_deep(str(topic), _rev)
                    if not _rev.get("watch"):
                        _post = {"ship": False,
                                 "vetoes": [("qa", "viewer in me scrolls")],
                                 "votes": _post.get("votes", {})}
            except Exception:  # noqa: BLE001
                pass
            try:
                if _post.get("ship", True):
                    teach("crew", f"shipped '{str(topic)[:60]}' clean")
                    try:
                        from pathlib import Path as _P2
                        _mb = round(_P2(str(output)).stat().st_size
                                    / 1048576, 1)
                    except Exception:  # noqa: BLE001
                        _mb = 0
                    record_history("ship",
                                   f"shipped '{str(topic)[:60]}' — {_mb}MB")
                    try:
                        journal("crew", f"produce '{topic}'", True,
                                str(output)[:120])
                    except Exception:  # noqa: BLE001
                        pass
                    self.log_q.put("[Company] verdict: ship\n")
                    try:
                        from company import log_room as _lr4, _phase as _jp4
                        _jp4("produce", "done",
                             f"JARVIS: desktop shipped — {str(topic)[:80]}")
                        _lr4("table",
                             f"desktop JOJO shipped: {topic}"[:120])
                    except Exception:  # noqa: BLE001
                        pass
                else:
                    for _who, _why in _post.get("vetoes", []):
                        if "no script to judge" in str(_why):
                            continue
                        try:
                            teach(_who, f"on '{str(topic)[:40]}': {_why}")
                        except Exception:  # noqa: BLE001
                            pass
                    self.log_q.put("[Company] verdict: fix\n")
                    try:
                        from company import _phase as _jp5
                        _jp5("produce", "done",
                             f"JARVIS: desktop needs fix — {str(topic)[:80]}")
                    except Exception:  # noqa: BLE001
                        pass
                try:
                    self.after(0, lambda _t=topic, _o=output: self.status.set(
                        f"Company: {str(_o).split(chr(92))[-1][:50] if _o else 'failed'}"))
                    self.after(0, self.crew_talk)
                except Exception:  # noqa: BLE001
                    pass
            except Exception:  # noqa: BLE001
                pass
        except Exception as _e:  # noqa: BLE001
            try:
                self.log_q.put(f"[Company] post skipped ({_e})\n")
            except Exception:  # noqa: BLE001
                pass

    async def _run_all(self, run_fn, topics: list[str], cfg: dict):
        out = []
        taken: list = []
        taken_lines: list = []
        slots = [None] * len(topics)
        if cfg.get("stagger") and cfg.get("upload") and len(topics) > 1:
            from main import next_slots
            slots = next_slots(len(topics))
            self.log_q.put("Staggered release: " + ", ".join(slots) + "\n")
        hook = None  # human review retired — AI QA judges (see video_engine + qa_engine)
        multi = len(topics) > 1
        _fails = 0  # videos in a row that produced no file
        for idx, (t, slot) in enumerate(zip(topics, slots)):
            # STOP any time: videos never started are skipped; a running
            # video halts at the next safe checkpoint (never mid-encode).
            if self.stop_event.is_set():
                break
            # Human line first, machine log second (Details holds the rest).
            self.after(0, lambda _i=idx, _t=t: self.status.set(
                f"Making video {_i + 1}/{len(topics)}: {_t[:60]}"))
            self.log_q.put(f"\n Video {idx + 1}/{len(topics)}: {t}\n")
            # Voice rotation: batches cycle tones so the feed never sounds
            # cloned. Singles keep the selected voice.
            _voice = cfg["voice"]
            if multi:
                try:
                    from tts_engine import rotate_voice
                    _voice = rotate_voice(cfg["niche"], idx, cfg["voice"])
                    if _voice != cfg["voice"]:
                        self.log_q.put(f"Voice rotated for video {idx + 1}: {_voice}\n")
                except Exception:  # noqa: BLE001
                    pass
            try:
                _fast = bool(cfg.get("fast", False)) or int(cfg.get("clips", 2) or 2) <= 1
                # Company commands: Foreman directive + Table before cameras.
                try:
                    self._company_pre(t, cfg["niche"], _voice)
                except Exception:  # noqa: BLE001
                    pass
                out.append(await run_fn(cfg["niche"], t, cfg["upload"],
                                        cfg["clips"], _voice,
                                        cfg["title"] if len(topics) == 1 else None,
                                        taken, cfg["watermark"], slot, taken_lines,
                                        hook, cfg.get("visual", True),
                                        self.stop_event, _fast))
                # Company filters: QA + lessons + history after the file.
                try:
                    self._company_post(t, out[-1] if out else None)
                except Exception:  # noqa: BLE001
                    pass
            except RuntimeError as e:
                if "STOPPED_BY_USER" in str(e):
                    self.log_q.put("■ Run halted by STOP - no partial output kept.\n")
                    break
                raise
            if out and out[-1]:
                _fails = 0
                self.log_q.put(f"Done: {t[:60]} → {out[-1]}\n")
                self.after(0, lambda _t=t: self.status.set(
                    f"Done: {_t[:60]}"))
            else:
                # Rampage guard: three videos in a row that produce nothing
                # is one broken stage, not three bad topics. A 15-video batch
                # once burned 45 minutes failing all 15 the same way; STOP
                # rides the tested halt path so RESUME keeps what's left.
                _fails += 1
                if _fails >= 3 and multi and not self.stop_event.is_set():
                    self.log_q.put(
                        f"\n■ {_fails} videos in a row produced nothing — "
                        f"halting the batch instead of burning the rest.\n"
                        f"  Same failure every time: read the last "
                        f"PIPELINE FAILED block above, fix it, press "
                        f"RESUME.\n")
                    self.stop_event.set()
                    break
            if out and out[-1] and cfg.get("reels_upload"):
                self._auto_reel(out[-1], cfg)
            if idx < len(topics) - 1:
                # 10s breather between videos: lets CPU/network settle.
                # STOP stays live — clicks during renders halt after the
                # current video, clicks here skip the wait instantly.
                if self.stop_event.is_set():
                    break
                self.log_q.put("\n--- 10s break before next video (STOP halts, RESUME continues) ---\n")
                self._in_break = True
                stopped = False
                for remaining in range(10, 0, -1):
                    self.after(0, lambda r=remaining: self.status.set(
                        f"Next video in {r}s — STOP to halt batch."))
                    await asyncio.sleep(1)
                    if self.stop_event.is_set():
                        stopped = True
                        break
                if stopped:
                    self.log_q.put("■ Batch stopped by user during break.\n")
                    self.after(0, lambda: self.status.set("Batch stopped."))
                    self._in_break = False
                    break
                self._in_break = False
        return out

    def upload_last(self):
        """One-click late upload of the newest finished video."""
        paths = self._history_paths()
        if not paths:
            messagebox.showinfo("Nothing yet", "No finished video found.")
            return
        if getattr(self, "_late_busy", False):
            return  # upload in flight — double-click made public twins
        niche = self.niche.get()  # snapshot on UI thread
        self._late_busy = True
        try:
            self._set_btn(self.btn_upload_last, False)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Uploading latest video...")
        threading.Thread(target=self._upload_last_work, args=(niche,),
                         daemon=True).start()

    def _upload_last_work(self, niche: str = "Finance"):
        try:
            from upload_engine import (find_latest_video, get_authenticated_service,
                                       upload_video)
            video, meta = find_latest_video(str(OUTPUT_DIR))
            if not video:
                self.log_q.put("\nNo finished video found.\n")
                self.after(0, lambda: self._late_done())
                return
            meta = self._meta_for_video(video, meta, niche)
            self.log_q.put(f"\nUploading: {meta['title']}\n")
            youtube = get_authenticated_service()
            try:
                from upload_engine import load_localizations as _llA
                _locA = _llA(str(video))
            except Exception:  # noqa: BLE001
                _locA = {}
            video_id = upload_video(
                youtube, video, meta["title"], meta["description"],
                meta.get("tags"), category=meta.get("categoryId", "22"),
                thumbnail_path=meta.get("thumbnail"),
                localizations=_locA)
            self.log_q.put(f"Upload successful! https://youtu.be/{video_id}\n")
            try:
                from main import _record_upload
                _record_upload(video_id, meta["title"], video)
            except Exception:  # noqa: BLE001
                pass
            try:
                from image_engine import VideoSourcingSystem as _VS
                _VS().mark_shipped_for_final(video)
            except Exception:  # noqa: BLE001
                pass
            notify("JOJO Studio: uploaded", meta["title"])
            self.after(0, lambda: self.status.set("Upload complete."))
            self.after(0, lambda: self._late_done())
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nLate upload failed: {e}\n")
            self.after(0, lambda: self.status.set("Upload failed - see log."))
            self.after(0, lambda: self._late_done())

    def _late_done(self):
        """Release the late-upload guard on every exit path."""
        try:
            self._late_busy = False
            self._set_btn(self.btn_upload_last, True)
        except Exception:  # noqa: BLE001
            pass

    def _upload_library(self, path: str):
        """Upload a specific library video (Channel page)."""
        try:
            from upload_engine import get_authenticated_service, upload_video
            from pathlib import Path as _P
            import json as _json
            meta: dict = {}
            sidecar = path + ".meta.json" if path.endswith(".mp4") else ""
            if sidecar:
                try:
                    with open(sidecar, encoding="utf-8") as f:
                        meta = _json.load(f)
                except Exception:
                    meta = {}
            meta = self._meta_for_video(path, meta, self.niche.get())
            self.log_q.put(f"\nUploading library video: {meta['title']}\n")
            youtube = get_authenticated_service()
            try:
                from upload_engine import load_localizations as _llA
                _locA = _llA(str(path))
            except Exception:
                _locA = {}
            video_id = upload_video(
                youtube, path, meta["title"], meta["description"],
                meta.get("tags"), category=meta.get("categoryId", "22"),
                thumbnail_path=meta.get("thumbnail"), localizations=_locA)
            self.log_q.put(f"Upload successful! https://youtu.be/{video_id}\n")
            notify("JOJO Studio: uploaded", meta["title"])
            self.after(0, lambda: self.status.set("Upload complete."))
            self.refresh_history()
        except Exception as e:
            self.log_q.put(f"\nLibrary upload failed: {e}\n")
            self.after(0, lambda: self.status.set("Upload failed - see log."))

    def _hook_dropfiles(self):
        """Windows file-drop on the manual-upload label (windnd, no base-class
        surgery). Missing lib -> Browse button still covers manual uploads."""
        try:
            import windnd as _wd
            _wd.hook_dropfiles(self.drop_label, func=self._on_files_dropped)
        except Exception:  # noqa: BLE001
            pass

    def _on_files_dropped(self, files):
        try:
            paths = [f.decode("gbk") if isinstance(f, bytes) else str(f)
                     for f in (files or [])]
        except Exception:  # noqa: BLE001
            paths = [str(f) for f in (files or [])]
        vids = [p for p in paths if p.lower().endswith(".mp4")]
        if not vids:
            self._append("\nDrop ignored — only .mp4 files upload.\n")
            return
        self._set_manual_file(vids[0])

    def _set_manual_file(self, path: str):
        from pathlib import Path as _P
        self.manual_path = path
        try:
            self.drop_label.configure(text=f"Selected: {_P(path).name}")
            self._set_btn(self.btn_manual_upload, True)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Manual file ready — hit Upload This File.")

    def browse_upload(self):
        path = filedialog.askopenfilename(
            title="Pick a video to upload",
            filetypes=[("MP4 videos", "*.mp4"), ("All files", "*.*")])
        if path:
            self._set_manual_file(path)

    def manual_upload(self):
        if not self.manual_path:
            messagebox.showinfo("No file", "Drop or Browse a video first.")
            return
        import os as _os
        if not _os.path.exists(self.manual_path):
            messagebox.showwarning("Missing", "That file no longer exists.")
            return
        if getattr(self, "_manual_busy", False):
            return  # upload in flight — double-click made public twins
        niche = self.niche.get()  # snapshot on UI thread
        self._manual_busy = True
        try:
            self._set_btn(self.btn_manual_upload, False)
        except Exception:  # noqa: BLE001
            pass
        self.status.set("Uploading manual file...")
        threading.Thread(target=self._manual_upload_work,
                         args=(self.manual_path, niche), daemon=True).start()

    def _meta_for_video(self, video: str, meta: dict, niche: str = "Finance") -> dict:
        """Sidecar metadata if present, else rebuilt from the filename."""
        if meta.get("title"):
            return meta
        from pathlib import Path as _P
        from content_gen import ContentGenerator
        stem = _P(video).stem
        if stem.endswith("_final"):
            stem = stem[:-len("_final")]
        topic = "_".join(stem.split("_")[:-2]) or stem
        topic = topic.replace("_", " ")
        gen = ContentGenerator(niche)
        auto = gen.generate_metadata(topic)
        self.log_q.put("\nNo saved metadata; rebuilt title: "
                       f"{auto['title']}\n")
        return {"title": auto["title"], "description": auto["description"],
                "tags": auto["tags"], "categoryId": auto.get("categoryId", "22"),
                "thumbnail": None}

    def _manual_upload_work(self, path: str, niche: str = "Finance"):
        try:
            from upload_engine import get_authenticated_service, upload_video
            from pathlib import Path as _P
            import json as _json
            meta: dict = {}
            sidecar = path + ".meta.json" if path.endswith(".mp4") else ""
            if sidecar:
                try:
                    with open(sidecar, encoding="utf-8") as f:
                        meta = _json.load(f)
                except Exception:  # noqa: BLE001
                    meta = {}
            meta = self._meta_for_video(path, meta, niche)
            # Grandfather probation: manual re-airs need a rematch-PASS
            # gate file for THIS file. FAIL never re-airs anywhere.
            try:
                from main import grandfather_ok as _gfA
                _gok, _gwhy = _gfA(path, str(meta.get("title", "")))
                if not _gok:
                    self.log_q.put(f"\nManual upload REFUSED ({_gwhy}): "
                                   f"{meta.get('title', '')[:60]}\n")
                    self.after(0, lambda: self.status.set(
                        "Upload refused — re-air needs rematch PASS."))
                    self.after(0, lambda: self._manual_done())
                    return
            except Exception:  # noqa: BLE001
                pass
            # Prefer a same-stem thumbnail if one sits next to the file.
            thumb = meta.get("thumbnail")
            if not thumb:
                for cand in (_P(path).with_suffix("").as_posix() + "_thumb.png",
                             _P(path).with_suffix("").as_posix() + "_thumb_money.png",
                             _P(path).with_suffix("").as_posix() + "_thumb_clean.png"):
                    import os as _os
                    if _os.path.exists(cand):
                        thumb = cand
                        break
            self.log_q.put(f"\nUploading: {meta['title']}\n ({_P(path).name})\n")
            youtube = get_authenticated_service()
            try:
                from upload_engine import load_localizations as _llA2
                _locA2 = _llA2(str(path))
            except Exception:  # noqa: BLE001
                _locA2 = {}
            video_id = upload_video(
                youtube, path, meta["title"], meta["description"],
                meta.get("tags"), category=meta.get("categoryId", "22"),
                thumbnail_path=thumb,
                localizations=_locA2)
            self.log_q.put(f"Upload successful! https://youtu.be/{video_id}\n")
            try:
                from image_engine import VideoSourcingSystem as _VS
                _VS().mark_shipped_for_final(path)
            except Exception:  # noqa: BLE001
                pass
            notify("JOJO Studio: uploaded", meta["title"])
            self.after(0, lambda: self.status.set("Upload complete."))
            self.after(0, lambda: self._manual_done())
        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nManual upload failed: {e}\n")
            self.after(0, lambda: self.status.set("Upload failed - see log."))
            self.after(0, lambda: self._manual_done())

    def _manual_done(self):
        """Release the manual-upload guard on every exit path."""
        try:
            self._manual_busy = False
            self._set_btn(self.btn_manual_upload, True)
        except Exception:  # noqa: BLE001
            pass

    def _on_success(self):
        self.refresh_history()
        self._refresh_head_stat()
        try:
            self._refresh_dashboard()
        except Exception:  # noqa: BLE001
            pass
        self._set_btn(self.btn_play, True)
        self._set_btn(self.btn_upload_last, True)

    def _refresh_head_stat(self):
        try:
            vids = list(OUTPUT_DIR.glob("*_final.mp4"))
            gb = sum(p.stat().st_size for p in vids) / 1e9
            self.head_stat.configure(text=f"{len(vids)} videos · {gb:.1f} GB")
        except Exception:  # noqa: BLE001
            pass

    # ---- history ----
    def _thumb_for(self, video: Path) -> str | None:
        """Same-stem cover if one sits next to the file. Never raises."""
        try:
            stem = video.with_suffix("")
            for cand in (f"{stem}_thumb_money.png", f"{stem}_thumb_clean.png",
                         f"{stem}_thumb.png"):
                if os.path.exists(cand):
                    return cand
        except Exception:  # noqa: BLE001
            pass
        return None

    def refresh_history(self):
        # Lazy-page guard: history lives on Channel; boot/deferred calls
        # before first visit skip quietly (page fills on build).
        try:
            if getattr(self, "history", None) is None:
                return
        except Exception:  # noqa: BLE001
            return
        self.history.delete(0, "end")
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        mp4s = sorted(OUTPUT_DIR.glob("*_final.mp4"),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:30]
        for p in mp4s:
            mb = p.stat().st_size / 1e6
            self.history.insert("end", f"{p.name}  ({mb:.1f} MB)")
        if not mp4s:
            self.history.insert("end", "(no finished videos yet)")
        try:
            self._refresh_dashboard()
        except Exception:  # noqa: BLE001
            pass
        try:
            self._fill_thumb_strip(mp4s[:6])
        except Exception:  # noqa: BLE001
            pass
        try:
            self._draw_timeline(mp4s[0] if mp4s else None)
        except Exception:  # noqa: BLE001
            pass
        try:
            self._refresh_last_card(mp4s[0] if mp4s else None)
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _human_title(stem: str) -> str:
        """Turn a render filename into something a person can read.

        "Printer_cartridge_refilling_for_extra_cash_20261101_093959_final"
        is what the pipeline writes to disk, and it used to be shown verbatim
        on the Create card: a wall of underscores plus a stamp nobody can read
        off at a glance. Drop the build suffix and the timestamp, keep the
        words.
        """
        import re as _re
        t = _re.sub(r"(?i)_?(final|render|out|output|v\d+)$", "", str(stem))
        t = _re.sub(r"_?\d{8}([_-]?\d{4,6})?", "", t)
        t = _re.sub(r"[_\-]+", " ", t).strip()
        return t or str(stem)

    def _refresh_last_card(self, final_path):
        """LAST VIDEO card fill: thumb + title + gate verdict + standing.
        Everything from files on disk (gate verdict, uploads ledger);
        nothing invented. Never raises."""
        try:
            from pathlib import Path as _P
            _thumb = self._last_thumb
            if not final_path:
                # No finished video: the card has nothing honest to show, so
                # it stays packed away rather than rendering an empty frame.
                try:
                    self.last_video_card.pack_forget()
                except Exception:  # noqa: BLE001
                    pass
                return
            try:
                if not self.last_video_card.winfo_ismapped():
                    self.last_video_card.pack(fill="x", pady=(0, 12))
            except Exception:  # noqa: BLE001
                pass
            _fp = _P(str(final_path))
            _stem = _fp.stem
            _title = self._human_title(_stem)
            try:
                from PIL import Image as _Image
                _tpic = self._thumb_for(_fp)
                if _tpic:
                    _img = _Image.open(_tpic).convert("RGB").resize(
                        (160, 90))
                    _ph = ctk.CTkImage(light_image=_img, size=(160, 90))
                    try:
                        self._last_img = _ph
                    except Exception:  # noqa: BLE001
                        pass
                    _thumb.configure(image=_ph, text="")
                    _thumb.bind("<Button-1>",
                                lambda _e, p=str(_fp): self._play(p))
            except Exception:  # noqa: BLE001
                pass
            _verdict, _detail, _color = "NO GATE FILE", "", MUTED
            try:
                import json as _jsL
                _gp = _fp.parent / (_stem + ".gate.json")
                if not _gp.exists() and _stem.endswith("_final"):
                    _gp = _fp.parent / (
                        _stem[:-len("_final")] + ".gate.json")
                if _gp.exists():
                    _gd = _jsL.loads(_gp.read_text(
                        encoding="utf-8")) or {}
                    if str(_gd.get("verdict", "")) == "PASS":
                        _sc = _gd.get("score", "?")
                        _verdict = f"PASS gate ({_sc})"
                        _color = SUCCESS
                    else:
                        _fails = list(_gd.get("failed", []) or [])
                        _verdict = "FAIL gate"
                        _detail = ", ".join(_fails)[:90]
                        _color = DANGER
            except Exception:  # noqa: BLE001
                pass
            _self_title = _title
            try:
                from main import load_uploads as _luL
                for _e in (_luL() or []):
                    try:
                        if str(_e.get("file", "")) == _fp.name or \
                           str(_e.get("title", ""))[:40] in _self_title[:60]:
                            _priv = str(_e.get("privacy", "") or "")
                            _on = ("on YouTube (" +
                                   (_priv if _priv else "public") + ")")
                            _detail = (_detail + " · " + _on
                                       if _detail else _on)
                            break
                    except Exception:  # noqa: BLE001
                        continue
            except Exception:  # noqa: BLE001
                pass
            try:
                import datetime as _dtL
                _age = _dtL.datetime.now() - _dtL.datetime.fromtimestamp(
                    _fp.stat().st_mtime)
                _agestr = (f"{int(_age.total_seconds() // 3600)}h old"
                           if _age.total_seconds() >= 3600
                           else f"{int(_age.total_seconds() // 60)}m old")
            except Exception:  # noqa: BLE001
                _agestr = ""
            self._last_title.configure(text=_title[:70])
            self._last_verdict.configure(
                text=_verdict + (f" — {_detail}" if _detail else ""),
                text_color=_color)
            self._last_meta.configure(
                text=(" · ".join(x for x in
                                 [_agestr, "click thumb to play"]
                                 if x)))
        except Exception:  # noqa: BLE001
            pass

    def _draw_timeline(self, final_path):
        """Cut strip for the latest final: one block per cut, width =
        seconds, color = section. Purely descriptive (cuts.json); a
        missing/unreadable map leaves the hint text. Never raises."""
        try:
            _cv = getattr(self, "timeline_canvas", None)
            if _cv is None:
                return
            try:
                self._timeline_src = final_path
            except Exception:  # noqa: BLE001
                pass
            _cv.delete("all")
            _W = max(200, int(_cv.winfo_width() or 800))
            if not final_path:
                _cv.create_text(_W // 2, 22, fill=MUTED,
                                text="No finished video yet — timeline "
                                     "appears after the first render.")
                return
            import json as _jsT
            _stem = str(final_path)
            _cf = _stem[:-len("_final.mp4")] + "_cuts.json" \
                if _stem.endswith("_final.mp4") else _stem + "_cuts.json"
            _cutdoc = (_jsT.loads(open(_cf, encoding="utf-8").read())
                       or {})
            _cuts = [c for c in (_cutdoc.get("cuts", []) or [])
                     if float((c or {}).get("dur", 0) or 0) > 0]
            _secs = [str((l or {}).get("section", "") or "").lower()
                     for l in (_cutdoc.get("lines", []) or [])]
            if not _cuts:
                _cv.create_text(_W // 2, 22, fill=MUTED,
                                text="No cut map for the latest final.")
                return
            _colors = {"hook": ACCENT, "method": ACCENT_HOVER,
                       "step": SUCCESS, "proof": WARNING, "cta": INFO}
            _total = sum(float(c.get("dur", 0)) for c in _cuts)
            _x, _n = 2, len(_cuts)
            for _i, _c in enumerate(_cuts):
                _w = max(8.0, (float(_c.get("dur", 0)) / _total) * (_W - 4))
                try:
                    _sec = _secs[int(_c.get("line", -1))] or ""
                except Exception:  # noqa: BLE001
                    _sec = ""
                _col = _colors.get(str(_sec).lower(), FAINT)
                _cv.create_rectangle(_x, 6, _x + _w - 1, 38, fill=_col,
                                     outline="")
                if _w >= 22:
                    _cv.create_text(_x + _w / 2, 22, fill=CANVAS,
                                    font=FONT_EYEBROW,
                                    text=str(_i + 1))
                _x += _w
            _cv.create_text(_W - 4, 22, fill=MUTED, anchor="e",
                            font=FONT_CAPTION,
                            text=f"{_n} cuts / {round(_total)}s")
        except Exception:  # noqa: BLE001
            pass

    def _fill_thumb_strip(self, videos):
        """Latest covers as clickable thumbs. Decoration only — failures
        leave the strip empty, the Listbox keeps working."""
        from pathlib import Path as _P
        for w in list(self.thumb_strip.winfo_children()):
            try:
                w.destroy()
            except Exception:  # noqa: BLE001
                pass
        self._thumb_imgs = []
        try:
            from PIL import Image as _Image
        except Exception:  # noqa: BLE001
            return
        for v in videos:
            thumb = self._thumb_for(_P(str(v)))
            if not thumb:
                continue
            try:
                img = _Image.open(thumb).convert("RGB").resize((160, 90))
                photo = ctk.CTkImage(light_image=img, size=(160, 90))
                self._thumb_imgs.append(photo)  # keep ref: no ref = blank
                cell = ctk.CTkFrame(self.thumb_strip, fg_color="transparent")
                cell.pack(side="left", padx=4)
                lab = ctk.CTkLabel(cell, image=photo, text="",
                                   width=160, height=90, corner_radius=R_CARD)
                lab.pack()
                lab.bind("<Button-1>",
                         lambda _e, p=str(v): self._play(p))
                cap = ctk.CTkLabel(cell, text=_P(str(v)).stem[:22],
                                   font=FONT_CAPTION,
                                   text_color=MUTED, width=160)
                cap.pack()
                cap.bind("<Button-1>",
                         lambda _e, p=str(v): self._play(p))
            except Exception:  # noqa: BLE001
                continue

    def _history_paths(self):
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        return sorted(OUTPUT_DIR.glob("*_final.mp4"),
                      key=lambda p: p.stat().st_mtime, reverse=True)[:30]

    def play_selected(self):
        sel = self.history.curselection()
        paths = self._history_paths()
        if sel and paths and sel[0] < len(paths):
            self._play(str(paths[sel[0]]))

    def open_output(self):
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        try:
            open_file(str(OUTPUT_DIR))
        except Exception:
            import subprocess
            try:
                subprocess.Popen(
                    ["xdg-open", str(OUTPUT_DIR)],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Open failed", str(e))

    def play_last(self):
        if not self.last_output or not os.path.exists(self.last_output):
            paths = self._history_paths()
            if not paths:
                messagebox.showinfo("Nothing yet", "No finished video found.")
                return
            self.last_output = str(paths[0])
        self._play(self.last_output)

    def _play(self, path: str):
        try:
            open_file(path)
        except Exception:
            import subprocess
            try:
                subprocess.Popen(
                    ["xdg-open", path],
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except Exception as e:  # noqa: BLE001
                messagebox.showerror("Play failed", str(e))
    # ============================================================
    # V2 Page Builders (mockups spec)
    # ============================================================


    def _publish_now(self):
        """Publish a video immediately."""
        self.upload_last()


    def _load_library_videos(self):
        """Load video library for the Channel page from OUTPUT_DIR."""
        try:
            for w in list(self.library_table.winfo_children()):
                try:
                    w.destroy()
                except Exception:
                    pass
            OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
            mp4s = sorted(OUTPUT_DIR.glob("*_final.mp4"),
                          key=lambda p: p.stat().st_mtime, reverse=True)[:30]
            if not mp4s:
                jlabel(self.library_table, "No finished videos yet — render one on Create.", "muted").pack(pady=S_32)
                return
            for p in mp4s:
                row = ctk.CTkFrame(self.library_table, fg_color=SURFACE, corner_radius=R_CARD, border_width=1, border_color=HAIRLINE)
                row.pack(fill="x", padx=S_8, pady=S_4)
                row.grid_columnconfigure(0, weight=1)
                mb = p.stat().st_size / 1e6
                jlabel(row, p.name, "body").grid(row=0, column=0, sticky="w", padx=S_12, pady=(S_4, 0))
                jlabel(row, f"{mb:.1f} MB", "muted").grid(row=1, column=0, sticky="w", padx=S_12, pady=(0, S_4))
                btns = ctk.CTkFrame(row, fg_color="transparent")
                btns.grid(row=0, column=1, rowspan=2, sticky="e", padx=S_12, pady=S_8)
                jbtn(btns, "Play", "secondary", lambda _p=str(p): self._play(_p), height=28).pack(side="left", padx=2)
                jbtn(btns, "Upload", "secondary", lambda _p=str(p): self._upload_library(_p), height=28).pack(side="left", padx=2)
        except Exception as e:
            self.log_q.put(f"\nLibrary load failed: {e}\n")


    def _build_settings_v2(self, f):
        """Settings page v2 - mockups spec."""
        jlabel(f, "Settings", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Accounts, defaults, license and updates.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Left sub-menu
        main_row = ctk.CTkFrame(f, fg_color="transparent")
        main_row.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        main_row.grid_columnconfigure(1, weight=1)

        # Left menu. sticky="n" and no grid_propagate(False): pinning the rail
        # to the row height made it a 170px card running the full length of
        # the page, so every section left six items floating above a long
        # stretch of empty card.
        menu = ctk.CTkFrame(main_row, width=170, height=0, fg_color=SURFACE,
                            corner_radius=R_CARD, border_width=1,
                            border_color=HAIRLINE)
        menu.grid(row=0, column=0, sticky="n", padx=(0, 16))

        menu_items = [
            ("Accounts", "accounts"),
            ("Defaults", "defaults"),
            ("AI", "ai"),
            ("Storage", "storage"),
            ("Privacy", "privacy"),
            ("License", "license"),
            ("About", "about"),
        ]
        self.settings_section = tk.StringVar(value="accounts")
        self.settings_section.trace_add("write", lambda *a: self._switch_settings_section())
        self._settings_nav = {}
        for label, key in menu_items:
            btn = ctk.CTkButton(menu, text=label, anchor="w",
                               font=FONT_BODY, fg_color="transparent",
                               text_color=MUTED, hover_color=HOVER,
                               height=H_LG, corner_radius=R_CARD,
                               command=lambda k=key: self._select_settings_section(k))
            btn.pack(fill="x", padx=8, pady=4)
            self._settings_nav[key] = btn
            if key == "accounts":
                btn.configure(fg_color=RAISED, text_color=INK)

        # Content area
        self.settings_content = ctk.CTkFrame(main_row, fg_color="transparent")
        self.settings_content.grid(row=0, column=1, sticky="nsew", padx=(16, 0))

        # Load the default section
        self._switch_settings_section()


    def _build_accounts_section(self, f):
        """Settings > Accounts. The only place that writes the Instagram
        credentials: the Library page used to carry a second copy of both
        fields, and whichever page was built last owned the name, so the two
        disagreed about what was actually saved."""
        jlabel(f, "Accounts", "title").pack(anchor="w", pady=(0, S_4))
        jlabel(f, "Where finished videos go. YouTube is the channel; "
               "Reels is optional.", "muted", fit=True).pack(
            anchor="w", pady=(0, CARD_GAP))

        # ---- YouTube ----
        yt_card = jcard(f)
        yt_card.pack(fill="x", pady=(0, CARD_GAP))
        yh = jrow(yt_card, pack=False)
        yh.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(yh, "YouTube", "h3").pack(side="left")
        self.yt_badge = jbadge(yh, "Checking…", "neutral")
        self.yt_badge.pack(side="right")
        yt_ch = jrow(yt_card, pack=False)
        yt_ch.pack(fill="x", padx=CARD_PAD_X, pady=(S_2, 0))
        self.yt_channel_label = jlabel(yt_ch, "Checking saved credentials...", "muted",
                                       fit=True)
        self.yt_channel_label.pack(side="left")
        # Only the buttons that mean something for the current state. A
        # "Disconnect" next to a "Not connected" badge told people the page
        # was lying about one of the two.
        _yt_row = jrow(yt_card, pack=False)
        _yt_row.pack(fill="x", padx=CARD_PAD_X, pady=(S_12, CARD_PAD_Y))
        self.btn_yt_disconnect = jbtn(_yt_row, "Disconnect", "danger",
                                      lambda: self._confirm_disconnect_yt(),
                                      height=H_LG, width=120)
        self.btn_yt_reauth = jbtn(_yt_row, "Re-authorize", "secondary",
                                  self.connect_youtube, height=H_LG, width=130)
        self.btn_yt_connect = jbtn(_yt_row, "Connect channel", "primary",
                                   self.connect_youtube, height=H_LG, width=160)
        # Re-authorize and Connect run the same browser flow; they differ only
        # in what the label should say once a channel is already linked.
        self._yt_btn_sets = getattr(self, "_yt_btn_sets", [])
        self._yt_btn_sets.append((self.btn_yt_disconnect, self.btn_yt_reauth,
                                  self.btn_yt_connect))
        self._set_yt_connected(False)

        # ---- Instagram Reels ----
        ig_card = jcard(f)
        ig_card.pack(fill="x", pady=(0, CARD_GAP))
        ig_h = jrow(ig_card, pack=False)
        ig_h.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(ig_h, "Instagram Reels", "h3").pack(side="left")
        self.ig_badge = jbadge(ig_h, "Checking…", "neutral")
        self.ig_badge.pack(side="right")
        jlabel(ig_card, "Optional. JOJO cuts a vertical copy of every video "
               "and posts it here too.", "muted", anchor="w", justify="left",
               fit=True).pack(anchor="w", padx=CARD_PAD_X, pady=(S_2, S_12))
        self.ig_user = jentry(ig_card, placeholder="ID, or @your.handle")
        jfield(ig_card, "Instagram account", self.ig_user,
               hint="The account ID next to the token in the Meta dashboard, or "
                    "your @handle. A handle only works with a Facebook-login "
                    "token, and then the account must sit on a Page you manage.")
        _tok_row, self.ig_token = jsecret(ig_card, "Paste your token")
        jfield(ig_card, "Access token", _tok_row, width=None,
               hint="Either kind works and the app picks the right Graph "
                    "automatically: IGAA... from \"Instagram API with Instagram "
                    "login\", or EAAB.../EAA... from the Graph API Explorer with "
                    "Facebook login, needing instagram_content_publish. Stored in "
                    ".env on this computer.")
        self.ig_detail = jlabel(ig_card, "Not tested", "muted", anchor="w",
                                justify="left", fit=True)
        self.ig_detail.pack(anchor="w", padx=CARD_PAD_X, pady=(S_2, S_8))
        ig_btns = jflow(ig_card, gap=S_8, padx=CARD_PAD_X)
        ig_btns.pack_configure(pady=(S_4, CARD_PAD_Y))
        ig_btns.jadd(jbtn(ig_btns, "Connect with Meta", "primary",
                          self.connect_instagram, height=H_LG, width=155))
        ig_btns.jadd(jbtn(ig_btns, "Save", "secondary", self.save_reels_creds,
                          height=H_LG, width=90))
        ig_btns.jadd(jbtn(ig_btns, "Test connection", "secondary",
                          self.test_ig_connection, height=H_LG, width=140))
        _ih = jlabel(ig_btns, "Where do I get these?", "faint")
        ig_btns.jadd(_ih)
        jtip(_ih, "Meta for Developers > your app > Graph API Access Token. "
                  "Step-by-step screenshots are in docs/KEYS_SOP.html next to "
                  "the app.")

        self._refresh_accounts_status()

    def _set_yt_connected(self, ok: bool):
        """Show Connect when the channel is not linked, Disconnect and
        Re-authorize when it is.

        Paints every registered set, not one attribute pair: the v1 and v2
        settings builders both create these three buttons and used to
        overwrite the same names, so whichever built last owned the state and
        the other kept showing a button that no longer matched the badge.
        Runs on the main thread only.
        """
        sets = getattr(self, "_yt_btn_sets", [])

        def _alive(_w):
            try:
                return bool(_w.winfo_exists())
            except Exception:  # noqa: BLE001
                return False

        # Switching settings sections destroys and rebuilds this card, so the
        # list would otherwise fill with buttons that no longer exist.
        live = [s for s in sets if all(_alive(b) for b in s)]
        if len(live) != len(sets):
            self._yt_btn_sets = live
        for _dis, _re, _con in live:
            try:
                for _b in (_dis, _re, _con):
                    _b.pack_forget()
                if ok:
                    _re.pack(side="left", padx=(0, 8))
                    _dis.pack(side="left")
                else:
                    _con.pack(side="left")
            except Exception:  # noqa: BLE001
                pass

    def _account_runner(self):
        runner = getattr(self, "_probe_runner", None)
        if runner is None:
            from connection_checks import ProbeRunner
            runner = self._probe_runner = ProbeRunner()
        return runner

    def _start_account_probe(self, kinds=("yt", "ig"), instagram_credentials=None,
                             notify=False):
        """Snapshot fields now; bounded backend work and GUI painting stay apart."""
        from connection_checks import OVERALL_TIMEOUT, ProbeResult
        runner = self._account_runner()
        if "yt" in kinds and getattr(self, "_youtube_connecting", False):
            kinds = tuple(kind for kind in kinds if kind != "yt")
        if "yt" in kinds and getattr(self, "yt_badge", None) is not None:
            jbadge_set(self.yt_badge, "Checking…", "neutral")
            self.yt_channel_label.configure(text="Checking saved credentials...")
        if "ig" in kinds and getattr(self, "ig_badge", None) is not None:
            jbadge_set(self.ig_badge, "Checking…", "neutral")
            if getattr(self, "ig_detail", None) is not None:
                self.ig_detail.configure(text="Checking credentials...")
        self._acct_results = queue.Queue()
        self._acct_expected = set(kinds)
        self._acct_generation = getattr(self, "_acct_generation", 0) + 1
        self._acct_notify = notify
        self._acct_deadline = time.monotonic() + OVERALL_TIMEOUT + 2

        def park(result):
            self._acct_results.put(result)

        if "yt" in kinds:
            def yt_probe(generation):
                from upload_engine import connection_status
                return connection_status(generation=generation)
            runner.start("yt", "saved", yt_probe, park)
        if "ig" in kinds:
            creds = instagram_credentials
            if creds is None:
                self._load_reels_creds()
                creds = (self.ig_user.get().strip(), self.ig_token.get().strip())
            user, token = str(creds[0] or "").strip(), str(creds[1] or "").strip()

            def ig_probe(generation):
                from reels_engine import status
                return status(user_id=user, access_token=token, generation=generation)
            runner.start("ig", f"{user}\0{token}", ig_probe, park)
        self._drain_account_probe()

    def _refresh_accounts_status(self):
        """Load fields and start passive checks; never launch OAuth."""
        self._load_reels_creds()
        has_key = bool(os.getenv("GEMINI_API_KEY", ""))
        if getattr(self, "ai_badge", None) is not None:
            jbadge_set(self.ai_badge, "Key set" if has_key else "Key missing",
                       "ok" if has_key else "err")
        self._start_account_probe()

    def _apply_account_result(self, kind, result):
        if result.generation != self._account_runner().generation(kind):
            return
        if kind == "yt":
            jbadge_set(self.yt_badge, "Connected" if result.ok else "Not connected",
                       "ok" if result.ok else "err")
            self._set_yt_connected(result.ok)
            self.yt_channel_label.configure(text=result.detail)
        else:
            jbadge_set(self.ig_badge,
                       "Connected" if result.ok else "Identity only"
                       if result.state == "identity-only" else "Not connected",
                       "ok" if result.ok else "warn"
                       if result.state == "identity-only" else "err")
            if getattr(self, "ig_detail", None) is not None:
                try:
                    self.ig_detail.configure(text=result.detail)
                except Exception:  # noqa: BLE001
                    pass
            if getattr(self, "_acct_notify", False):
                self._toast(result.detail, "success" if result.ok else "warning")

    def _drain_account_probe(self):
        """Main-thread queue drain with a visible deadline failure."""
        q = getattr(self, "_acct_results", None)
        if q is None:
            return
        while True:
            try:
                result = q.get_nowait()
            except queue.Empty:
                break
            self._acct_expected.discard(result.platform)
            try:
                self._apply_account_result(result.platform, result)
            except Exception:  # noqa: BLE001 - section may have been rebuilt
                self._acct_expected.clear()
                return
        if self._acct_expected and time.monotonic() >= self._acct_deadline:
            from connection_checks import timeout_result
            for kind in list(self._acct_expected):
                generation = self._account_runner().invalidate(kind)
                self._apply_account_result(kind, timeout_result(kind, generation))
            self._acct_expected.clear()
        if self._acct_expected:
            try:
                self.after(300, self._drain_account_probe)
            except Exception:  # noqa: BLE001
                pass

    def _select_settings_section(self, key):
        """Rebuild on every click. StringVar.set() of the value it already
        holds fires no trace, so clicking the section you are on was a dead
        button -- and a dead button is what the user calls 'nothing works'."""
        if self.settings_section.get() == key:
            self._switch_settings_section()
        else:
            self.settings_section.set(key)

    def _switch_settings_section(self):
        """Clear the content area and build the selected settings section."""
        key = self.settings_section.get()
        for k, btn in getattr(self, "_settings_nav", {}).items():
            try:
                btn.configure(fg_color=RAISED if k == key else "transparent",
                              text_color=INK if k == key else MUTED)
            except Exception:  # noqa: BLE001
                pass
        for w in list(self.settings_content.winfo_children()):
            try:
                w.destroy()
            except Exception:
                pass
        builder = getattr(self, "_build_" + key + "_section", None)
        if builder:
            try:
                builder(self.settings_content)
            except Exception as e:
                # The message alone told the user nothing useful; the
                # traceback tells me which line to fix.
                import traceback
                try:
                    with open("run_error.txt", "a", encoding="utf-8") as f:
                        f.write(f"[settings:{key}] {traceback.format_exc()}\n")
                except Exception:  # noqa: BLE001
                    pass
                jlabel(self.settings_content, f"Section '{key}' failed to load: {e}", "muted").pack(pady=40)
        else:
            jlabel(self.settings_content, f"Section '{key}' not implemented yet.", "muted").pack(pady=40)

    def _build_defaults_section(self, f):
        jlabel(f, "Defaults", "title").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(f, "Set your default niche, voice, clips, and upload behavior.", "muted").pack(anchor="w", padx=16, pady=(0, 12))
        card = jcard(f)
        card.pack(fill="x", padx=16, pady=(0, 12))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        jlabel(inner, "Default niche", "muted").pack(anchor="w")
        self.def_niche = jmenu(inner, NICHES, variable=self.niche)
        self.def_niche.pack(fill="x", pady=(2, 8))
        jlabel(inner, "Default voice", "muted").pack(anchor="w")
        self.def_voice = jmenu(inner, list(self._voices.keys()) if hasattr(self, "_voices") and self._voices else ["English Female - Heart (offline)"], variable=self.voice_label)
        self.def_voice.pack(fill="x", pady=(2, 8))
        jlabel(inner, "Clips per sentence", "muted").pack(anchor="w")
        self.def_clips = jmenu(inner, ["1", "2", "3", "4"], variable=self.clips_str)
        self.def_clips.pack(fill="x", pady=(2, 8))
        jlabel(inner, "Fast mode", "muted").pack(anchor="w")
        jcheckbox(inner, "Fast mode (<3 min)", self.fast).pack(anchor="w", pady=(2, 8))
        jlabel(inner, "Smart scene match", "muted").pack(anchor="w")
        jcheckbox(inner, "Smart scene match", self.visual).pack(anchor="w", pady=(2, 8))
        jbtn(inner, "Save defaults", "primary", self._save_settings).pack(anchor="w", pady=(12, 0))

    def _build_ai_section(self, f):
        """Settings > AI. The one owner of the Gemini key: this field, and no
        other, writes GEMINI_API_KEY. The Save button used to read a different
        entry than the one on screen, because three pages each built their own
        'self.ai_key' and the last one built won."""
        jlabel(f, "AI script writer", "title").pack(
            anchor="w", pady=(0, S_4))
        jlabel(f, "With a key, JOJO writes with a model. Without one, it "
               "writes from templates.", "muted", fit=True).pack(
            anchor="w", pady=(0, CARD_GAP))
        card = jcard(f)
        card.pack(fill="x", pady=(0, CARD_GAP))
        head = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        head.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, 0))
        jlabel(head, "Gemini key", "h3").pack(side="left")
        self.ai_badge = jbadge(head, "Key missing", "err")
        self.ai_badge.pack(side="right")
        inner = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        inner.pack(fill="x", padx=CARD_PAD_X, pady=(S_8, CARD_PAD_Y))
        _key_row, self.ai_key = jsecret(inner, "Paste key")
        _key_row.pack(fill="x")
        self.ai_key.bind("<Return>", lambda _e: self.save_ai_key())
        btn_row = jflow(inner, gap=S_8)
        btn_row.pack_configure(pady=(S_8, 0))
        btn_row.jadd(jbtn(btn_row, "Save key", "primary", self.save_ai_key,
                          width=120))
        btn_row.jadd(jbtn(btn_row, "Test key", "secondary", self.test_ai_key,
                          width=110))
        _help = jlabel(btn_row, "Where do I get this?", "faint")
        btn_row.jadd(_help)
        jtip(_help, "Google AI Studio > API keys > create a key in a "
                    "project. It starts with AIza. Step-by-step screenshots "
                    "are in docs/KEYS_SOP.html next to the app.")
        self.ai_status = tk.StringVar(value="")
        self.ai_status_label = jlabel(inner, textvariable=self.ai_status,
                                      kind="muted", anchor="w", justify="left",
                                      fit=True)
        self.ai_status_label.pack(anchor="w", pady=(S_8, 0))
        self._load_ai_key()

    def _build_storage_section(self, f):
        jlabel(f, "Storage", "title").pack(
            anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_4))
        jlabel(f, "Where finished videos land, and what this install has "
                  "actually shipped.", "muted").pack(
            anchor="w", padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
        card = jcard(f)
        card.pack(fill="x", padx=CARD_PAD_X, pady=(0, CARD_GAP))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=CARD_PAD_X, pady=CARD_PAD_Y)
        jlabel(inner, "Output folder", "muted").pack(anchor="w")
        jlabel(inner, str(OUTPUT_DIR), "body").pack(anchor="w",
                                                    pady=(S_2, S_8))
        _ready, _published, _queued, _failed = get_stats()
        stats_row = ctk.CTkFrame(inner, fg_color="transparent")
        stats_row.pack(fill="x", pady=(S_8, 0))
        # Two tiles across, not four. Four tiles each carrying a 150px note
        # asked for 990 device px inside a page column 867 wide at a 1,000px
        # window, and the notes printed over each other's card edge.
        stats_row.grid_columnconfigure(0, weight=1, uniform="stat")
        stats_row.grid_columnconfigure(1, weight=1, uniform="stat")
        for _i, (_label, _val, _note) in enumerate((
                ("Finished", _ready, "rendered, not on the channel yet"),
                ("Published", _published, "uploads JOJO recorded"),
                ("Queued", _queued, "waiting to ship"),
                ("Failed", _failed, "renders that produced nothing"))):
            sc = ctk.CTkFrame(stats_row, fg_color=SURFACE,
                              corner_radius=R_CARD)
            sc.grid(row=_i // 2, column=_i % 2, sticky="nsew",
                    padx=S_4, pady=S_4)
            jlabel(sc, str(_val), "big").pack(pady=(S_8, S_2))
            jlabel(sc, _label, "h3").pack()
            jlabel(sc, _note, "caption", fit=True,
                   justify="center").pack(pady=(S_2, S_8))

    def _build_license_section(self, f):
        jlabel(f, "License", "title").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(f, "What you bought, in the words of the file that says it.",
               "muted").pack(anchor="w", padx=16, pady=(0, 12))
        card = jcard(f)
        card.pack(fill="x", padx=16, pady=(0, 12))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        ver, built = _install_stamp()
        jlabel(inner, "JOJO Studio " + ver, "h3").pack(anchor="w",
                                                       pady=(0, 4))
        jlabel(inner, built, "muted").pack(anchor="w", pady=(0, S_8))
        jlabel(inner, "Licensed, not sold, to one operator.", "body").pack(
            anchor="w", pady=(0, S_4))
        jlabel(inner, "Run it for your own videos. Publish and monetize "
                      "whatever it renders.", "body").pack(
            anchor="w", pady=(0, S_4))
        jlabel(inner, "Do not resell, rent, sublicense or redistribute the "
                      "software itself.", "body").pack(
            anchor="w", pady=(0, S_8))
        jlabel(inner, "On the free tier, the mark on the render and the line "
                      "in your description are the payment. Your tier lifts "
                      "the mark.", "muted", fit=True, justify="left").pack(
            anchor="w", pady=(0, S_12))
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(anchor="w")
        jbtn(row, "Read the buyer license", "primary",
             lambda: self._open_shipped("LICENSE-BUYER.txt"),
             height=H_MD).pack(side="left")
        jbtn(row, "Third-party licences", "secondary",
             lambda: self._open_shipped("THIRD-PARTY-NOTICES"),
             height=H_MD).pack(side="left", padx=(S_8, 0))

    def _build_privacy_section(self, f):
        jlabel(f, "Privacy", "title").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(f, "No account, no server of ours, nothing collected about you.",
               "muted").pack(anchor="w", padx=16, pady=(0, 12))
        card = jcard(f)
        card.pack(fill="x", padx=16, pady=(0, 12))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        for line in (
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
                "drive."):
            jlabel(inner, "•  " + line, "body", fit=True).pack(
                anchor="w", pady=(0, S_8))
        row = ctk.CTkFrame(inner, fg_color="transparent")
        row.pack(anchor="w", pady=(S_4, 0))
        jbtn(row, "Open the full page", "primary",
             lambda: self._open_shipped("docs/PRIVACY.html"),
             height=H_MD).pack(side="left")
        jbtn(row, "Where the keys go", "secondary",
             lambda: self._open_shipped("docs/KEYS_SOP.html"),
             height=H_MD).pack(side="left", padx=(S_8, 0))

    def _open_shipped(self, rel):
        """Open a document that came with this copy, or say which one did not.

        A button that swallows an error tells a buyer the file is missing and
        gives them nothing to act on; the log line tells us the same thing
        later, when it is too late.
        """
        fp = os.path.join(str(BASE_DIR), *rel.split("/"))
        if not os.path.exists(fp):
            messagebox.showwarning(
                "Not in this copy",
                "%s is not next to the app.\n\nRe-run the setup to repair the "
                "install." % rel)
            return
        try:
            open_file(fp)
        except Exception as e:  # noqa: BLE001
            _jlog("open " + rel, e)
            messagebox.showwarning("Could not open it", str(e))

    def _build_about_section(self, f):
        jlabel(f, "About", "title").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(f, "JOJO Studio desktop app — Make, Ideas, Channel, Grow, Crew, Settings.", "muted").pack(anchor="w", padx=16, pady=(0, 12))
        card = jcard(f)
        card.pack(fill="x", padx=16, pady=(0, 12))
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=16, pady=12)
        jlabel(inner, "Built for faceless YouTube automation.", "muted").pack(anchor="w", pady=(0, 4))
        jlabel(inner, "Pages: Create • Ideas • Library • Growth • Autopilot • Settings", "muted").pack(anchor="w")

    def _build_create_v2(self, f):
        """Create page. One header, one work column, one context rail."""
        _outer, col = jpage(
            f, "Create a video",
            "Pick a topic. JOJO writes, voices, edits and saves it for your "
            "review.", eyebrow="Workspace")
        left, right = jsplit(col)

        # Chips: five example topics, whole words only. They were a uniform
        # 3-column grid, then a ragged row of fixed pills; both cut a topic in
        # half as soon as the window was narrower than the three columns. A
        # flow row sizes each chip to its own words and breaks between them.
        chips_frame = ctk.CTkFrame(left, fg_color="transparent")
        chips_frame.pack(fill="x", pady=(0, CARD_GAP))
        jeyebrow(chips_frame, "Try an example").pack(
            anchor="w", pady=(0, S_8))
        chips = [
            ("AI Agency Blueprint 2026", "Finance"),
            ("Best AI Tools 2026", "Tech"),
            ("Morning Routine for Success", "Motivation"),
            ("Small Business Ideas 2026", "Business"),
            ("Gumball Machine Side Hustle", "Auto"),
        ]
        _chips = jflow(chips_frame)
        for text, niche in chips:
            btn = jbtn(_chips, text, "outline",
                       lambda t=text, n=niche: self._apply_chip(t, n),
                       height=H_MD, width=0, corner_radius=R_PILL)
            jtip(btn, "Fills the topic and niche below")
            _chips.jadd(btn)

        # Card 1: Topic, Niche, Voice, Title
        card1 = jcard(left)
        card1.pack(fill="x", pady=(0, CARD_GAP))
        jlabel(card1, "Topic (required)", "muted").pack(anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_4))
        self.topic = jentry(card1, placeholder="e.g. AI Agency Blueprint 2026")
        self.topic.pack(fill="x", padx=CARD_PAD_X, pady=(0, CARD_GAP))
        self.topic.bind("<KeyRelease>", lambda e: self._update_run_state())

        # Niche and Voice each get the full card width. Side by side, the
        # voice menu was left ~200px for a label like
        # "English Female - Heart (default)" and cut it at "(de" - a
        # tkinter.Label inside CTkOptionMenu truncates, it never wraps.
        nv_row = ctk.CTkFrame(card1, fg_color="transparent")
        nv_row.pack(fill="x", padx=CARD_PAD_X, pady=(0, CARD_GAP))
        nv_row.grid_columnconfigure(0, weight=1)
        # Niche column
        niche_col = ctk.CTkFrame(nv_row, fg_color="transparent")
        niche_col.grid(row=0, column=0, sticky="ew")
        jlabel(niche_col, "Niche", "muted").pack(anchor="w", pady=(0, S_4))
        self.niche_menu = jmenu(niche_col, NICHES, variable=self.niche)
        self.niche_menu.pack(fill="x", padx=0, pady=(0, 0))
        # Voice column
        voice_col = ctk.CTkFrame(nv_row, fg_color="transparent")
        voice_col.grid(row=1, column=0, sticky="ew", pady=(CARD_PAD_Y, 0))
        jlabel(voice_col, "Voice", "muted").pack(anchor="w", pady=(0, S_4))
        vrow = ctk.CTkFrame(voice_col, fg_color="transparent")
        vrow.pack(fill="x")
        self.voice_box = jmenu(vrow, [], variable=self.voice_label)
        self.voice_box.pack(side="left", fill="x", expand=True)
        self._load_voices()
        self.btn_preview_voice = jbtn(vrow, "Preview", "secondary",
                                      self.preview_voice, height=H_MD, width=86)
        self.btn_preview_voice.pack(side="left", padx=(8, 0))

        # Title
        jlabel(card1, "Title (optional)", "muted").pack(anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_4))
        self.video_title = jentry(card1, placeholder="Leave empty for an auto title")
        self.video_title.pack(fill="x", padx=CARD_PAD_X, pady=(CARD_PAD_Y, CARD_PAD_Y))

        # Card 2: Options in three columns. opt_cols used to be parented to
        # card1, so the options printed inside the topic card and card2 stayed
        # an empty box below it.
        card2 = jcard(left)
        card2.pack(fill="x", pady=(0, CARD_GAP))
        opt_cols = ctk.CTkFrame(card2, fg_color="transparent")
        opt_cols.pack(fill="x", padx=CARD_PAD_X, pady=S_8)
        # Two columns, not three. Three equal columns inside the left column
        # of this split are 118 logical pixels each at an 1,100px window, and
        # the shortest label here ("Upload to YouTube") needs 133 -- so the
        # words printed as "Upload to YouTul". Checkbox text cannot wrap, so
        # the only fix is a column wide enough to hold it.
        opt_cols.grid_columnconfigure(0, weight=1, uniform="opt", minsize=190)
        opt_cols.grid_columnconfigure(1, weight=1, uniform="opt", minsize=190)
        opt_cols.grid_rowconfigure(0, weight=1)

        # Look column
        look_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        look_col.grid(row=0, column=0, sticky="nsew", padx=8)
        jlabel(look_col, "Look", "h3").pack(anchor="w", pady=(0, 8))
        jcheckbox(look_col, "Watermark", self.watermark).pack(anchor="w", pady=S_4)
        jcheckbox(look_col, "Smart scene match", self.visual).pack(anchor="w", pady=S_4)
        jlabel(look_col, "Clips per sentence", "muted").pack(anchor="w", pady=(S_8, 2))
        # width=0: CTkOptionMenu defaults to 140 logical px, which the 125%
        # scale turns into a 175px request inside a 170px column, and that
        # 5px x 3 columns is what pushed this whole card past its own edge.
        # Both menus here are packed fill="x", so they take the column width.
        jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str,
              width=0).pack(fill="x", pady=(0, 8))
        jlabel(look_col, "Thumbnail style", "muted").pack(anchor="w", pady=(S_8, 2))
        jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style,
              width=0).pack(fill="x")

        # Speed column
        speed_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        speed_col.grid(row=0, column=1, sticky="nsew", padx=8)
        jlabel(speed_col, "Speed", "h3").pack(anchor="w", pady=(0, 8))
        jcheckbox(speed_col, "Fast mode", self.fast).pack(anchor="w", pady=S_4)
        jlabel(speed_col, "Under 3 minutes, simpler visuals.", "muted",
               anchor="w", justify="left", fit=True).pack(anchor="w")

        # Publishing spans the row below, with its options in a wrapping band.
        # Four checkbox labels in a narrow column is where the words used to
        # break ("Upload to YouTul"), and a band is as wide as the card.
        pub_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        pub_col.grid(row=1, column=0, columnspan=2, sticky="nsew",
                     padx=8, pady=(CARD_PAD_Y, 0))
        jlabel(pub_col, "Publishing", "h3").pack(anchor="w", pady=(0, 8))
        # Checkbox text cannot wrap, so these used to force the column to
        # 293px and print over their neighbours. Short label, detail below.
        pub_row = jflow(pub_col, gap=S_8)
        pub_row.jadd(jcheckbox(pub_row, "Save for review", self.review))
        pub_row.jadd(jcheckbox(pub_row, "Upload to YouTube", self.upload))
        pub_row.jadd(jcheckbox(pub_row, "Post to Reels too", self.reels_upload))
        self.stagger_cb = jcheckbox(pub_row, "Space out releases", self.stagger)
        self.stagger_cb.configure(state="disabled")
        pub_row.jadd(self.stagger_cb)
        jlabel(pub_col, "8:00, then 13:00, then 19:00.", "muted",
               anchor="w", justify="left", fit=True).pack(anchor="w")
        def _toggle_stagger():
            if self.upload.get() or self.reels_upload.get():
                self.stagger_cb.configure(state="normal")
            else:
                self.stagger_cb.configure(state="disabled")
                self.stagger.set(False)
        self.upload.trace_add("write", lambda *a: _toggle_stagger())
        self.reels_upload.trace_add("write", lambda *a: _toggle_stagger())

        # ---- Work column, bottom: controls + live log ----
        self._controls_and_log(left)

        # ---- Right rail: summary, then last video ----
        self._rail_summary(right)
        self.last_video_card = self._rail_last_video(right)
        self.last_video_card.pack_forget()
        # The title is a video name, so it is the one piece of text on this
        # page with no length limit. jfit re-wraps it to the card on resize.
        self.last_vid_title = self._last_title
        # Chip handler: fills both inputs, then re-runs the summary maths.
        self._apply_chip = lambda t, n: (
            self.topic.set(t), self.niche.set(n), self._update_run_state())

    def _rail_summary(self, right):
        """Run summary + the one primary action on this page."""
        sum_card = jcard(right)
        sum_card.pack(fill="x", pady=(0, CARD_GAP))
        jlabel(sum_card, "Summary", "h3").pack(anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_8))
        self.summary_time = jlabel(sum_card, "Estimated time: About 6 min", "body")
        self.summary_time.pack(anchor="w", padx=CARD_PAD_X, pady=2)
        self.summary_dest = jlabel(sum_card, "When done: Saved for review", "body")
        self.summary_dest.pack(anchor="w", padx=CARD_PAD_X, pady=(2, CARD_PAD_Y))
        self.btn_run = jbtn(sum_card, "Generate video", "primary",
                            self.run_pipeline, height=H_HERO)
        self.btn_run.pack(fill="x", padx=CARD_PAD_X, pady=(S_8, CARD_PAD_Y))
        self._run_hint = jlabel(sum_card, "", "muted")
        self._run_hint._pack_kw = dict(fill="x", padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
        self._run_hint.pack(**self._run_hint._pack_kw)
        # Start hidden: an empty label still costs 55px and reads as a hole
        # under the button. _update_run_state packs it back with the message.
        self._run_hint.pack_forget()

    def _rail_last_video(self, right):
        """Thumb + verdict + stage badges for the most recent render."""
        card = jcard(right)
        card.pack(fill="x", pady=(0, CARD_GAP))
        jlabel(card, "Last video", "h3").pack(anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_8))
        _lvrow = ctk.CTkFrame(card, fg_color="transparent", width=0, height=0)
        _lvrow.pack(fill="x", padx=CARD_PAD_X, pady=(0, S_4))
        _lvrow.grid_columnconfigure(0, weight=0)
        _lvrow.grid_columnconfigure(1, weight=1, uniform="lv")
        self._last_thumb = ctk.CTkLabel(_lvrow, text="no video yet", width=160,
                                        height=90, corner_radius=R_CTRL,
                                        fg_color=HOVER, text_color=FAINT,
                                        font=FONT_CAPTION)
        self._last_thumb.grid(row=0, column=0, sticky="nw")
        _lvtext = ctk.CTkFrame(_lvrow, fg_color="transparent", width=0, height=0)
        _lvtext.grid(row=0, column=1, sticky="ew", padx=(S_12, 0))
        self._last_title = jlabel(_lvtext, "", "body", anchor="w",
                                  justify="left", fit=4, wraplength=160)
        self._last_title.pack(anchor="w", pady=S_2)
        self._last_verdict = jlabel(_lvtext, "", "muted", anchor="w",
                                    justify="left", fit=4, wraplength=160)
        self._last_verdict.pack(anchor="w", pady=S_2)
        self._last_meta = jlabel(_lvtext, "", "muted", anchor="w",
                                 justify="left", fit=4, wraplength=160)
        self._last_meta.pack(anchor="w", pady=S_2)
        # Pipeline badges: six in a row measured 468px and the last pill was
        # cut in half at the card edge, so two rows of three, equal width.
        self.stage_badges = {}
        badge_row = ctk.CTkFrame(card, fg_color="transparent")
        badge_row.pack(fill="x", padx=CARD_PAD_X, pady=S_8)
        for _si, s in enumerate(["Script", "Voice", "Clips", "Render", "Sound", "Merge"]):
            badge_row.grid_columnconfigure(_si % 3, weight=1, uniform="stage")
            b = jbadge(badge_row, s, "neutral")
            b.grid(row=_si // 3, column=_si % 3,
                   padx=(0 if _si % 3 == 0 else S_4, S_4),
                   pady=(0 if _si // 3 == 0 else S_4, 0), sticky="ew")
            self.stage_badges[s] = b
        jbtn(card, "View in Library", "ghost",
             lambda: self._show_page("Channel"),
             height=H_MD).pack(anchor="w", padx=CARD_PAD_X, pady=(S_4, CARD_PAD_Y))
        return card

    def _controls_and_log(self, left):
        """Run controls and the live log, at the foot of the work column."""
        ctrl_card = jcard(left)
        ctrl_card.pack(fill="x", pady=(0, CARD_GAP))
        jlabel(ctrl_card, "Controls", "h3").pack(
            anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_8))
        ctrl_row = ctk.CTkFrame(ctrl_card, fg_color="transparent",
                                width=0, height=0)
        ctrl_row.pack(fill="x", padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
        # Four side by side asked for 721px inside a 570px column, so the row
        # was clipped at every window size and the last button hung over the
        # card edge. Two per row, both columns the same width.
        # The old labels used geometric glyphs that Segoe UI draws as fallback
        # boxes at some sizes; plain words match every other button.
        _ctrls = [
            ("stop", "Stop", "danger", self.request_stop),
            ("resume", "Resume", "secondary", self.resume_batch),
            ("play", "Play last", "secondary", self.play_last),
            ("upload_last", "Upload last", "primary", self.upload_last),
        ]
        for _i, (_attr, _lbl, _kind, _cmd) in enumerate(_ctrls):
            ctrl_row.grid_columnconfigure(_i % 2, weight=1, uniform="ctrl")
            _b = jbtn(ctrl_row, _lbl, _kind, _cmd, height=H_MD)
            _b.grid(row=_i // 2, column=_i % 2,
                    padx=(0 if _i % 2 == 0 else S_4,
                          0 if _i % 2 else S_4),
                    pady=(0 if _i < 2 else S_8, 0), sticky="ew")
            setattr(self, f"btn_{_attr}", _b)
            self._set_btn(_b, False)

        log_card = jcard(left)
        log_card.pack(fill="both", expand=True, pady=(0, CARD_GAP))
        jlabel(log_card, "Log", "h3").pack(
            anchor="w", padx=CARD_PAD_X, pady=(CARD_PAD_Y, S_4))
        self.log = ctk.CTkTextbox(log_card, font=FONT_MONO_SMALL, height=200,
                                  wrap="word", fg_color=HOVER,
                                  text_color=BODY, border_width=0,
                                  corner_radius=R_CTRL)
        self.log.pack(fill="both", expand=True,
                      padx=CARD_PAD_X, pady=(0, CARD_PAD_Y))
        self.log.configure(state="disabled")
        try:
            self.log.tag_config("stage", foreground=ACCENT_SOFT)
            self.log.tag_config("good", foreground=SUCCESS)
            self.log.tag_config("warn", foreground=WARNING)
            self.log.tag_config("bad", foreground=DANGER)
        except Exception:
            pass

def _crash_dump():
    """Leave the traceback where a person can read it.

    pythonw has no console, so an exception raised while building the window
    used to vanish: the launcher could only guess "install the packages" while
    the real reason -- a missing file, a bad import -- was never written down.
    """
    import traceback
    try:
        with open("run_error.txt", "a", encoding="utf-8") as f:
            f.write("\n=== JOJO Studio crashed on start ===\n")
            f.write(traceback.format_exc())
    except OSError:
        pass


if __name__ == "__main__":
    try:
        _studio = Studio()
        try:
            import first_run
            first_run.maybe_open(_studio)
        except Exception as _eFR:  # noqa: BLE001
            print(f"first-run setup skipped ({_eFR}).")
        _studio.mainloop()
    except SystemExit:
        raise
    except BaseException:
        _crash_dump()
        raise
