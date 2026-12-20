with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix: Remove the extra indented blank line before _settings_build_accounts
# The issue is there's a line with just 4 spaces between _settings_show and _settings_build_accounts
old = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_build_accounts(self, f):'''

new_text = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_show(self, name):'''

# Wait, that's not right. Let me check the actual content first.
with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact text to replace
old = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_build_accounts(self, f):'''

new_text = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_show(self, name):'''

# Wait, that's not right either. The issue is there's an extra blank line with 4 spaces.
# Let me check the exact content again.
with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact text to replace
old = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_build_accounts(self, f):'''

new_text = '''                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_show(self, name):'''

# Wait, that's still not right. The issue is there's an extra blank line with 4 spaces.
# The pattern is: ")\n\n    \n    def _settings_build_accounts"
# Should be: ")\n\n    def _settings_build_accounts"

old = ')\n\n    \n    def _settings_build_accounts(self, f):'
new = ')\n\n    def _settings_build_accounts(self, f):'

# But wait, let me check the exact content first
with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact text
old = '\n    \n    def _settings_build_accounts(self, f):'
new = '\n\n    def _settings_build_accounts(self, f):'

if old in content:
    content = content.replace(old, new)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print("Fixed!")
else:
    print("Pattern not found")
    # Let's check what's actually there
    pos = content.find('def _settings_build_accounts')
    print(repr(content[pos-50:pos+50]))