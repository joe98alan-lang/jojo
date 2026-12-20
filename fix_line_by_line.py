with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Line 814 (index 813): outer pass should be 12 spaces
if lines[813].startswith('                ') and not lines[813].startswith('            '):
    lines[813] = '            ' + lines[813][16:]

# Line 816 (index 815): comment should be 8 spaces
if lines[815].startswith('            ') and not lines[815].startswith('        '):
    lines[815] = '        ' + lines[815][12:]

# Line 817 (index 816): code should be 8 spaces
if lines[816].startswith('            ') and not lines[816].startswith('        '):
    lines[816] = '        ' + lines[816][12:]

# Lines 818-822 (indices 817-821): should be 8 spaces
for i in range(817, 822):
    line = lines[i]
    if line.strip() == '':
        continue
    if line.startswith('            ') and not line.startswith('        '):
        lines[i] = '        ' + line[12:]
    elif line.startswith('                ') and not line.startswith('            '):
        lines[i] = '            ' + line[16:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed specific lines')