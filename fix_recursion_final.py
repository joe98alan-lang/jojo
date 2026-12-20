with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find and remove the recursive call in _build_ideas_v2
old = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._ensure_page("Ideas")
        self._load_ai_key()


    def _schedule_publish(self):'''

new = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._load_ai_key()


    def _schedule_publish(self):'''

if old in content:
    content = content.replace(old, new)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed infinite recursion in _build_ideas_v2')
else:
    print('Pattern not found')
    import re
    matches = list(re.finditer(r'self\._ensure_page\("Ideas"\)', content))
    for m in matches:
        pos = m.start()
        print('Found at', pos)
        print(repr(content[pos-200:pos+200]))