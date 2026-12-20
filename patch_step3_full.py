import py_compile, shutil, os, sys, subprocess, traceback, datetime, json, re

P = "app.py"
BAK = "app.py.bak_mockups_full_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# ============================================================
# STEP 3: App shell modifications - precise replacements
# ============================================================

# 1. Replace sidebar (logo + nav items + footer)
old_sidebar_pattern = r'''(        # Jojo avatar \+ brand header
        header_row = ctk\.CTkFrame\(side, fg_color="transparent"\)
        header_row\.pack\(fill="x", padx=16, pady=\(16, 2\)\)
        # Jojo avatar: orange circle with "J" initial
        avatar = ctk\.CTkLabel\(header_row, text="J", font=ctk\.CTkFont\(size=18, weight="bold"\),
                              text_color="white", width=36, height=36, corner_radius=18,
                              fg_color=JOJO_ACCENT\)
        avatar\.pack\(side="left", padx=\(0, 10\)\)
        ctk\.CTkLabel\(header_row, text="JOJO", font=ctk\.CTkFont\(size=22, weight="bold"\),
                     text_color=JOJO_ACCENT\)\.pack\(side="left", anchor="w"\)
        ctk\.CTkLabel\(side, text="STUDIO", font=ctk\.CTkFont\(size=11\),
                     text_color="#9A9AA6"\)\.pack\(anchor="w", padx=18, pady=\(0, 14\)\)
        self\._nav_btns = \{\}
        for name, icon in \(\("Make", ""\), \("Ideas", ""\), \("Channel", ""\),
                            \("Grow", ""\), \("Crew", ""\)\):
            b = ctk\.CTkButton\(side, text=f"{icon}  {name}", anchor="w",
                              font=ctk\.CTkFont\(size=14, weight="bold"\),
                              fg_color="transparent", text_color="#9A9AA6",
                               hover_color="#16283F", height=44,
                              command=lambda n=name: self\._show_page\(n\)\)
            b\.pack\(fill="x", padx=10, pady=3\)
            self\._nav_btns\[name\] = b
        self\.nav_dot = ctk\.CTkLabel\(side, text=" idle", font=ctk\.CTkFont\(size=11\),
                                    text_color="#9A9AA6"\)
        self\.nav_dot\.pack\(side="bottom", anchor="w", padx=18, pady=\(0, 4\)\)
        ctk\.CTkLabel\(side, text="v8", font=ctk\.CTkFont\(size=10\),
                     text_color="#4A4A52"\)\.pack\(side="bottom", anchor="w",
                                                padx=18, pady=\(0, 14\)\))'''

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

# Replace sidebar
src = re.sub(old_sidebar_pattern, new_sidebar, src, flags=re.DOTALL)

# ============================================================
# 2. Replace bottom progress bar (hidden at startup)
# ============================================================
old_bottom = r'''(        # ---------- footer: progress \+ status ----------
        foot = ctk\.CTkFrame\(self, fg_color="transparent"\)
        foot\.pack\(fill="x", padx=16, pady=\(0, 12\)\)
        self\.progress = ctk\.CTkProgressBar\(foot, mode="determinate",
                                           progress_color=NEON\)
        self\.progress\.pack\(fill="x", pady=\(0, 4\)\)
        self\.progress\.set\(0\)
        statusrow = ctk\.CTkFrame\(foot, fg_color="transparent"\)
        statusrow\.pack\(fill="x"\)
        self\.pulse_dot = ctk\.CTkLabel\(statusrow, text="", width=20,
                                      text_color="gray"\)
        self\.pulse_dot\.pack\(side="left"\)
        self\.status = FriendlyVar\(value="Ready  fill Topic, hit GENERATE\."\)
        ctk\.CTkLabel\(statusrow, textvariable=self\.status,
                     anchor="w"\)\.pack\(side="left", fill="x", expand=True\)\s*)'''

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

src = re.sub(old_bottom, new_bottom, src, flags=re.DOTALL)

# ============================================================
# 3. Replace page creation (scrollable frames with proper colors)
# ============================================================
old_pages = r'''(        self\._pages = \{\}
        for name in \("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"\):
            try:
                pg = ctk\.CTkScrollableFrame\(main, fg_color=BG_APP,
                                            scrollbar_fg_color=BG_APP,
                                            scrollbar_button_color=BORDER_STRONG,
                                            scrollbar_button_hover_color=TEXT_PLACEHOLDER\)
            except Exception:
                pg = ctk\.CTkFrame\(main, fg_color="transparent"\)
            pg\.pack\(fill="both", expand=True, padx=PAGE_PAD_X, pady=PAGE_PAD_Y\)
            self\._pages\[name\] = pg)'''

new_pages = '''        self._pages = {}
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
            self._pages[name] = pg'''

# This pattern might not match exactly - let me use a simpler approach
# Just replace the specific lines
src = re.sub(r'for name in \("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"\):', 
             'for name in ("Create", "Topics", "Library", "Growth", "Autopilot", "Settings"):', src)

# ============================================================
# Replace _ensure_page with v2 builders and fallback
# ============================================================
old_ensure = r'''(    def _ensure_page\(self, name: str\):
        """Build a lazy page on demand \(boot only builds Make\). Channel
        fields \(IG creds, Reels URL\) restore here  settings load runs
        before Channel exists, so saved values apply on first visit.
        Never raises\."""
        try:
            if name not in self\._built_pages:
                _builder = \{"Ideas": self\._build_topics,
                            "Channel": self\._build_channel,
                            "Grow": self\._build_growth,
                            "Crew": self\._build_crewpage,
                            "Autopilot": self\._build_autopilot\}\.get\(name\)
                if _builder is not None:
                    _builder\(self\._pages\[name\]\)
                    self\._built_pages\.add\(name\)
                    try:
                        self\._boot_trace_write\(f"page:{name}"\)
                    except Exception:  # noqa: BLE001
                        pass
                    if name == "Channel":
                        self\._restore_channel_fields\(\)
        except Exception:  # noqa: BLE001
            pass)'''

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

# ============================================================
# Add helper methods for progress and sidebar status
# ============================================================
helper_methods = '''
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

# Apply all regex substitutions
print("Applying sidebar replacement...")
src = re.sub(old_sidebar_pattern, new_sidebar, src, flags=re.DOTALL)
print(f"Sidebar replaced: {old_sidebar_pattern[:50]}...")

print("Applying bottom bar replacement...")
src = re.sub(old_bottom, new_bottom, src, flags=re.DOTALL)

print("Applying pages replacement...")
src = re.sub(r'for name in \("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"\):', 
             'for name in ("Create", "Topics", "Library", "Growth", "Autopilot", "Settings"):', src)

print("Applying _ensure_page replacement...")
src = re.sub(old_ensure, new_ensure, src, flags=re.DOTALL)

# Add helper methods before _ensure_page
src = src.replace("    def _ensure_page", helper_methods + "\n    def _ensure_page")

# Save
with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("Phase 2 applied. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    shutil.copy(BAK, P)
    raise SystemExit(1)