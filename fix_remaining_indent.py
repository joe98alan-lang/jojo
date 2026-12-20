with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# After the outer except block (ends at line 814), 
# lines 815+ should be at method level (8 spaces)
# Currently they're at 12 spaces (inside outer except)

# Find where outer except block ends
# Line 813: "        except Exception:  # noqa: BLE001" (8 spaces) - outer except
# Line 814: "                pass" (16 spaces - should be 12)
# Line 815: empty
# Line 816: "            # ---------- footer..." (12 spaces - should be 8)
# Lines 817+: all at 12 spaces, should be 8

# Fix line 814 (index 813): pass should be 12 spaces
if lines[813].startswith('                ') and not lines[813].startswith('            '):
    lines[813] = '            ' + lines[813][16:]

# Lines 815+ (index 814+) should be 8 spaces
for i in range(814, min(850, len(lines))):
    line = lines[i]
    if line.strip() == '':
        continue
    if line.startswith('            ') and not line.startswith('        '):
        # 12 spaces -> 8 spaces
        lines[i] = '        ' + line[12:]
    elif line.startswith('                ') and not line.startswith('            '):
        # 16 spaces -> 12 spaces (for nested blocks)
        lines[i] = '            ' + line[16:]
    elif line.strip().startswith('def ') and i > 814:
        # New method definition - stop
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed remaining indentation')