with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find all _ensure_page("Ideas") occurrences
import re
for match in re.finditer(r'self\._ensure_page\("Ideas"\)', content):
    pos = match.start()
    print('Found at', pos)
    print(content[pos-300:pos+300])
    print('---')