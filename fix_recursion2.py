with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove the erroneous _ensure_page call in _build_ideas_v2 (the third occurrence)
# Context around it:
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
    # Show what's actually there
    import re
    match = re.search(r'jbtn\(ai_row, "Test key".*?_load_ai_key\(\)', content, re.DOTALL)
    if match:
        print('Found context:', match.group()[:300])