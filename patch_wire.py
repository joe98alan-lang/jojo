import py_compile, shutil, os, sys, subprocess, traceback, datetime

P = "app.py"
BAK = "app.py.bak_wire_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# ============================================================
# 1. Update sidebar button labels
# ============================================================
old_sidebar = '''        self._nav_btns = {}
        for name, icon in (("Make", ""), ("Ideas", ""), ("Channel", ""),
                            ("Grow", ""), ("Crew", "")):
            b = ctk.CTkButton(side, text=f"{icon}  {name}", anchor="w",
                              font=ctk.CTkFont(size=14, weight="bold"),
                              fg_color="transparent", text_color="#9A9AA6",
                               hover_color="#16283F", height=44,
                              command=lambda n=name: self._show_page(n))
            b.pack(fill="x", padx=10, pady=3)
            self._nav_btns[name] = b'''

new_sidebar = '''        self._nav_btns = {}
        for name, icon, label in (("Make", "", "Create"), ("Ideas", "", "Topics"), ("Channel", "", "Library"),
                            ("Grow", "", "Growth"), ("Crew", "", "Autopilot"), ("Settings", "", "Settings")):
            b = ctk.CTkButton(side, text=f"{icon}  {label}", anchor="w",
                              font=ctk.CTkFont(size=14, weight="bold"),
                              fg_color="transparent", text_color="#9A9AA6",
                               hover_color="#16283F", height=44,
                              command=lambda n=name: self._show_page(n))
            b.pack(fill="x", padx=10, pady=3)
            self._nav_btns[name] = b'''

src = src.replace(old_sidebar, new_sidebar)

# ============================================================
# 2. Update page creation loop to include Settings
# ============================================================
old_pages = '''        self._pages = {}
        for name in ("Make", "Ideas", "Channel", "Grow", "Crew"):
            pg = None
            if name in ("Make", "Channel"):
                try:
                    pg = ctk.CTkScrollableFrame(
                        main, fg_color="#141417",
                        scrollbar_fg_color="#141417",
                        scrollbar_button_color="#34343A",
                        scrollbar_button_hover_color="#4A4A52")
                except Exception:  # noqa: BLE001
                    pg = None
            if pg is None:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=4, pady=2)
            self._pages[name] = pg'''

new_pages = '''        self._pages = {}
        for name in ("Make", "Ideas", "Channel", "Grow", "Crew", "Settings"):
            pg = None
            if name in ("Make", "Channel"):
                try:
                    pg = ctk.CTkScrollableFrame(
                        main, fg_color="#141417",
                        scrollbar_fg_color="#141417",
                        scrollbar_button_color="#34343A",
                        scrollbar_button_hover_color="#4A4A52")
                except Exception:  # noqa: BLE001
                    pg = None
            if pg is None:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=4, pady=2)
            self._pages[name] = pg'''

src = src.replace(old_pages, new_pages)

# ============================================================
# 3. Update _ensure_page to use v2 builders with fallback
# ============================================================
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
        """Build a lazy page on demand. Try v2 first, fallback to old."""
        try:
            if not hasattr(self, "_page_source"):
                self._page_source = {}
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
                        self._page_source[page_key] = "v2"
                    elif old_builder:
                        old_builder(self._pages[page_key])
                        self._page_source[page_key] = "fallback"
                    else:
                        self._page_source[page_key] = "missing"
                except Exception as e:
                    import traceback
                    with open("run_error.txt", "a", encoding="utf-8") as f:
                        f.write(f"[{name}] v2 failed: {e}\\n{traceback.format_exc()}\\n")
                    if old_builder:
                        try:
                            old_builder(self._pages[page_key])
                            self._page_source[page_key] = "fallback"
                        except Exception:
                            self._page_source[page_key] = "error"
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

# ============================================================
# 4. Update _show_page to use new page key mapping
# ============================================================
old_show = '''    def _show_page(self, name: str):
        # Lazy pages: Ideas/Channel/Grow build on first visit, never at boot.
        self._ensure_page(name)
        for n, pg in self._pages.items():
            try:
                pg.pack_forget() if n != name else pg.pack(
                    fill="both", expand=True, padx=4, pady=2)
            except Exception:  # noqa: BLE001
                pass
        for n, btn in self._nav_btns.items():
            try:
                if n == name:
                    btn.configure(fg_color="#26262B", text_color=JOJO_ACCENT,
                                  border_width=1, border_color=JOJO_ACCENT)
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6",
                                  border_width=0)
            except Exception:  # noqa: BLE001
                pass'''

new_show = '''    def _show_page(self, name: str):
        # Lazy pages: Ideas/Channel/Grow build on first visit, never at boot.
        # Map display names to internal page keys
        key_map = {"Create": "Make", "Topics": "Ideas",
                   "Library": "Channel", "Growth": "Grow",
                   "Autopilot": "Crew", "Settings": "Settings"}
        page_key = key_map.get(name, name)
        self._ensure_page(page_key)
        for n, pg in self._pages.items():
            try:
                pg.pack_forget() if n != page_key else pg.pack(
                    fill="both", expand=True, padx=4, pady=2)
            except Exception:  # noqa: BLE001
                pass
        for n, btn in self._nav_btns.items():
            try:
                if n == name:
                    btn.configure(fg_color="#26262B", text_color=JOJO_ACCENT,
                                  border_width=1, border_color=JOJO_ACCENT)
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6",
                                  border_width=0)
            except Exception:  # noqa: BLE001
                pass'''

src = src.replace(old_show, new_show)

# ============================================================
# 5. Add _write_ui_proof method before _ensure_page
# ============================================================
proof_method = '''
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
                f.write("\\n".join(lines))
        except Exception as e:
            with open("run_error.txt", "a", encoding="utf-8") as f:
                f.write(f"_write_ui_proof failed: {e}\\n")\n'''

# Insert before _ensure_page
src = src.replace("    def _ensure_page", proof_method + "\n    def _ensure_page")

# ============================================================
# 5b. Call _write_ui_proof at end of __init__ (after _series_tick)
# ============================================================
old_startup = '''        try:
            self.after(60000, self._series_tick)
        except Exception:  # noqa: BLE001
            pass

        # ---------- footer: progress + status ----------'''

new_startup = '''        try:
            self.after(60000, self._series_tick)
        except Exception:  # noqa: BLE001
            pass
        # Write UI proof after 4 seconds
        try:
            self.after(4000, self._write_ui_proof)
        except Exception:  # noqa: BLE001
            pass

        # ---------- footer: progress + status ----------'''

src = src.replace(old_startup, new_startup)

# ============================================================
# Apply all changes
# ============================================================
with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("Patches applied. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy(BAK, P)
    raise SystemExit(1)