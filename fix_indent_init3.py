with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix indentation for try block (lines 777-793 should have 12 spaces)
# Current: 8 spaces, need 12 (add 4)
for i in range(776, 794):  # lines 777-794 (0-indexed)
    line = lines[i]
    if line.strip() and line.startswith('        ') and not line.startswith('            '):
        lines[i] = '    ' + line

# Line 795 (index 794) has 12 spaces - good
# Line 796 (index 795) has 12 spaces - good
# Line 797 (index 796) "except" should have 8 spaces
if lines[796].strip().startswith('except'):
    if lines[796].startswith('            '):
        lines[796] = '        ' + lines[796][12:]

# Lines 798-800 should have 12 spaces
for i in range(797, 800):
    line = lines[i]
    if line.strip() and line.startswith('        ') and not line.startswith('            '):
        lines[i] = '    ' + line

# Also need to check the outer except block
# Find the outer except (after the inner try-except)
for i in range(800, 820):
    if lines[i].strip().startswith('except'):
        if lines[i].startswith('            '):
            lines[i] = '        ' + lines[i][12:]
        # Next lines should be 12 spaces
        for j in range(i+1, min(i+10, len(lines))):
            if lines[j].strip() and lines[j].startswith('        ') and not lines[j].startswith('            '):
                lines[j] = '    ' + lines[j]
            elif lines[j].strip() and not lines[j].startswith('        '):
                break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation properly')