with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix line 814 (index 813): outer pass should be 12 spaces
if lines[813].startswith('                ') and not lines[813].startswith('            '):
    lines[813] = '            ' + lines[813][16:]

# Fix line 816 (index 815): comment should be 8 spaces
if lines[815].startswith('            ') and not lines[815].startswith('        '):
    lines[815] = '        ' + lines[815][12:]

# Fix line 817 (index 816): code should be 8 spaces
if lines[816].startswith('            ') and not lines[816].startswith('        '):
    lines[816] = '        ' + lines[816][12:]

# Fix lines 818+ (index 817+): should be 8 spaces
for i in range(817, min(850, len(lines))):
    line = lines[i]
    if line.strip() == '':
        continue
    if line.startswith('            ') and not line.startswith('        '):
        lines[i] = '        ' + line[12:]
    elif line.startswith('                ') and not line.startswith('            '):
        lines[i] = '            ' + line[16:]
    elif line.strip().startswith('def ') and i > 816:
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed footer indentation')