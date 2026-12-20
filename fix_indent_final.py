with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix: Remove the extra indented blank line before _settings_build_accounts
# The issue is there's a line with just 4 spaces between _settings_show and _settings_build_accounts
old = '\n    \n    def _settings_build_accounts(self, f):'
new = '\n\n    def _settings_build_accounts(self, f):'

content = content.replace(old, new)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed!")