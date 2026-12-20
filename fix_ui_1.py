with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add JOJO_ACCENT color constant after NEON
old_neon = 'NEON = "#0A84FF"  # Glass OS: iOS blue signal on airy light'
new_neon = '''NEON = "#0A84FF"  # Glass OS: iOS blue signal on airy light
JOJO_ACCENT = "#FF6B35"  # Jojo orange - primary brand accent'''

content = content.replace(old_neon, new_neon)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added JOJO_ACCENT color constant')