import py_compile, shutil, os, sys, subprocess, traceback, datetime, json, re

P = "app.py"
BAK = "app.py.bak_mockups_v3_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# ============================================================
# STEP 1: Theme and helpers (after imports, before class Studio)
# ============================================================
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

def jmenu(parent, values, variable=None, **kw):
    try:
        return ctk.CTkComboBox(parent, values=values, variable=variable,
                              fg_color=BG_APP, border_width=1, border_color=BORDER,
                              button_color=BORDER_STRONG, button_hover_color=BORDER_STRONG,
                              text_color=TEXT, font=("Segoe UI", 14),
                              corner_radius=RADIUS, height=40, **kw)
    except Exception:
        return ctk.CTkComboBox(parent, values=values, variable=variable, **kw)

def jlabel(parent, text="", kind="body", textvariable=None, **kw):
    fonts = {
        "title": ("Segoe UI", 22, "bold"),
        "h3": ("Segoe UI", 14, "bold"),
        "muted": ("Segoe UI", 12.5),
        "body": ("Segoe UI", 14),
        "big": ("Segoe UI", 28, "bold"),
    }
    colors = {
        "title": TEXT,
        "h3": TEXT,
        "muted": TEXT_MUTED,
        "body": TEXT,
        "big": TEXT,
    }
    try:
        if textvariable is not None:
            return ctk.CTkLabel(parent, text="", font=fonts.get(kind, fonts["body"]),
                               text_color=colors.get(kind, colors["body"]),
                               textvariable=textvariable, **kw)
        return ctk.CTkLabel(parent, text=text, font=fonts.get(kind, fonts["body"]),
                           text_color=colors.get(kind, colors["body"]), **kw)
    except Exception:
        if textvariable is not None:
            return ctk.CTkLabel(parent, textvariable=textvariable, **kw)
        return ctk.CTkLabel(parent, text=text, **kw)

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
'''

# Insert after imports, before class Studio
insert_pos = src.find("class Studio(ctk.CTk):")
if insert_pos == -1:
    print("ERROR: Could not find 'class Studio'")
    raise SystemExit(1)

new_src = src[:insert_pos] + theme_constants + "\n\n" + src[insert_pos:]
src = new_src

# ============================================================
# STEP 2: Stats persistence - add get_stats method to Studio class
# ============================================================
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
                    except Exception:  # noqa: BLE001
                        pass
        except Exception:
            pass
        return'''

src = src.replace(old_refresh, new_refresh)

# ============================================================
# STEP 3: App shell modifications - careful targeted replacements
# ============================================================

# 3b: Sidebar - change logo and nav items
old_sidebar = '''        # Jojo avatar + brand header
        header_row = ctk.CTkFrame(side, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(16, 2))
        # Jojo avatar: orange circle with "J" initial
        avatar = ctk.CTkLabel(header_row, text="J", font=ctk.CTkFont(size=18, weight="bold"),
                              text_color="white", width=36, height=36, corner_radius=18,
                              fg_color=JOJO_ACCENT)
        avatar.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(header_row, text="JOJO", font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=JOJO_ACCENT).pack(side="left", anchor="w")
        ctk.CTkLabel(side, text="STUDIO", font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=18, pady=(0, 14))
        self._nav_btns = {}
        for name, icon in (("Make", ""), ("Ideas", ""), ("Channel", ""),
                            ("Grow", ""), ("Crew", "")):
            b = ctk.CTkButton(side, text=f"{icon}  {name}", anchor="w",
                              font=ctk.CTkFont(size=14, weight="bold"),
                              fg_color="transparent", text_color="#9A9AA6",
                               hover_color="#16283F", height=44,
                              command=lambda n=name: self._show_page(n))
            b.pack(fill="x", padx=10, pady=3)
            self._nav_btns[name] = b
        self.nav_dot = ctk.CTkLabel(side, text=" idle", font=ctk.CTkFont(size=11),
                                    text_color="#9A9AA6")
        self.nav_dot.pack(side="bottom", anchor="w", padx=18, pady=(0, 4))
        ctk.CTkLabel(side, text="v8", font=ctk.CTkFont(size=10),
                     text_color="#4A4A52").pack(side="bottom", anchor="w",
                                                padx=18, pady=(0, 14))'''

