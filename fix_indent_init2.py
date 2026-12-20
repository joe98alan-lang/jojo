with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix indentation for try block (lines 777-795 should have 8 spaces)
# Line 776 is "        try:" (8 spaces)
# Lines 777-794 should be 12 spaces (8 for method + 4 for try)
# Line 795 should be 12 spaces (inside try)

for i in range(776, 795):  # lines 777-795 (0-indexed 776-794)
    line = lines[i]
    if line.strip():  # not empty
        if not line.startswith('        '):  # doesn't have 8 spaces
            if line.startswith('    '):  # has 4 spaces
                lines[i] = '        ' + line[4:]  # add 4 more

# Line 795 (0-indexed) is the _build_create_v2 call - should be 12 spaces
if lines[794].strip():
    if lines[794].startswith('            '):  # 12 spaces - good
        pass
    elif lines[794].startswith('        '):  # 8 spaces - need 4 more
        lines[794] = '    ' + lines[794]

# Also fix the except block
# Find except line
for i in range(795, 810):
    if lines[i].strip().startswith('except'):
        # except line should be 8 spaces
        if lines[i].startswith('    '):
            lines[i] = '        ' + lines[i][4:]
        # next lines should be 12 spaces
        for j in range(i+1, min(i+10, len(lines))):
            if lines[j].strip() and not lines[j].startswith('        '):
                if lines[j].startswith('    '):
                    lines[j] = '        ' + lines[j][4:]
            elif lines[j].strip().startswith('self._page_source'):
                # This is after the try-except, should be 8 spaces
                break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation properly')