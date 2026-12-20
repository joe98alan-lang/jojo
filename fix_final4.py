with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove the nested _build_settings_content from _update_stat_cards
# The pattern is: _update_stat_cards ends, then _build_settings_content is defined as nested
# We need to keep only the _update_stat_cards method without the nested function

old_block = '''    def _update_stat_cards(self):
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
            self.settings_section.trace_add("write", lambda *a: self._build_settings_content())
            _build_settings_content()
    def _build_accounts_section(self):'''

new_block = '''    def _update_stat_cards(self):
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
    def _build_accounts_section(self):'''

content = content.replace(old_block, new_block)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Removed nested _build_settings_content from _update_stat_cards")