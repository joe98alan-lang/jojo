with open('app.py', 'rb') as f:
    content = f.read()

# Normalize line endings
content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')

lines = content.split(b'\n')

# Find _write_ui_proof
write_line = -1
for i, line in enumerate(lines):
    if b'def _write_ui_proof' in line:
        write_line = i
        break

# Find class end (if __name__ == "__main__":)
class_end = -1
for i in range(write_line + 1, len(lines)):
    line = lines[i]
    if line.strip() and not line.startswith(b'    ') and not line.startswith(b'\t'):
        class_end = i
        break

print(f'Fixing lines {write_line} to {class_end-1}')

# Indent ALL lines from write_line to class_end-1 with 4 spaces
# (since they're currently at module level but should be inside the class)
for i in range(write_line, class_end):
    line = lines[i]
    if line.strip():  # Only indent non-empty lines
        lines[i] = b'    ' + line

# Join back
new_content = b'\n'.join(lines)

with open('app.py', 'wb') as f:
    f.write(new_content)

print('Fixed class method indentation (entire blocks)')