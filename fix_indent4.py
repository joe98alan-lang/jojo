with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix all lines from 1167 to 1400 properly
# Method def: 8 spaces
# Docstring: 12 spaces
# Method body statements: 12 spaces
# If/else/for/while/try/except/with blocks: 12 spaces for the statement, 16 for body
# Empty lines: 0 indent

for i in range(1167, 1400):
    line = lines[i]
    stripped = line.strip()
    
    if not stripped:
        lines[i] = '\n'
        continue
    
    # Calculate expected indent
    if stripped.startswith('def ') or stripped.startswith('@'):
        expected_indent = 8
    elif stripped.startswith('"""') or stripped.startswith("'''"):
        expected_indent = 12
    elif stripped.startswith('if ') or stripped.startswith('elif ') or stripped.startswith('else:') or stripped.startswith('elif '):
        expected_indent = 12
    elif stripped.startswith('for ') or stripped.startswith('while ') or stripped.startswith('try:') or stripped.startswith('except ') or stripped.startswith('except:') or stripped.startswith('with '):
        expected_indent = 12
    elif stripped.startswith('else:') or stripped.startswith('except'):
        expected_indent = 12
    elif stripped.startswith('return ') or stripped.startswith('raise ') or stripped.startswith('break') or stripped.startswith('continue') or stripped.startswith('pass'):
        expected_indent = 12
    elif stripped.startswith('with '):
        expected_indent = 12
    elif stripped and not stripped.startswith(' ') and not stripped.startswith('\t'):
        # Top-level statement in method
        expected_indent = 12
    else:
        expected_indent = 12
    
    current_indent = len(line) - len(line.lstrip())
    if current_indent != expected_indent:
        # Don't change empty lines
        if stripped:
            lines[i] = ' ' * expected_indent + stripped + '\n'
    
    # Special handling for nested blocks
    # After if/elif/else/for/while/try/except/with, next line should be +4
    if i > 0:
        prev_stripped = lines[i-1].strip()
        if prev_stripped.endswith(':') and stripped and not stripped.startswith('#'):
            # This line should be indented 4 more than previous
            expected_indent = 16
            if current_indent != expected_indent:
                if stripped:
                    lines[i] = ' ' * expected_indent + stripped + '\n'

# Fix empty lines to have 0 indent
for i in range(1167, 1400):
    if not lines[i].strip():
        lines[i] = '\n'

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation')