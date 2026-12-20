with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix all lines from 1167 to 1400 (the inserted methods section)
# Empty lines should have 0 indent
# Method definitions: 8 spaces
# Docstrings: 12 spaces
# Method bodies: 12 spaces
# Nested blocks: 16, 20, 24, etc.

for i in range(1167, 1400):
    line = lines[i]
    stripped = line.strip()
    
    if not stripped:
        # Empty line - should have 0 indent
        lines[i] = '\n'
    elif stripped.startswith('def ') or stripped.startswith('@'):
        # Method definition - 8 spaces
        if not line.startswith('        '):
            lines[i] = '        ' + stripped + '\n'
    elif stripped.startswith('"""') or stripped.startswith("'''"):
        # Docstring - 12 spaces
        if not line.startswith('            '):
            lines[i] = '            ' + stripped + '\n'
    elif stripped.startswith('if ') or stripped.startswith('elif ') or stripped.startswith('else:') or stripped.startswith('for ') or stripped.startswith('while ') or stripped.startswith('try:') or stripped.startswith('except ') or stripped.startswith('with ') or stripped.startswith('return ') or stripped.startswith('raise '):
        # Control flow - 12 spaces
        if not line.startswith('            '):
            lines[i] = '            ' + stripped + '\n'
    elif stripped.startswith('    ') and not stripped.startswith('        '):
        # Continuation lines or assignments - 12 spaces
        lines[i] = '            ' + stripped + '\n'
    elif stripped:
        # Other statements - 12 spaces
        if line.startswith('        ') and not line.startswith('            '):
            lines[i] = '            ' + stripped + '\n'

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation')