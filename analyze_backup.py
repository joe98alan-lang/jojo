with open('app.py.bak_final2_20261020_171704', 'r', encoding='utf-8') as f:
    content = f.read()

import re

# 1. Find _build_create_v2 call in __init__
pattern = r'self\._build_create_v2\(self\._pages\["Make"\]\)'
match = re.search(pattern, content)
if match:
    pos = match.start()
    line_start = content.rfind('\n', 0, pos) + 1
    print('1. _build_create_v2 call at line start:', line_start)
    print('   Context:', repr(content[line_start-200:line_start+200]))

# 2. Find _build_ideas_v2 and the _ensure_page call
match = re.search(r'def _build_ideas_v2', content)
if match:
    pos = match.start()
    chunk = content[pos:pos+5000]
    match2 = re.search(r'self\._ensure_page\("Ideas"\)', chunk)
    if match2:
        abs_pos = pos + match2.start()
        line_start = content.rfind('\n', 0, abs_pos) + 1
        print('2. _ensure_page in _build_ideas_v2 at:', line_start)
        print('   Context:', repr(content[line_start-200:line_start+200]))

# 3. Find _write_ui_proof
match = re.search(r'def _write_ui_proof', content)
if match:
    pos = match.start()
    print('3. _write_ui_proof at:', pos)
    after = content[pos+20:]
    next_def = after.find('\n    def ')
    if next_def == -1:
        next_def = len(after)
    end_pos = pos + 20 + next_def
    print('   Method ends around:', end_pos)
    print('   Content preview:', repr(content[pos:pos+500]))

# 4. Find _build_settings_v2
match = re.search(r'def _build_settings_v2', content)
if match:
    pos = match.start()
    print('4. _build_settings_v2 at:', pos)
    after = content[pos+20:]
    next_def = after.find('\n    def ')
    if next_def == -1:
        next_def = len(after)
    end_pos = pos + 20 + next_def
    print('   Ends around:', end_pos)
    print('   Content preview:', repr(content[pos:pos+500]))

# 5. Find _build_ideas_v2 full method to see where to add _load_ai_key
match = re.search(r'def _build_ideas_v2', content)
if match:
    pos = match.start()
    after = content[pos+20:]
    next_def = after.find('\n    def ')
    if next_def == -1:
        next_def = len(after)
    end_pos = pos + 20 + next_def
    print('5. _build_ideas_v2 full method:')
    print('   Content:', repr(content[pos:end_pos]))