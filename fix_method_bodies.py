with open('app.py', 'rb') as f:
    content = f.read()

content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
lines = content.split(b'\n')

# Fix: class method bodies should have 8 spaces, not 4
# Track context: when we see "def " at indent 4, next lines should be indent 8
# until we see another "def " at indent 4 or "class " at indent 0

new_lines = []
in_class = False
in_method = False

for i, line in enumerate(lines):
    stripped = line.lstrip()
    current_indent = len(line) - len(stripped)
    
    # Detect class
    if stripped.startswith(b'class '):
        in_class = True
        in_method = False
        new_lines.append(line)
        continue
    
    # Detect end of class (module level def or class)
    if in_class and current_indent == 0 and stripped:
        in_class = False
        in_method = False
        new_lines.append(line)
        continue
    
    if in_class:
        if stripped.startswith(b'def '):
            if current_indent == 4:
                # Method definition - correct
                in_method = True
                new_lines.append(line)
            elif current_indent == 8:
                # This is a nested function inside a method
                new_lines.append(line)
            else:
                new_lines.append(line)
        elif in_method:
            # Inside a method body
            if current_indent == 4:
                # Should be 8 - fix it
                new_lines.append(b'    ' + line)
            elif current_indent == 8:
                # Correct
                new_lines.append(line)
            elif current_indent == 12:
                # Nested block inside method - should be 12 (8+4)
                new_lines.append(line)
            elif current_indent == 0:
                # Empty line or end of class
                in_method = False
                new_lines.append(line)
            else:
                new_lines.append(line)
        else:
            # Class attribute or decorator
            new_lines.append(line)
    else:
        # Module level
        new_lines.append(line)

new_content = b'\n'.join(new_lines)

with open('app.py', 'wb') as f:
    f.write(new_content)

print('Fixed class method body indentation')