with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the _settings_show method - pass explicit scrollbar colors
old = '''        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content)'''

new_text = '''        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content, fg_color=BG_APP, scrollbar_fg_color=BG_APP, scrollbar_button_color=BORDER)'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed CTkScrollableFrame with explicit colors')
else:
    print('Pattern not found')