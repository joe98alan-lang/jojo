import datetime, shutil, re

P = "app.py"
BAK = "app.py.bak_fix_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# ============================================================
# 1. Add settings_section and _settings_trace_set in __init__ BEFORE sidebar creation
# Find: "# ---------- sidebar + pages (reference: left rail nav) ----------"
# Insert before that line
# ============================================================
old_init_sidebar = '''# ---------- sidebar + pages (reference: left rail nav) ----------
        body = ctk.CTkFrame(self, fg_color="transparent")'''

new_init_sidebar = '''        # Settings section StringVar (must exist before any page builder runs)
        self.settings_section = tk.StringVar(value="accounts")
        self._settings_trace_set = False

        # ---------- sidebar + pages (reference: left rail nav) ----------
        body = ctk.CTkFrame(self, fg_color="transparent")'''

src = src.replace(old_init_sidebar, new_init_sidebar)

# ============================================================
# 2. Fix _build_settings_content - make it a proper method, not nested
# Find the nested _build_settings_content inside _update_stat_cards and move it out
# ============================================================

# First, remove the nested _build_settings_content from _update_stat_cards
old_nested = '''    def _update_stat_cards(self):
        """Update the stat cards with current stats."""
        try:
            ready, published, queued, failed, broll = self.get_stats()
            if hasattr(self, 'stat_cards'):
                self.stat_cards['ready'].configure(text=str(ready))
                self.stat_cards['published'].configure(text=str(published))
                self.stat_cards['queued'].configure(text=str(queued))
                self.stat_cards['failed'].configure(text=str(0))  # failed not tracked yet
        except Exception:
            pass
        def _build_settings_content():
            for w in self.settings_content.winfo_children():
                w.destroy()
            section = self.settings_section.get()
            if section == "accounts":
                self._build_accounts_section()
            else:
                jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
            self.settings_section.trace_add("write", lambda *a: _build_settings_content())
            _build_settings_content()'''

new_update = '''    def _update_stat_cards(self):
        """Update the stat cards with current stats."""
        try:
            ready, published, queued, failed, broll = self.get_stats()
            if hasattr(self, 'stat_cards'):
                self.stat_cards['ready'].configure(text=str(ready))
                self.stat_cards['published'].configure(text=str(published))
                self.stat_cards['queued'].configure(text=str(queued))
                self.stat_cards['failed'].configure(text=str(0))  # failed not tracked yet
        except Exception:
            pass

    def _build_settings_content(self):
        if not hasattr(self, "settings_section"):
            return
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        if not getattr(self, "_settings_trace_set", False):
            self._settings_trace_set = True
            self.settings_section.trace_add("write", lambda *a: self._build_settings_content())
        self._build_settings_content()'''

src = src.replace(old_nested, new_update)

# ============================================================
# 3. Fix _build_settings_content trace_add call - change lambda to use self._build_settings_content
# (already done above in the replacement, but double-check)
# ============================================================

# ============================================================
# 4. In _build_settings_content, fix the trace_add call to use self._build_settings_content
# (Already done in the replacement above)
# ============================================================

# ============================================================
# 5. Ensure _build_settings_content is a proper method (not nested)
# Already done in the replacement above - it's now a proper method
# ============================================================

# ============================================================
# 6. Remove the nested _build_settings_content definition from _update_stat_cards
# Already done in the replacement above
# ============================================================

# ============================================================
# 6. In _update_stat_cards, remove the call to _build_settings_content()
# Already done in the replacement above
# ============================================================

# ============================================================
# 7. Fix _build_settings_content trace_add - change lambda to use self._build_settings_content
# Already done in the replacement above
# ============================================================

# ============================================================
# 7. Fix _ensure_page to use correct keys for v2_builder dict
# The name parameter uses internal keys (Make, Ideas, Channel, etc.)
# but the dict uses display names (Create, Topics, Library, etc.)
# Fix the dict keys to match the internal names
# ============================================================
old_v2_dict = '''                v2_builder = {"Create": self._build_create_v2,
                              "Topics": self._build_ideas_v2,
                              "Library": self._build_channel_v2,
                              "Growth": self._build_growth_v2,
                              "Autopilot": self._build_crew_v2,
                              "Settings": self._build_settings_v2}.get(name)'''

