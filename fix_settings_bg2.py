with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix settings_content fg_color
old = 'self.settings_content = ctk.CTkFrame(main_row, fg_color="transparent")'
new_text = 'self.settings_content = ctk.CTkFrame(main_row, fg_color=BG_APP)'

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed settings_content bg color')
else:
    print('Pattern not found')
    import re
    matches = list(re.finditer(r'self\.settings_content\s*=', content))
    for m in matches:
        pos = m.start()
        line_start = content.rfind('\n', 0, pos) + 1
        line = content[line_start:content.find('\n', pos)]
        print('Found:', line.strip(), 'at', pos)