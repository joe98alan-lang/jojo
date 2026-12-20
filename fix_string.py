with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix line 1217-1218 (0-indexed: 1216 and 1217)
# Line 1217: "                self.batch.insert('1.0', '\n"
# Line 1218: "'.join(selected))\n"
# Should be: "                self.batch.insert('1.0', '\\n'.join(selected))\n"

lines[1216] = "                self.batch.insert('1.0', '\\n'.join(selected))\n"
del lines[1217]  # Remove the broken line

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed string literal')