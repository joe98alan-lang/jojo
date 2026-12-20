with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix line 1217-1218
lines[1216] = "                self.batch.insert('1.0', '\\n'.join(selected))\n"
del lines[1217]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed string literal 1')