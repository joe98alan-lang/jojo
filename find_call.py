with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the _build_create_v2 call
import re
match = re.search(r'_build_create_v2\(self\._pages\["Make"\]\)', content)
if match:
    pos = match.start()
    print('Found at', pos)
    print(repr(content[pos-300:pos+200]))
else:
    print('Not found')
    # Try simpler search
    match = re.search(r'_build_create_v2', content)
    if match:
        pos = match.start()
        print('Found _build_create_v2 at', pos)
        print(repr(content[pos-300:pos+200]))