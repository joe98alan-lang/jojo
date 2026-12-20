with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix: separate _build_settings_content from _update_stat_cards
# Find the nested function and move it out

# Find the start of _update_stat_cards
update_start = -1
for i, line in enumerate(lines):
    if 'def _update_stat_cards(self):' in line:
        update_start = i
        break

# Find the end of _update_stat_cards (before the next method)
update_end = -1
if update_start != -1:
    for i in range(update_start + 1, len(lines)):
        if lines[i].strip().startswith('def ') and i > update_start:
            update_end = i
            break
    if update_end == -1:
        update_end = len(lines)

print(f"_update_stat_cards: lines {update_start+1}-{update_end+1}")

# Find the nested _build_settings_content
build_start = -1
for i in range(update_start + 1, update_end):
    if 'def _build_settings_content():' in lines[i] or 'def _build_settings_content():' in lines[i]:
        build_start = i
        break

print(f"_build_settings_content starts at line {build_start+1}")

# Find the end of _build_settings_content (before _build_accounts_section)
build_end = -1
if build_start != -1:
    for i in range(build_start + 1, update_end):
        if lines[i].strip().startswith('def _build_accounts_section'):
            build_end = i
            break
    if build_end == -1:
        build_end = update_end

print(f"_build_settings_content: lines {build_start+1}-{build_end+1}")

# Now we need to:
# 1. Remove the nested function from _update_stat_cards
# 2. Ensure _build_settings_content is a proper method at class level

# Let's rebuild this section properly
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
        self._build_settings_content()

    def _build_accounts_section(self):'''

# Find the exact text to replace
old_text = ''
for i in range(update_start, build_end):
    old_text += lines[i]

print("Replacing...")
content = ''.join(lines)
new_content = content.replace(old_text, new_update)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(new_content)

print("Done")