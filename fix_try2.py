with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix line 809-811 (0-indexed: 808-810)
# Line 809: "            try:"
# Line 810: "            self.after(4000, self._write_ui_proof)" - should be indented 4 more
# Line 811: "        except Exception:  # noqa: BLE001"

if lines[808].strip() == 'try:' and lines[809].startswith('            ') and not lines[809].startswith('                '):
    lines[809] = '    ' + lines[809]

# Line 811 (index 810) "except" should have 8 spaces
if lines[810].strip().startswith('except'):
    if lines[810].startswith('            '):
        lines[810] = '        ' + lines[810][12:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed second try block')