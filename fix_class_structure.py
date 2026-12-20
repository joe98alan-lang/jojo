with open('app.py', 'rb') as f:
    content = f.read()

# Normalize line endings
content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')

# Find class Studio
class_pos = content.find(b'class Studio')

# Find _write_ui_proof
write_pos = content.find(b'def _write_ui_proof')

# The class should end at the end of the file or before the next top-level definition
# We need to indent everything from _write_ui_proof to the end of the class methods
# Let's find where the class actually should end - look for the last method

# Strategy: Find all methods that should be in the class (indented with 4 spaces)
# The class starts at class_pos, and we need to ensure all methods are indented

# Let's check the structure by looking at lines after _write_ui_proof
lines = content.split(b'\n')

# Find the line numbers
write_line = -1
for i, line in enumerate(lines):
    if b'def _write_ui_proof' in line:
        write_line = i
        break

print(f'_write_ui_proof at line {write_line}')

# Check lines after write_line - they should all be indented
# Find where the class methods end (next non-indented line that's not empty)
class_end = -1
for i in range(write_line + 1, len(lines)):
    line = lines[i]
    if line.strip() and not line.startswith(b'    ') and not line.startswith(b'\t'):
        class_end = i
        print(f'Class ends at line {i}: {line[:80]!r}')
        break

# Now we need to indent all lines from write_line to class_end-1 with 4 spaces
# But first, check if _write_ui_proof is already at module level (0 indent)
write_line_content = lines[write_line]
print(f'_write_ui_proof indent: {len(write_line_content) - len(write_line_content.lstrip())}')

# Check a few lines after
for i in range(write_line, min(write_line + 20, len(lines))):
    line = lines[i]
    if line.strip():
        indent = len(line) - len(line.lstrip())
        print(f'Line {i}: indent={indent} {line[:80]!r}')