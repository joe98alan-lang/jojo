with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace _ensure_page method (lines 1156-1178, 0-indexed: 1155-1179)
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
            pass

'''

# Replace lines 1155-1178 (0-indexed: 1155-1177)
# 1156-1180 1-indexed = 1155-1179 0-indexed
new_lines = lines[:1155] + new_ensure.splitlines(keepends=True) + lines[1179:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Updated _ensure_page")