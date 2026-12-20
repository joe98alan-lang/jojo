with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix _build_settings_content to be a proper method with self
old_settings_content = '''    def _build_settings_content():
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        self.settings_section.trace_add("write", lambda *a: _build_settings_content())
        _build_settings_content()'''

new_settings_content = '''    def _build_settings_content(self):
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        self.settings_section.trace_add("write", lambda *a: self._build_settings_content())
        self._build_settings_content()'''

content = content.replace(old_settings_content, new_settings_content)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed _build_settings_content to be a proper method")