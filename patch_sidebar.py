with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find sidebar section and bottom bar
sidebar_start = -1
sidebar_end = -1
bottom_start = -1
bottom_end = -1
pages_start = -1
pages_end = -1
ensure_start = -1
ensure_end = -1

for i, line in enumerate(lines):
    if '# Jojo avatar + brand header' in line:
        sidebar_start = i
    if sidebar_start != -1 and sidebar_end == -1:
        if 'self._nav_btns = {}' in line:
            # Find the end of sidebar section
            pass
    if 'self.nav_dot = ctk.CTkLabel' in line:
        pass
    if 'ctk.CTkLabel(side, text="v8"' in line:
        sidebar_end = i + 1
    if '# ---------- footer: progress' in line:
        bottom_start = i
    if 'self._restore_settings()' in line and bottom_start != -1 and bottom_end == -1:
        bottom_end = i
    if 'self._pages = {}' in line and pages_start == -1:
        pages_start = i
    if 'self._built_pages = ' in line and pages_start != -1 and pages_end == -1:
        pages_end = i + 1
    if 'def _ensure_page' in line:
        ensure_start = i

print(f'sidebar: {sidebar_start} - {sidebar_end}')
print(f'bottom: {bottom_start} - {bottom_end}')
print(f'pages: {pages_start} - {pages_end}')
print(f'ensure: {ensure_start}')

if sidebar_start != -1:
    print('--- SIDEBAR ---')
    for i in range(sidebar_start, min(sidebar_start + 50, len(lines))):
        clean = lines[i].encode('ascii', 'ignore').decode('ascii')
        if lines[i].strip():
            print(f'{i+1}: {clean.rstrip()}')

if bottom_start != -1:
    print('--- BOTTOM ---')
    for i in range(bottom_start, min(bottom_start + 30, len(lines))):
        clean = lines[i].encode('ascii', 'ignore').decode('ascii')
        if lines[i].strip():
            print(f'{i+1}: {clean.rstrip()}')

if pages_start != -1:
    print('--- PAGES ---')
    for i in range(pages_start, min(pages_start + 30, len(lines))):
        clean = lines[i].encode('ascii', 'ignore').decode('ascii')
        if lines[i].strip():
            print(f'{i+1}: {clean.rstrip()}')

if ensure_start != -1:
    print('--- ENSURE ---')
    for i in range(ensure_start, min(ensure_start + 40, len(lines))):
        clean = lines[i].encode('ascii', 'ignore').decode('ascii')
        if lines[i].strip():
            print(f'{i+1}: {clean.rstrip()}')