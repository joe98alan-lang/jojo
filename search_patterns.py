with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Search for key patterns
import re
patterns = [
    'Use v2 builder',
    'self._build_create_v2',
    'self._ensure_page("Ideas")',
    'jbtn(ai_row',
    'def _write_ui_proof',
    'def _settings_build_about',
    '_settings_frames',
    '_settings_menu_buttons',
]
for p in patterns:
    matches = list(re.finditer(re.escape(p), content))
    print(p + ': ' + str(len(matches)) + ' matches')
    if matches:
        for m in matches[:2]:
            print('  at ' + str(m.start()) + ': ' + repr(content[m.start()-50:m.start()+50]))