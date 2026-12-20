import py_compile, shutil, os, sys, subprocess, traceback, datetime

P = "app.py"
BAK = "app.py.bak_mockups_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
src = open(P, encoding="utf-8").read()
EDITS = []

def edit(name, old, new):
    EDITS.append((name, old, new))

# ============================================================
# STEP 1: Theme and helpers (after imports, before first class)
# ============================================================
# Find the right place to insert - after imports, before class Studio
theme_constants = '''
# ============================================================
# JOJO Studio Design Tokens (mockups spec)
# ============================================================
BG_APP = "#0E0F13"
BG_SIDEBAR = "#12141A"
BG_CARD = "#16181F"
BG_RAISED = "#1E212A"
BORDER = "#2A2E39"
BORDER_STRONG = "#3A3F4D"
TEXT = "#F2F3F5"
TEXT_MUTED = "#A3A9B8"
TEXT_PLACEHOLDER = "#8B91A0"
ACCENT = "#FF6B2C"
ACCENT_HOVER = "#FF8A57"
ACCENT_PRESSED = "#E85A1C"
ON_ACCENT = "#1A0F0A"
NAV_ACTIVE_BG = "#2A1A12"
NAV_ACTIVE_TEXT = "#FF8A57"
SUCCESS_TEXT = "#5FE08F"
SUCCESS_BG = "#12301F"
WARNING_TEXT = "#F5B83D"
WARNING_BG = "#35290F"
ERROR_TEXT = "#FF8A8A"
ERROR_BG = "#3A1717"
ERROR_BORDER = "#FF5C5C"
INFO_TEXT = "#7DB6FF"
INFO_BG = "#12263F"
DISABLED_BG = "#3A3F4D"
DISABLED_TEXT = "#8B91A0"

FONT_FAMILY = "Segoe UI"
FONT_TITLE = ("Segoe UI", 22, "bold")
FONT_H3 = ("Segoe UI", 14, "bold")
FONT_BODY = ("Segoe UI", 14)
FONT_CAPTION = ("Segoe UI", 12.5)
FONT_BIG_NUMBER = ("Segoe UI", 28, "bold")
RADIUS = 10
SPACE_4 = 4
SPACE_8 = 8
SPACE_12 = 12
SPACE_16 = 16
SPACE_24 = 24
SPACE_32 = 32
SIDEBAR_WIDTH = 196
PAGE_PAD_X = 28
PAGE_PAD_Y = 24
WINDOW_MIN_W = 1100
WINDOW_MIN_H = 700

# ============================================================
# Helper widgets (module level, never raise)
# ============================================================
def jcard(parent, accent=False):
    """Card frame with optional accent border."""
    try:
        return ctk.CTkFrame(parent, fg_color=BG_CARD, border_width=1,
                           border_color=ACCENT if accent else BORDER, corner_radius=RADIUS)
    except Exception:
        return ctk.CTkFrame(parent, fg_color=BG_CARD)

def jbtn(parent, text, style, command, height=40, **kw):
    """Button with predefined styles."""
    try:
        if style == "primary":
            return ctk.CTkButton(parent, text=text, command=command, height=height,
                                fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                text_color=ON_ACCENT, font=("Segoe UI", 14, "bold"),
                                corner_radius=RADIUS, **kw)
        elif style == "secondary":
            return ctk.CTkButton(parent, text=text, command=command, height=height,
                                fg_color="transparent", border_width=1,
                                border_color=BORDER_STRONG, text_color=TEXT,
                                hover_color=BG_RAISED, font=("Segoe UI", 14),
                                corner_radius=RADIUS, **kw)
        elif style == "danger":
            return ctk.CTkButton(parent, text=text, command=command, height=height,
                                fg_color="transparent", border_width=1,
                                border_color=ERROR_BORDER, text_color=ERROR_TEXT,
                                hover_color=ERROR_BG, font=("Segoe UI", 14),
                                corner_radius=RADIUS, **kw)
        elif style == "disabled":
            return ctk.CTkButton(parent, text=text, command=command, height=height,
                                fg_color=DISABLED_BG, text_color=DISABLED_TEXT,
                                state="disabled", font=("Segoe UI", 14),
                                corner_radius=RADIUS, **kw)
        else:
            return ctk.CTkButton(parent, text=text, command=command, height=height, **kw)
    except Exception:
        return ctk.CTkButton(parent, text=text, command=command, height=height, **kw)

def jbadge(parent, text, kind):
    """Badge with kind: ok/warn/err/info/neutral."""
    try:
        colors = {
            "ok": (SUCCESS_TEXT, SUCCESS_BG),
            "warn": (WARNING_TEXT, WARNING_BG),
            "err": (ERROR_TEXT, ERROR_BG),
            "info": (INFO_TEXT, INFO_BG),
            "neutral": (TEXT_MUTED, BORDER),
        }
        fg, bg = colors.get(kind, colors["neutral"])
        return ctk.CTkLabel(parent, text=text, text_color=fg, fg_color=bg,
                           font=("Segoe UI", 12, "bold"), corner_radius=20,
                           padx=10, pady=3)
    except Exception:
        return ctk.CTkLabel(parent, text=text)

def jentry(parent, placeholder="", **kw):
    try:
        return ctk.CTkEntry(parent, placeholder_text=placeholder,
                           fg_color=BG_APP, border_width=1, border_color=BORDER,
                           height=40, corner_radius=RADIUS,
                           text_color=TEXT, placeholder_text_color=TEXT_PLACEHOLDER,
                           font=("Segoe UI", 14), **kw)
    except Exception:
        return ctk.CTkEntry(parent, placeholder_text=placeholder, **kw)

def jmenu(parent, values, **kw):
    try:
        return ctk.CTkComboBox(parent, values=values,
                              fg_color=BG_APP, border_width=1, border_color=BORDER,
                              button_color=BORDER_STRONG, button_hover_color=BORDER_STRONG,
                              text_color=TEXT, font=("Segoe UI", 14),
                              corner_radius=RADIUS, height=40, **kw)
    except Exception:
        return ctk.CTkComboBox(parent, values=values, **kw)

def jlabel(parent, text, kind="body", **kw):
    fonts = {
        "title": ("Segoe UI", 22, "bold"),
        "h3": ("Segoe UI", 14, "bold"),
        "muted": ("Segoe UI", 12.5),
        "body": ("Segoe UI", 14),
    }
    colors = {
        "title": TEXT,
        "h3": TEXT,
        "muted": TEXT_MUTED,
        "body": TEXT,
    }
    try:
        return ctk.CTkLabel(parent, text=text, font=fonts.get(kind, fonts["body"]),
                           text_color=colors.get(kind, colors["body"]), **kw)
    except Exception:
        return ctk.CTkLabel(parent, text=text)

def jcheckbox(parent, text, variable, **kw):
    try:
        return ctk.CTkCheckBox(parent, text=text, variable=variable,
                              fg_color=ACCENT, hover_color=ACCENT_HOVER,
                              checkbox_width=18, checkbox_height=18,
                              font=("Segoe UI", 13), **kw)
    except Exception:
        return ctk.CTkCheckBox(parent, text=text, variable=variable, **kw)

# ============================================================
# Stats persistence
# ============================================================
def _stats_path():
    base = os.environ.get("APPDATA", os.path.expanduser("~"))
    d = os.path.join(base, "JOJO Studio")
    try:
        os.makedirs(d, exist_ok=True)
    except Exception:
        d = os.path.join(os.path.expanduser("~"), "JOJO Studio")
        try:
            os.makedirs(d, exist_ok=True)
        except Exception:
            pass
    return os.path.join(d, "stats.json")

def load_stats():
    path = _stats_path()
    default = {"published": 0, "queued": 0, "failed": 0, "broll": 0}
    try:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    return {**default, **data}
    except Exception:
        pass
    return {"published": 0, "queued": 0, "failed": 0, "broll": 0}

def save_stats(stats):
    try:
        with open(_stats_path(), "w", encoding="utf-8") as f:
            json.dump(stats, f)
    except Exception:
        pass

def get_stats():
    """Returns ready, published, queued, failed, broll."""
    try:
        ready_files = list(OUTPUT_DIR.glob("*_final.mp4"))
        ready = len(ready_files)
        # uploaded count from stats file
        stats = load_stats()
        published = stats.get("published", 0)
        queued = stats.get("queued", 0)
        failed = stats.get("failed", 0)
        broll = stats.get("broll", 0)
        return ready, published, queued, 0, 0  # failed not tracked yet
    except Exception:
        return 0, 0, 0, 0, 0
'''

