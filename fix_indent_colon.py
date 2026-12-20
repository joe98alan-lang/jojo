with open('app.py', 'rb') as f:
    content = f.read()

content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
lines = content.split(b'\n')

# Fix: after lines ending with ':', the next non-empty line should be indented +4
# But only if we're inside a class method (indent >= 8)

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
    
    # Detect end of class
    if in_class and current_indent == 0 and stripped:
        in_class = False
        in_method = False
        new_lines.append(line)
        continue
    
    if in_class:
        if stripped.startswith(b'def ') and current_indent == 4:
            in_method = True
            new_lines.append(line)
        elif in_method:
            if current_indent == 0:
                # Empty line
                new_lines.append(line)
                if i + 1 < len(lines) and len(lines[i+1]) - len(lines[i+1].lstrip()) == 4:
                    # Next line is another method def
                    in_method = False
            elif current_indent == 4:
                # This should be 8 (method body)
                new_lines.append(b'    ' + line)
            elif current_indent == 8:
                # Check if previous line ended with :
                if new_lines and new_lines[-1].rstrip().endswith(b':'):
                    # This line should be indented +4
                    new_lines.append(b'    ' + line)
                else:
                    new_lines.append(line)
            elif current_indent == 12:
                # Nested block
                if new_lines and new_lines[-1].rstrip().endswith(b':'):
                    new_lines.append(b'    ' + line)
                else:
                    new_lines.append(line)
            elif current_indent == 16:
                # Double nested
                if new_lines and new_lines[-1].rstrip().endswith(b':'):
                    new_lines.append(b'    ' + line)
                else:
                    new_lines.append(line)
            else:
                new_lines.append(line)
        else:
            new_lines.append(line)
    else:
        new_lines.append(line)

new_content = b'\n'.join(new_lines)

with open('app.py', 'wb') as f:
    f.write(new_content)

print('Fixed indentation with colon handling')