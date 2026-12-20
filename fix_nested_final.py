with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The issue is that _build_settings_content is still nested inside _update_stat_cards
# Let's find and replace the entire section properly

old_section = '''    def _update_stat_cards(self):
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

new_section = '''    def _update_stat_cards(self):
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

content = content.replace(old_section, new_section)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed _update_stat_cards and _build_settings_content separation")