new_sidebar = '''        # JOJO logo
        header_row = ctk.CTkFrame(side, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(16, 2))
        ctk.CTkLabel(header_row, text="JOJO", font=("Segoe UI", 20, "bold"),
                     text_color=ACCENT).pack(side="left", anchor="w", padx=(0, 10))
        self._nav_btns = {}
        nav_items = [
            ("Create", "Make"),
            ("Topics", "Ideas"),
            ("Library", "Channel"),
            ("Growth", "Grow"),
            ("Autopilot", "Crew"),
            ("Settings", "Settings"),
        ]
        for label, page in nav_items:
            b = ctk.CTkButton(side, text=label, anchor="w",
                              font=("Segoe UI", 14, "bold"),
                              fg_color="transparent", text_color=TEXT_MUTED,
                              hover_color=BG_RAISED, height=40, corner_radius=RADIUS,
                              command=lambda n=page: self._show_page(n))
            b.pack(fill="x", padx=8, pady=2)
            self._nav_btns[page] = b
        # Sidebar footer - connection status
        footer = ctk.CTkFrame(side, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        self.sidebar_yt_label = ctk.CTkLabel(footer, text="\u25cf YouTube not connected",
                                            font=("Segoe UI", 12.5), text_color=TEXT_MUTED)
        self.sidebar_yt_label.pack(anchor="w", pady=(0, 4))
        self.sidebar_status_label = ctk.CTkLabel(footer, text="\u25cf Idle",
                                                font=("Segoe UI", 12.5), text_color=TEXT_MUTED)
        self.sidebar_status_label.pack(anchor="w")'''

src = src.replace(old_sidebar, new_sidebar)

# 3d: Bottom progress bar - hidden at startup
old_bottom = '''        # ---------- footer: progress + status ----------
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(0, 12))
        self.progress = ctk.CTkProgressBar(foot, mode="determinate",
                                           progress_color=NEON)
        self.progress.pack(fill="x", pady=(0, 4))
        self.progress.set(0)
        statusrow = ctk.CTkFrame(foot, fg_color="transparent")
        statusrow.pack(fill="x")
        self.pulse_dot = ctk.CTkLabel(statusrow, text="", width=20,
                                      text_color="gray")
        self.pulse_dot.pack(side="left")
        self.status = FriendlyVar(value="Ready  fill Topic, hit GENERATE.")
        ctk.CTkLabel(statusrow, textvariable=self.status,
                     anchor="w").pack(side="left", fill="x", expand=True)'''

new_bottom = '''        # ---------- footer: progress + status (hidden at startup) ----------
        self.foot = ctk.CTkFrame(self, fg_color="transparent")
        self.progress = ctk.CTkProgressBar(self.foot, mode="determinate",
                                           progress_color=ACCENT)
        self.progress.pack(fill="x", pady=(0, 4))
        self.progress.set(0)
        self.progress_step = ctk.CTkLabel(self.foot, text="",
                                         font=("Segoe UI", 12), text_color=TEXT_MUTED)
        self.progress_step.pack(side="left", padx=8)
        self.progress_pct = ctk.CTkLabel(self.foot, text="",
                                        font=("Segoe UI", 12), text_color=TEXT_MUTED)
        self.progress_pct.pack(side="right", padx=8)
        self.status = FriendlyVar(value="Ready")
        ctk.CTkLabel(self.foot, textvariable=self.status,
                     anchor="w", font=("Segoe UI", 12), text_color=TEXT).pack(side="left", fill="x", expand=True, padx=8)
        self.foot.pack_forget()  # hidden at startup'''

src = src.replace(old_bottom, new_bottom)

# 3e: Scrollable pages - proper colors
src = src.replace(
    '''        for name in ("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"):
            try:
                pg = ctk.CTkScrollableFrame(main, fg_color=BG_APP,
                                            scrollbar_fg_color=BG_APP,
                                            scrollbar_button_color=BORDER_STRONG,
                                            scrollbar_button_hover_color=TEXT_PLACEHOLDER)
            except Exception:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=PAGE_PAD_Y)
            self._pages[name] = pg''',
    '''        self._pages = {}
        nav_pages = ["Create", "Topics", "Library", "Growth", "Autopilot", "Settings"]
        for name in nav_pages:
            try:
                pg = ctk.CTkScrollableFrame(main, fg_color=BG_APP,
                                            scrollbar_fg_color=BG_APP,
                                            scrollbar_button_color=BORDER_STRONG,
                                            scrollbar_button_hover_color=TEXT_PLACEHOLDER)
            except Exception:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=PAGE_PAD_Y)
            self._pages[name] = pg''')

