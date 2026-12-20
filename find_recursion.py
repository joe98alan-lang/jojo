with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

import re
for match in re.finditer(r'self\._ensure_page\("Ideas"\)', content):
    pos = match.start()
    line_start = content.rfind('\n', 0, pos) + 1
    line_end = content.find('\n', pos)
    line = content[line_start:line_end]
    context_start = max(0, pos - 200)
    context_end = min(len(content), pos + 200)
    print('Found at', pos)
    print('Line:', repr(line))
    print('Context:', repr(content[context_start:context_end]))
    print('---')