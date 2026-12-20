with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix line 1231-1232
lines[1230] = "            topics = [t.strip() for t in batch_text.split('\\n') if t.strip()]\n"
del lines[1231]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed string literal 2')