with open('gates.py', 'r', encoding='utf-8') as f:
    content = f.read()

import re
for m in re.finditer(r'TEST|test.*gate', content):
    start = max(0, m.start() - 100)
    end = min(len(content), m.end() + 100)
    print(f'...{content[start:end]}...')
    print('---')
    if m.start() > 5000:
        break