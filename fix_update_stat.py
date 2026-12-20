with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix _update_stat_cards to handle missing settings_section
old_update = '''    def _update_stat_cards(self):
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
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        self.settings_section.trace_add("write", lambda *a: self._build_settings_content())
        _build_settings_content()'''

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(old_update, new_update)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed _update_stat_cards to remove misplaced _build_settings_content")