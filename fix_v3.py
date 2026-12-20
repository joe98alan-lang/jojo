with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue: the final return (line 2066) is at indent 12, should be at indent 16 (inside outer try)
# Let me fix the indentation of the return statement

# Find the return at indent 12 that should be at indent 16
for i, line in enumerate(lines):
    if i > 2060 and 'return {"winner": _top[0]' in line:
        print(f'Found at line {i+1}: indent={len(line) - len(line.lstrip())}')

# Fix it
new_lines = []
for i, line in enumerate(lines):
    if i == 2065:  # line 2066 (0-indexed)
        # Change indent from 12 to 16
        new_lines.append('            ' + line.lstrip())
    else:
        new_lines.append(line)

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed!')