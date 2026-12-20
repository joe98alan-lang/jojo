with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the indentation for the inserted methods (lines 1168-1338)
# They should be at class level (8 spaces) with bodies at 12 spaces
# Fix all lines from 1168 to 1338

for i in range(1167, 1339):  # 0-indexed
    line = lines[i]
    if not line.strip():
        # Empty line - should have 0 indent
        lines[i] = '\n'
    elif line.startswith('        def ') or line.startswith('        @'):
        # Method definition - should be 8 spaces
        if line.startswith('    ') and not line.startswith('        '):
            lines[i] = '        ' + line.lstrip()
    elif line.strip().startswith('"""') or line.strip().startswith('"""'):
        # Docstring - should be 12 spaces
        if line.startswith('        ') and not line.startswith('            '):
            lines[i] = '            ' + line.lstrip()
    elif line.strip() and not line.startswith('        ') and not line.startswith('            '):
        # Method body - should be 12 spaces
        if line.startswith('    ') and not line.startswith('        '):
            lines[i] = '        ' + line.lstrip()
        elif line.startswith('        ') and not line.startswith('            '):
            lines[i] = '            ' + line.lstrip()

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation for inserted methods')