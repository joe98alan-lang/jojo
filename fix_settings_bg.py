with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the _settings_show method - remove fg_color="transparent" from CTkScrollableFrame
old = '''        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content, fg_color="transparent")'''

new_text = '''        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content)'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed CTkScrollableFrame fg_color')
else:
    print('Pattern not found')