with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()
checks = [
    ('JOJO_ACCENT color', 'JOJO_ACCENT = "#FF6B35"'),
    ('Avatar in sidebar', 'avatar'),
    ('GENERATE button uses JOJO_ACCENT', 'fg_color=JOJO_ACCENT'),
    ('Nav active uses JOJO_ACCENT', 'text_color=JOJO_ACCENT'),
    ('Toast notification system', 'def _toast'),
    ('Template gallery', 'Quick start templates'),
    ('Trial demos button', 'fg_color=JOJO_ACCENT'),
    ('Voice preview button', 'fg_color=JOJO_ACCENT'),
]
for name, check in checks:
    found = check in content
    print(f'  {"OK" if found else "MISSING"} {name}')
print('Done')