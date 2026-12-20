with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the infinite recursion in _build_ideas_v2 (third occurrence)
old = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._ensure_page("Ideas")
        self._load_ai_key()

    def _schedule_publish(self):'''

new_text = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._load_ai_key()

    def _schedule_publish(self):'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed infinite recursion in _build_ideas_v2')
else:
    print('Pattern not found')
    # Try alternative
    import re
    matches = list(re.finditer(r'self\._ensure_page\("Ideas"\)', content))
    for i, match in enumerate(matches):
        pos = match.start()
        print(f'Occurrence {i+1} at {pos}:')
        print(content[pos-100:pos+100])
        print('---')