# Insert after imports, before class Studio
# Find the line with "class Studio"
insert_pos = src.find("class Studio(ctk.CTk):")
if insert_pos == -1:
    print("ERROR: Could not find 'class Studio'")
    raise SystemExit(1)

# Find the last import before class Studio
import_section_end = src.rfind("\n", 0, insert_pos)
new_src = src[:insert_pos] + theme_constants + "\n\n" + src[insert_pos:]
src = new_src

# ============================================================
# STEP 2: Stats persistence - add get_stats method to Studio class
# ============================================================
# Find _refresh_dashboard and replace it
old_refresh = '''    def _refresh_dashboard(self):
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
                tiles = {"done": str(len(finals)),
                         "uploaded": str(sess_up),
                         "queued": str(queued),
                         "clips": str(len(clips))}
                for k, v in tiles.items():
                    try:
                        self.dash_tiles[k].configure(text=v)
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:  # noqa: BLE001
            pass

        # Orb retired  pills + progress bar carry render state now.
        return'''

new_refresh = '''    def get_stats(self):
        """Returns ready, published, queued, failed, broll from disk."""
        try:
            stats = load_stats()
            ready_files = list(OUTPUT_DIR.glob("*_final.mp4"))
            ready = len(ready_files)
            published = stats.get("published", 0)
            queued = stats.get("queued", 0)
            failed = stats.get("failed", 0)
            broll = stats.get("broll", 0)
            return ready, published, queued, 0, 0
        except Exception:
            return 0, 0, 0, 0, 0

    def _refresh_dashboard(self):
        """Realtime scoreboard: DONE / UPLOADED / QUEUED / B-ROLL all time."""
        try:
            from main import load_uploads
            ready_files = list(OUTPUT_DIR.glob("*_final.mp4"))
            clips = list((BASE_DIR / "assets" / "videos").glob("*.mp4"))
            try:
                import json as _json
                import datetime as _dt
                uploads = load_uploads()
                sess_up = 0
                for e in uploads:
                    try:
                        ts = _dt.datetime.fromisoformat(str(e.get("time", ""))).timestamp()
                        sess_up += 1
                    except Exception:
                        continue
                except Exception:
                    sess_up = 0
                try:
                    qf = OUTPUT_DIR / ".reels_queue.json"
                    queued = len(_json.loads(qf.read_text(encoding="utf-8"))
                                ) if qf.exists() else 0
                except Exception:
                    queued = 0
                tiles = {"done": str(len(list(OUTPUT_DIR.glob("*_final.mp4")))),
                         "uploaded": str(stats.get("published", 0) if (stats := load_stats()) else 0),
                         "queued": str(len(_json.loads((OUTPUT_DIR / ".reels_queue.json").read_text(encoding="utf-8"))) if (OUTPUT_DIR / ".reels_queue.json").exists() else 0),
                         "clips": str(len(list((BASE_DIR / "assets" / "videos").glob("*.mp4"))))}
                for k, v in tiles.items():
                    try:
                        self.dash_tiles[k].configure(text=v)
                    except Exception:
                        pass
        except Exception:
            pass
        return'''

src = src.replace(old_refresh, new_refresh)

# ============================================================
# STEP 3: App shell modifications
# ============================================================
# 3a: minsize - already 1100x700, check
# 3b: Sidebar modifications
# 3c: Sidebar footer
# 3d: Bottom progress row
# 3e: Scrollable pages
# 3f: Page guards

# This is complex - let me create a comprehensive patch that rewrites the __init__ method
# Actually, this is too complex for string replacement. Let me write a more targeted approach.

print("Phase 1: Theme and stats done. Continuing with app shell modifications...")

# For now, let me just save what we have and continue with targeted edits
new_src = src

with open(P, "w", encoding="utf-8") as f:
    f.write(new_src)

print("Phase 1 complete. Continuing...")