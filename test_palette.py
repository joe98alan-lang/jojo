"""Name every colour the app actually asks a widget for, on every page.

Why this exists: a call to jbtn() that passed text_color collided with the
colour jbtn already hard-coded, raised TypeError inside the helper, and the
helper's bare except built an unthemed CTkButton. Five stock-blue pills
(#1F6AA5) shipped on the Make page. A screenshot of one page cannot find that,
and a grep for hex literals cannot either -- the blue came from the widget
library's default, not from the source file.

So this opens the real app, walks the real widget tree of every page and every
settings section, and reads each widget's own configured colour. Anything that
does not come from theme.py is a finding.
"""
import collections
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
if BASE not in sys.path:
    sys.path.insert(0, BASE)

PROPS = ("fg_color", "hover_color", "text_color", "border_color",
         "button_color", "button_hover_color", "progress_color",
         "dropdown_fg_color", "dropdown_hover_color", "dropdown_text_color",
         "checkbox_color", "slider_color", "bg_color")

PAGES = ("Ideas", "Channel", "Grow", "Crew", "Settings")
SECTIONS = ("accounts", "defaults", "ai", "storage", "privacy", "license",
            "about")


def palette():
    """Every hex colour theme.py is allowed to hand out."""
    import theme
    out = set()

    def _grab(v):
        if isinstance(v, str) and v.startswith("#"):
            out.add(v.upper())
        elif isinstance(v, dict):
            for x in v.values():
                _grab(x)
        elif isinstance(v, (tuple, list)):
            for x in v:
                _grab(x)

    for name in dir(theme):
        if name[:1].isupper():
            _grab(getattr(theme, name))
    return out


def _cancel_pending(win):
    """Drop Tk's queued callbacks before teardown.

    customtkinter schedules the titlebar-icon job on the root and never
    cancels it, so destroying the window leaves Tk calling a command that no
    longer exists -- an error traceback in the middle of a green test run.
    """
    try:
        for _job in list(win.tk.call("after", "info")):
            try:
                win.tk.call("after", "cancel", _job)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _vals(v):
    if isinstance(v, (tuple, list)):
        return [c for x in v for c in _vals(x)]
    if isinstance(v, dict):
        return [c for x in v.values() for c in _vals(x)]
    if isinstance(v, str) and v.startswith("#"):
        return [v.upper()]
    return []


def _walk(win, where, allowed, findings, seen):
    stack = [win]
    while stack:
        w = stack.pop()
        try:
            stack.extend(w.winfo_children())
        except Exception:  # noqa: BLE001
            continue
        if not w.__class__.__name__.startswith("CTk") or id(w) in seen:
            continue
        seen.add(id(w))
        for prop in PROPS:
            try:
                raw = w.cget(prop)
            except Exception:  # noqa: BLE001
                continue
            for col in _vals(raw):
                if col not in allowed:
                    findings[(where, w.__class__.__name__, prop, col)] += 1


def off_palette():
    """Findings, or None when this machine cannot open a window."""
    os.chdir(BASE)
    try:
        import customtkinter as ctk
    except Exception:  # noqa: BLE001
        return None
    try:
        root_probe = ctk.CTk()
        _cancel_pending(root_probe)
        root_probe.destroy()
    except Exception:  # noqa: BLE001
        return None

    import app as appmod
    allowed = palette()
    findings = collections.Counter()
    seen = set()

    def pump(win, n=18):
        for _ in range(n):
            win.update()
            time.sleep(0.012)

    studio = appmod.Studio()
    studio.withdraw()          # audit the tree, not the desktop
    studio.update_idletasks()
    pump(studio, 40)
    _walk(studio, "Make", allowed, findings, seen)
    for page in PAGES:
        try:
            studio._show_page(page)
        except Exception as e:  # noqa: BLE001
            findings[(page + " (nav failed: %s)" % type(e).__name__,
                      "-", "-", "-")] += 1
            continue
        pump(studio)
        _walk(studio, page, allowed, findings, seen)
    for section in SECTIONS:
        try:
            studio.settings_section.set(section)
            studio._select_settings_section(section)
        except Exception as e:  # noqa: BLE001
            findings[("Settings:%s (%s)" % (section, type(e).__name__),
                      "-", "-", "-")] += 1
            continue
        pump(studio)
        _walk(studio, "Settings:" + section, allowed, findings, seen)
    pump(studio, 6)  # let Tk's own teardown jobs fire while the app is alive
    _cancel_pending(studio)
    try:
        studio.destroy()
    except Exception:  # noqa: BLE001
        pass
    findings.widget_count = len(seen)  # type: ignore[attr-defined]
    return findings


def main():
    findings = off_palette()
    if findings is None:
        print("PALETTE AUDIT: SKIPPED — no display on this machine")
        return 0
    n = getattr(findings, "widget_count", 0)
    if not findings:
        print("PALETTE AUDIT: clean — %d widgets, every colour from theme.py"
              % n)
        return 0
    print("PALETTE AUDIT: %d off-palette colours across %d widgets"
          % (sum(findings.values()), n))
    for (where, cls, prop, col), count in sorted(findings.items()):
        print("  %-22s %-14s %-20s %s  x%d" % (where, cls, prop, col, count))
    return 1


if __name__ == "__main__":
    sys.exit(main())