new_v2_dict = '''                v2_builder = {"Make": self._build_create_v2,
                              "Ideas": self._build_ideas_v2,
                              "Channel": self._build_channel_v2,
                              "Grow": self._build_growth_v2,
                              "Crew": self._build_crew_v2,
                              "Settings": self._build_settings_v2}.get(name)'''

src = src.replace(old_v2_dict, new_v2_dict)

# ============================================================
# 8. Fix _show_page to use correct key mapping for Settings
# The _show_page receives display names but _ensure_page expects internal keys
# ============================================================
old_show = '''    def _show_page(self, name: str):
        # Lazy pages: Ideas/Channel/Grow build on first visit, never at boot.
        # Map display names to internal page keys
        key_map = {"Create": "Make", "Topics": "Ideas",
                   "Library": "Channel", "Growth": "Grow",
                   "Autopilot": "Crew", "Settings": "Settings"}
        page_key = key_map.get(name, name)
        self._ensure_page(page_key)'''

new_show = '''    def _show_page(self, name: str):
        # Lazy pages: Ideas/Channel/Grow build on first visit, never at boot.
        # Map display names to internal page keys
        key_map = {"Create": "Make", "Topics": "Ideas",
                   "Library": "Channel", "Growth": "Grow",
                   "Autopilot": "Crew", "Settings": "Settings"}
        page_key = key_map.get(name, name)
        self._ensure_page(page_key)'''

src = src.replace(old_show, new_show)

# ============================================================
# 9. In _build_settings_v2, remove the duplicate settings_section creation
# Since we now create it in __init__, remove the line that creates it again
# ============================================================
old_settings_init = '''        jlabel(f, "Settings", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Accounts, defaults, license and updates.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Left sub-menu
        main_row = ctk.CTkFrame(f, fg_color="transparent")
        main_row.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        main_row.grid_columnconfigure(1, weight=1)

        # Left menu
        menu = ctk.CTkFrame(main_row, fg_color=BG_CARD, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        menu.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        menu.grid_propagate(False)
        menu.configure(width=170)

        menu_items = [
            ("Accounts", "accounts"),
            ("Defaults", "defaults"),
            ("AI", "ai"),
            ("Storage", "storage"),
            ("License", "license"),
            ("About", "about"),
        ]
        self.settings_section = tk.StringVar(value="accounts")'''

new_settings_init = '''        jlabel(f, "Settings", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Accounts, defaults, license and updates.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Left sub-menu
        main_row = ctk.CTkFrame(f, fg_color="transparent")
        main_row.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        main_row.grid_columnconfigure(1, weight=1)

        # Left menu
        menu = ctk.CTkFrame(main_row, fg_color=BG_CARD, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        menu.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        menu.grid_propagate(False)
        menu.configure(width=170)

        menu_items = [
            ("Accounts", "accounts"),
            ("Defaults", "defaults"),
            ("AI", "ai"),
            ("Storage", "storage"),
            ("License", "license"),
            ("About", "about"),
        ]
        # self.settings_section is created in __init__'''

src = src.replace(old_settings_init, new_settings_init)

# Also remove the line that creates settings_section in _build_settings_v2
src = src.replace('        self.settings_section = tk.StringVar(value="accounts")\n', '')

# ============================================================
# 10. In _build_settings_v2, fix the trace_add callback to use self._build_settings_content
# ============================================================
old_trace = '        self.settings_section.trace_add("write", lambda *a: _build_settings_content())'
new_trace = '        self.settings_section.trace_add("write", lambda *a: self._build_settings_content())'
src = src.replace(old_trace, new_trace)

# ============================================================
# 11. In _build_settings_v2, fix the call to _build_settings_content to use self.
# ============================================================
old_call = '_build_settings_content()\n        def _build_accounts_section(self):'
new_call = 'self._build_settings_content()\n    def _build_accounts_section(self):'
src = src.replace(old_call, new_call)

# ============================================================
# Write and verify
# ============================================================
with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("All edits applied. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy(BAK, P)
    raise SystemExit(1)