with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Remove the duplicate lines and fix indentation
# Lines 5517-5520 have the duplicate/incorrect lines
# Remove lines 5518-5520 (indices 5517-5520)

new_lines = lines[:5517] + [
    '        self.settings_section = tk.StringVar(value="accounts")\n',
    '        self._settings_frames = {}\n',
    '        self._settings_menu_buttons = {}\n',
    '        for label, key in menu_items:\n',
] + lines[5521:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Fixed initialization")