with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Line 814 (index 813): outer pass should be 12 spaces (16 -> 12)
if lines[813].startswith('                '):  # 16 spaces
    lines[813] = '            ' + lines[813][16:]

# Line 816 (index 815): comment should be 8 spaces (12 -> 8)
if lines[815].startswith('            '):  # 12 spaces
    lines[815] = '        ' + lines[815][12:]

# Line 817 (index 816): code should be 8 spaces (12 -> 8)
if lines[816].startswith('            '):  # 12 spaces
    lines[816] = '        ' + lines[816][12:]

# Lines 818-822 (indices 817-821): should be 8 spaces
for i in range(817, 822):
    line = lines[i]
    if line.strip() == '':
        continue
    if line.startswith('            '):  # 12 spaces
        lines[i] = '        ' + line[12:]
    elif line.startswith('                '):  # 16 spaces
        lines[i] = '            ' + line[16:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed specific lines')