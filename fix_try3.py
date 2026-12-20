with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Line 809 (index 808): "            try:" - 12 spaces, good
# Line 810 (index 809): "            self.after(4000, self._write_ui_proof)" - needs 16 spaces (12 + 4)
if lines[809].startswith('            ') and not lines[809].startswith('                '):
    lines[809] = '    ' + lines[809]

# Line 811 (index 810): "        except Exception:  # noqa: BLE001" - should be 8 spaces
if lines[810].startswith('            ') and not lines[810].startswith('        '):
    lines[810] = '        ' + lines[810][8:]

# Line 812 (index 811): "            pass" - should be 12 spaces
if lines[811].startswith('            ') and not lines[811].startswith('                '):
    lines[811] = '    ' + lines[811]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed try block indentation')