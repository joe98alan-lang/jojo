with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Add _settings_frames and _settings_menu_buttons initialization after settings_section
# Find line 5516 (0-indexed: 5515) where settings_section is initialized
new_lines = lines[:5517] + [
    '        self._settings_frames = {}\n',
    '        self._settings_menu_buttons = {}\n',
] + lines[5517:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Added _settings_frames and _settings_menu_buttons initialization")