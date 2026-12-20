with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the line with settings_section initialization and add _settings_frames and _settings_menu_buttons
for i, line in enumerate(lines):
    if 'self.settings_section = tk.StringVar(value="accounts")' in line:
        lines.insert(i + 1, '        self._settings_frames = {}\n')
        lines.insert(i + 2, '        self._settings_menu_buttons = {}\n')
        print(f"Added initialization after line {i+1}")
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Added _settings_frames and _settings_menu_buttons initialization")