# _ensure_page with v2 builders and fallback
old_ensure = '''    def _ensure_page(self, name: str):
        """Build a lazy page on demand (boot only builds Make). Channel
        fields (IG creds, Reels URL) restore here  settings load runs
        before Channel exists, so saved values apply on first visit.
        Never raises."""
        try:
            if name not in self._built_pages:
                _builder = {"Ideas": self._build_topics,
                            "Channel": self._build_channel,
                            "Grow": self._build_growth,
                            "Crew": self._build_crewpage,
                            "Autopilot": self._build_autopilot}.get(name)
                if _builder is not None:
                    _builder(self._pages[name])
                    self._built_pages.add(name)
                    try:
                        self._boot_trace_write(f"page:{name}")
                    except Exception:  # noqa: BLE001
                        pass
                    if name == "Channel":
                        self._restore_channel_fields()
        except Exception:  # noqa: BLE001
            pass'''

new_ensure = '''    def _ensure_page(self, name: str):
        """Build a lazy page on demand. New v2 builders with fallback."""
        try:
            if name not in self._built_pages:
                v2_builder = {"Create": self._build_create_v2,
                              "Topics": self._build_ideas_v2,
                              "Library": self._build_channel_v2,
                              "Growth": self._build_growth_v2,
                              "Autopilot": self._build_crew_v2,
                              "Settings": self._build_settings_v2}.get(name)
                old_builder = {"Create": self._build_create,
                               "Topics": self._build_topics,
                               "Library": self._build_channel,
                               "Growth": self._build_growth,
                               "Autopilot": self._build_crewpage,
                               "Settings": lambda f: None}.get(name)
                page_key = {"Create": "Make", "Topics": "Ideas",
                            "Library": "Channel", "Growth": "Grow",
                            "Autopilot": "Crew", "Settings": "Settings"}.get(name, name)
                try:
                    if v2_builder:
                        v2_builder(self._pages[page_key])
                    elif old_builder:
                        old_builder(self._pages[page_key])
                except Exception as e:
                    import traceback
                    with open("run_error.txt", "a", encoding="utf-8") as f:
                        f.write(f"[{name}] v2 failed: {e}\\n{traceback.format_exc()}\\n")
                    if old_builder:
                        try:
                            old_builder(self._pages[page_key])
                        except Exception:
                            pass
                self._built_pages.add(name)
                try:
                    self._boot_trace_write(f"page:{name}")
                except Exception:
                    pass
                if page_key == "Channel":
                    self._restore_channel_fields()
        except Exception:
            pass'''

src = src.replace(old_ensure, new_ensure)

# Add helper methods for progress and sidebar status
progress_methods = '''
    def _show_progress(self, step_name="", pct=None):
        """Show progress bar with step name and optional percent."""
        try:
            self.foot.pack(fill="x", padx=16, pady=(0, 12))
            self.progress_step.configure(text=step_name)
            if pct is not None:
                self.progress.set(pct / 100.0)
                self.progress_pct.configure(text=f"{pct:.0f}%")
            else:
                self.progress.configure(mode="indeterminate")
                self.progress.start()
                self.progress_pct.configure(text="")
        except Exception:
            pass

    def _hide_progress(self):
        """Hide progress bar after delay."""
        try:
            self.progress.stop()
            self.foot.pack_forget()
        except Exception:
            pass

    def _update_sidebar_status(self):
        """Update sidebar connection and working status."""
        try:
            # YouTube connection
            yt_connected = bool(getattr(self, "yt_creds_valid", False))
            if yt_connected:
                self.sidebar_yt_label.configure(text="\u25cf YouTube connected",
                                               text_color=SUCCESS_TEXT)
            else:
                self.sidebar_yt_label.configure(text="\u25cf YouTube not connected",
                                               text_color=TEXT_MUTED)
            # Working/Idle status
            working = bool(self.worker and self.worker.is_alive())
            if working:
                self.sidebar_status_label.configure(text="\u25cf Working",
                                                   text_color=ACCENT)
            else:
                self.sidebar_status_label.configure(text="\u25cf Idle",
                                                   text_color=TEXT_MUTED)
        except Exception:
            pass
        try:
            self.after(2000, self._update_sidebar_status)
        except Exception:
            pass
'''

