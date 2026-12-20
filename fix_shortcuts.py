with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Add keyboard shortcuts after window configure (line 426, index 425)
shortcut_code = [
    '\n',
    '        # Keyboard shortcuts\n',
    '        self.bind("<Control-Return>", lambda e: self.run_pipeline())  # Ctrl+Enter = Generate\n',
    '        self.bind("<Command-Return>", lambda e: self.run_pipeline())  # Cmd+Enter = Generate (Mac)\n',
    '        self.bind("<Control-n>", lambda e: self._show_page("Make"))  # Ctrl+N = New video\n',
    '        self.bind("<Command-n>", lambda e: self._show_page("Make"))  # Cmd+N = New video (Mac)\n',
    '        self.bind("<Control-i>", lambda e: self._show_page("Ideas"))  # Ctrl+I = Ideas\n',
    '        self.bind("<Command-i>", lambda e: self._show_page("Ideas"))  # Cmd+I = Ideas (Mac)\n',
    '        self.bind("<Control-y>", lambda e: self._show_page("Channel"))  # Ctrl+Y = Channel/YouTube\n',
    '        self.bind("<Command-y>", lambda e: self._show_page("Channel"))  # Cmd+Y = Channel (Mac)\n',
    '        self.bind("<Control-g>", lambda e: self._show_page("Grow"))  # Ctrl+G = Grow\n',
    '        self.bind("<Command-g>", lambda e: self._show_page("Grow"))  # Cmd+G = Grow (Mac)\n',
    '        self.bind("<Control-k>", lambda e: self._show_page("Crew"))  # Ctrl+K = Crew\n',
    '        self.bind("<Command-k>", lambda e: self._show_page("Crew"))  # Cmd+K = Crew (Mac)\n',
    '        self.bind("<Control-a>", lambda e: self._show_page("Autopilot"))  # Ctrl+A = Autopilot\n',
    '        self.bind("<Command-a>", lambda e: self._show_page("Autopilot"))  # Cmd+A = Autopilot (Mac)\n',
    '        self.bind("<Control-s>", lambda e: self._save_draft())  # Ctrl+S = Save draft\n',
    '        self.bind("<Command-s>", lambda e: self._save_draft())  # Cmd+S = Save draft (Mac)\n',
    '        self.bind("<Escape>", lambda e: self._on_escape())  # Escape = Stop/Clear\n',
    '\n',
]

# Find the insertion point - after self.configure(fg_color="#141417")
insert_idx = -1
for i, line in enumerate(lines):
    if 'self.configure(fg_color="#141417")' in line:
        insert_idx = i + 1
        break

if insert_idx > 0:
    new_lines = lines[:insert_idx] + shortcut_code + lines[insert_idx:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print(f'Added keyboard shortcuts at line {insert_idx + 1}')
else:
    print('Could not find insertion point')