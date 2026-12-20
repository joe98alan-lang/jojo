with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the _settings_show method end
in_show = False
for i, line in enumerate(lines):
    if 'def _settings_show' in line:
        in_show = True
    if i > 5550 and i < 5570:
        print(f'{i+1}: {repr(lines[i].rstrip())})')
    if i > 5550 and 'def _settings_build_accounts' in lines[i]:
        break