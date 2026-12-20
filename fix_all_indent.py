with open('app.py', 'rb') as f:
    content = f.read()

content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
lines = content.split(b'\n')

# The issue: all class methods have 8 extra spaces (12 instead of 4 for def, 16 instead of 8 for body)
# Module-level functions have correct indentation (0 for def, 4 for body)
# Nested functions inside class methods should have 8 for def, 12 for body (currently 16/20)

# Strategy: Process line by line, tracking context
# Module level: base_indent = 0
# Inside class: base_indent = 4
# Inside class method: base_indent = 8
# Inside nested function in class method: base_indent = 12
# Inside nested function in nested function: base_indent = 16

new_lines = []
indent_stack = [0]  # Stack of base indents
in_class = False

for i, line in enumerate(lines):
    stripped = line.lstrip()
    current_indent = len(line) - len(stripped)
    
    # Detect class definition
    if stripped.startswith(b'class Studio'):
        in_class = True
        indent_stack = [0, 4]  # module=0, class=4
        new_lines.append(line)  # class definition at module level
        continue
    
    # Detect module-level function (after class ends)
    if in_class and stripped.startswith(b'def ') and current_indent == 0:
        # Class ended, back to module level
        in_class = False
        indent_stack = [0]
    
    if not stripped:
        new_lines.append(b'')
        continue
    
    # Determine expected indent based on context
    if in_class:
        if current_indent >= 12:
            # This is a class method body or nested - reduce by 8
            new_line = line[8:]
            new_lines.append(new_line)
        elif current_indent == 8:
            # This is a class method definition - reduce by 4
            new_line = line[4:]
            new_lines.append(new_line)
        elif current_indent == 4:
            # This is a class attribute or method definition at class level
            new_lines.append(line)
        else:
            new_lines.append(line)
    else:
        # Module level - keep as is
        new_lines.append(line)

# Join and write
new_content = b'\n'.join(new_lines)

with open('app.py', 'wb') as f:
    f.write(new_content)

print('Fixed indentation')