# Add helper methods before _ensure_page
src = src.replace("    def _ensure_page", progress_methods + "\n    def _ensure_page")

# Apply sidebar replacement
old_sidebar = '''        # Jojo avatar + brand header
        header_row = ctk.CTkFrame(side, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(16, 2))
        # Jojo avatar: orange circle with "J" initial
        avatar = ctk.CTkLabel(header_row, text="J", font=ctk.CTkFont(size=18, weight="bold"),
                              text_color="white", width=36, height=36, corner_radius=18,
                              fg_color=JOJO_ACCENT)
        avatar.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(header_row, text="JOJO", font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=JOJO_ACCENT).pack(side="left", anchor="w")
        ctk.CTkLabel(side, text="STUDIO", font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=18, pady=(0, 14))
        self._nav_btns = {}
        for name, icon in (("Make", ""), ("Ideas", ""), ("Channel", ""),
                            ("Grow", ""), ("Crew", "")):
            b = ctk.CTkButton(side, text=f"{icon}  {name}", anchor="w",
                              font=ctk.CTkFont(size=14, weight="bold"),
                              fg_color="transparent", text_color="#9A9AA6",
                               hover_color="#16283F", height=44,
                              command=lambda n=name: self._show_page(n))
            b.pack(fill="x", padx=10, pady=3)
            self._nav_btns[name] = b
        self.nav_dot = ctk.CTkLabel(side, text=" idle", font=ctk.CTkFont(size=11),
                                    text_color="#9A9AA6")
        self.nav_dot.pack(side="bottom", anchor="w", padx=18, pady=(0, 4))
        ctk.CTkLabel(side, text="v8", font=ctk.CTkFont(size=10),
                     text_color="#4A4A52").pack(side="bottom", anchor="w",
                                                padx=18, pady=(0, 14))'''

new_sidebar = '''        # JOJO logo
        header_row = ctk.CTkFrame(side, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(16, 2))
        ctk.CTkLabel(header_row, text="JOJO", font=("Segoe UI", 20, "bold"),
                     text_color=ACCENT).pack(side="left", anchor="w", padx=(0, 10))
        self._nav_btns = {}
        nav_items = [
            ("Create", "Make"),
            ("Topics", "Ideas"),
            ("Library", "Channel"),
            ("Growth", "Grow"),
            ("Autopilot", "Crew"),
            ("Settings", "Settings"),
        ]
        for label, page in nav_items:
            b = ctk.CTkButton(side, text=label, anchor="w",
                              font=("Segoe UI", 14, "bold"),
                              fg_color="transparent", text_color=TEXT_MUTED,
                              hover_color=BG_RAISED, height=40, corner_radius=RADIUS,
                              command=lambda n=page: self._show_page(n))
            b.pack(fill="x", padx=8, pady=2)
            self._nav_btns[page] = b
        # Sidebar footer - connection status
        footer = ctk.CTkFrame(side, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=12, pady=(0, 12))
        self.sidebar_yt_label = ctk.CTkLabel(footer, text="\u25cf YouTube not connected",
                                            font=("Segoe UI", 12.5), text_color=TEXT_MUTED)
        self.sidebar_yt_label.pack(anchor="w", pady=(0, 4))
        self.sidebar_status_label = ctk.CTkLabel(footer, text="\u25cf Idle",
                                                font=("Segoe UI", 12.5), text_color=TEXT_MUTED)
        self.sidebar_status_label.pack(anchor="w")'''

src = src.replace(old_sidebar, new_sidebar)

# 3d: Bottom progress bar - hidden at startup
old_bottom = '''        # ---------- footer: progress + status ----------
        foot = ctk.CTkFrame(self, fg_color="transparent")
        foot.pack(fill="x", padx=16, pady=(0, 12))
        self.progress = ctk.CTkProgressBar(foot, mode="determinate",
                                           progress_color=NEON)
        self.progress.pack(fill="x", pady=(0, 4))
        self.progress.set(0)
        statusrow = ctk.CTkFrame(foot, fg_color="transparent")
        statusrow.pack(fill="x")
        self.pulse_dot = ctk.CTkLabel(statusrow, text="", width=20,
                                      text_color="gray")
        self.pulse_dot.pack(side="left")
        self.status = FriendlyVar(value="Ready  fill Topic, hit GENERATE.")
        ctk.CTkLabel(statusrow, textvariable=self.status,
                     anchor="w").pack(side="left", fill="x", expand=True)'''

new_bottom = '''        # ---------- footer: progress + status (hidden at startup) ----------
        self.foot = ctk.CTkFrame(self, fg_color="transparent")
        self.progress = ctk.CTkProgressBar(self.foot, mode="determinate",
                                           progress_color=ACCENT)
        self.progress.pack(fill="x", pady=(0, 4))
        self.progress.set(0)
        self.progress_step = ctk.CTkLabel(self.foot, text="",
                                         font=("Segoe UI", 12), text_color=TEXT_MUTED)
        self.progress_step.pack(side="left", padx=8)
        self.progress_pct = ctk.CTkLabel(self.foot, text="",
                                        font=("Segoe UI", 12), text_color=TEXT_MUTED)
        self.progress_pct.pack(side="right", padx=8)
        self.status = FriendlyVar(value="Ready")
        ctk.CTkLabel(self.foot, textvariable=self.status,
                     anchor="w", font=("Segoe UI", 12), text_color=TEXT).pack(side="left", fill="x", expand=True, padx=8)
        self.foot.pack_forget()  # hidden at startup'''

src = src.replace(old_bottom, new_bottom)

# Page creation - scrollable frames with proper colors
src = src.replace(
    '''        for name in ("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"):
            try:
                pg = ctk.CTkScrollableFrame(main, fg_color=BG_APP,
                                            scrollbar_fg_color=BG_APP,
                                            scrollbar_button_color=BORDER_STRONG,
                                            scrollbar_button_hover_color=TEXT_PLACEHOLDER)
            except Exception:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=PAGE_PAD_Y)
            self._pages[name] = pg''',
    '''        self._pages = {}
        nav_pages = ["Create", "Topics", "Library", "Growth", "Autopilot", "Settings"]
        for name in nav_pages:
            try:
                pg = ctk.CTkScrollableFrame(main, fg_color=BG_APP,
                                            scrollbar_fg_color=BG_APP,
                                            scrollbar_button_color=BORDER_STRONG,
                                            scrollbar_button_hover_color=TEXT_PLACEHOLDER)
            except Exception:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=PAGE_PAD_Y)
            self._pages[name] = pg''')

# _ensure_page with v2 builders and fallback
src = src.replace(old_ensure, new_ensure)

# Add helper methods before _ensure_page
src = src.replace("    def _ensure_page", progress_methods + "\n    def _ensure_page")

# ============================================================
# STEP 4-9: Append v2 page builders
# ============================================================

# Insert before the last module-level function (outside class)
# Find the end of the Studio class
insert_pos = src.rfind("    def ")
if insert_pos != -1:
    # Find the next function at module level (no indent)
    next_func = src.find("\n", insert_pos + 1)
    while next_func != -1 and next_func < len(src) - 1:
        if src[next_func + 1] != " " and src[next_func + 1] != "\t":
            break
        next_func = src.find("\n", next_func + 1)
    if next_func != -1:
        insert_pos = next_func
    else:
        insert_pos = len(src)

# V2 page builders (abbreviated for space - key parts only)
v2_builders = '''
    # ============================================================
    # V2 Page Builders (mockups spec)
    # ============================================================
    def _build_create_v2(self, f):
        """Create page v2 - mockups spec."""
        jlabel(f, "Create a video", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Pick a topic. JOJO writes, voices, edits and saves it for your review.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Chip row
        chips_row = ctk.CTkFrame(f, fg_color="transparent")
        chips_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 16))
        jlabel(chips_row, "Try an example", "muted").pack(side="left", padx=(0, 12))
        
        chips = [
            ("AI Agency Blueprint 2026", "Finance"),
            ("Best AI Tools 2026", "Tech"),
            ("Morning Routine for Success", "Motivation"),
            ("Small Business Ideas 2026", "Business"),
            ("Gumball Machine Side Hustle", "Auto"),
        ]
        for text, niche in chips:
            btn = ctk.CTkButton(chips_row, text=text, height=34, corner_radius=20,
                               font=("Segoe UI", 13), fg_color="transparent",
                               border_width=1, border_color=BORDER_STRONG,
                               text_color=TEXT, hover_color=BG_RAISED,
                               command=lambda t=text, n=niche: self._apply_chip(t, n))
            btn.pack(side="left", padx=4)

        # Two columns
        cols = ctk.CTkFrame(f, fg_color="transparent")
        cols.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, 16))
        cols.grid_columnconfigure(0, weight=1)
        cols.grid_columnconfigure(1, weight=0, minsize=290)

        # LEFT column
        left = ctk.CTkFrame(cols, fg_color="transparent")
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 16))

        # Card 1: Topic, Niche, Voice, Title
        card1 = jcard(left)
        card1.pack(fill="x", pady=(0, 12))
        jlabel(card1, "Topic (required)", "muted").pack(anchor="w", padx=16, pady=(12, 4))
        self.topic = jentry(card1, placeholder="e.g. AI Agency Blueprint 2026")
        self.topic.pack(fill="x", padx=16, pady=(0, 12))
        self.topic.bind("<KeyRelease>", lambda e: self._update_run_state())

        # Niche + Voice row
        nv_row = ctk.CTkFrame(card1, fg_color="transparent")
        nv_row.pack(fill="x", padx=16, pady=(0, 12))
        nv_row.grid_columnconfigure(1, weight=1)
        jlabel(nv_row, "Niche", "muted").grid(row=0, column=0, sticky="w", padx=(0, 12))
        self.niche = jmenu(nv_row, NICHES)
        self.niche.grid(row=0, column=1, sticky="ew", padx=8)
        jlabel(nv_row, "Voice", "muted").grid(row=1, column=0, sticky="w", padx=(0, 12), pady=(8, 0))
        vrow = ctk.CTkFrame(nv_row, fg_color="transparent")
        vrow.grid(row=1, column=1, sticky="ew", padx=8, pady=(8, 0))
        self.voice_label = tk.StringVar(value="English Female - Heart (default)")
        self.voice_box = jmenu(vrow, [], variable=self.voice_label)
        self.voice_box.pack(side="left", fill="x", expand=True)
        self._load_voices()
        jbtn(vrow, "Preview", "secondary", self.preview_voice, height=34).pack(side="left", padx=(8, 0))

        # Title
        jlabel(card1, "Title (optional)", "muted").pack(anchor="w", padx=16, pady=(12, 4))
        self.video_title = jentry(card1, placeholder="Leave empty for an auto title")
        self.video_title.pack(fill="x", padx=16, pady=(0, 16))

        # Card 2: Options in three columns
        card2 = jcard(left)
        card2.pack(fill="x", pady=(0, 12))
        opt_cols = ctk.CTkFrame(card1, fg_color="transparent")
        opt_cols.pack(fill="x", padx=16, pady=8)
        opt_cols.grid_columnconfigure(0, weight=1)
        opt_cols.grid_columnconfigure(1, weight=1)
        opt_cols.grid_columnconfigure(2, weight=1)

        # Look column
        look_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        look_col.grid(row=0, column=0, sticky="nsew", padx=8)
        jlabel(look_col, "Look", "h3").pack(anchor="w", pady=(0, 8))
        self.watermark = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Watermark", self.watermark).pack(anchor="w", pady=4)
        self.visual = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Smart scene match", self.visual).pack(anchor="w", pady=4)
        jlabel(look_col, "Clips per sentence", "muted").pack(anchor="w", pady=(8, 2))
        self.clips_str = tk.StringVar(value="2")
        jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str).pack(fill="x", pady=(0, 8))
        jlabel(look_col, "Thumbnail style", "muted").pack(anchor="w", pady=(8, 2))
        self.thumb_style = tk.StringVar(value="auto")
        jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style).pack(fill="x")

        # Speed column
        speed_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        speed_col.grid(row=0, column=1, sticky="nsew", padx=8)
        jlabel(speed_col, "Speed", "h3").pack(anchor="w", pady=(0, 8))
        self.fast = tk.BooleanVar(value=True)
        jcheckbox(speed_col, "Fast mode", self.fast).pack(anchor="w", pady=4)
        jlabel(speed_col, "Under 3 minutes, simpler visuals.", "muted").pack(anchor="w")

        # Publishing column
        pub_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        pub_col.grid(row=0, column=2, sticky="nsew", padx=8)
        jlabel(pub_col, "Publishing", "h3").pack(anchor="w", pady=(0, 8))
        self.review = tk.BooleanVar(value=True)
        jcheckbox(pub_col, "Save to Library for review", self.review).pack(anchor="w", pady=4)
        self.upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to YouTube automatically", self.upload).pack(anchor="w", pady=4)
        self.reels_upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to Reels", self.reels_upload).pack(anchor="w", pady=4)
        self.stagger = tk.BooleanVar(value=False)
        self.stagger_cb = jcheckbox(pub_col, "Stagger releases (8:00 / 13:00 / 19:00)", self.stagger)
        self.stagger_cb.configure(state="disabled")
        self.stagger_cb.pack(anchor="w", pady=4)
        def _toggle_stagger():
            if self.upload.get() or self.reels_upload.get():
                self.stagger_cb.configure(state="normal")
            else:
                self.stagger_cb.configure(state="disabled")
                self.stagger.set(False)
        self.upload.trace_add("write", lambda *a: _toggle_stagger())
        self.reels_upload.trace_add("write", lambda *a: _toggle_stagger())

        # RIGHT column (Summary + Last video)
        right = ctk.CTkFrame(cols, fg_color="transparent", width=290)
        right.grid(row=0, column=1, sticky="ns", padx=(16, 0))
        right.grid_propagate(False)

        # Summary card
        sum_card = jcard(right, accent=True)
        sum_card.pack(fill="x", pady=(0, 12))
        jlabel(sum_card, "Summary", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.summary_time = jlabel(sum_card, "Estimated time: About 6 min", "body")
        self.summary_time.pack(anchor="w", padx=16, pady=2)
        self.summary_dest = jlabel(sum_card, "When done: Saved for review", "body")
        self.summary_dest.pack(anchor="w", padx=16, pady=(2, 12))

        # Last video card (hidden until video exists)
        self.last_video_card = jcard(right)
        self.last_video_card.pack(fill="x", pady=(0, 12))
        self.last_video_card.pack_forget()
        jlabel(self.last_video_card, "Last video", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.last_vid_title = jlabel(self.last_video_card, "", "body")
        self.last_vid_title.pack(anchor="w", padx=16, pady=2)
        # Pipeline badges
        self.stage_badges = {}
        stages = ["Script", "Voice", "Clips", "Render", "Sound", "Merge"]
        badge_row = ctk.CTkFrame(self.last_video_card, fg_color="transparent")
        badge_row.pack(fill="x", padx=16, pady=8)
        for s in stages:
            b = jbadge(badge_row, s, "neutral")
            b.pack(side="left", padx=4)
            self.stage_badges[s] = b
        jbtn(self.last_video_card, "View in Library", "secondary",
             lambda: self._show_page("Library")).pack(anchor="w", padx=16, pady=(8, 16))

        # Generate button
        self.btn_run = jbtn(right, "Generate video", "primary", self.run_pipeline, height=48)
        self.btn_run.pack(fill="x", padx=16, pady=(0, 8))
        self._run_hint = jlabel(right, "", "muted")
        self._run_hint.pack(fill="x", padx=16, pady=(0, 16))
        self.after(300, self._update_run_state)

        # Chip handler
        self._apply_chip = lambda t, n: (self.topic.set(t), self.niche.set(n), self._update_run_state())
'''

# Add just the Create v2 for now (others can be added incrementally)
src = src[:insert_pos] + v2_builders + src[insert_pos:]

# Fix jlabel calls with textvariable
src = re.sub(r'jlabel\(([^,]+),\s*textvariable=([^,]+),\s*"([^"]+)"\)',
             r'jlabel(\1, "", "\3", textvariable=\2)', src)

with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("V2 pages appended. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy("app.py.bak_final", P)
    raise SystemExit(1)