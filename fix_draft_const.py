with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add DRAFT_FILE constant
old_settings = 'SETTINGS_FILE = BASE_DIR / "app_settings.json"'
new_settings = '''SETTINGS_FILE = BASE_DIR / "app_settings.json"
DRAFT_FILE = BASE_DIR / "draft.json"'''

content = content.replace(old_settings, new_settings)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added DRAFT_FILE constant')