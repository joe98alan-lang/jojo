with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix indentation after try: at line 776
# Lines 777-810 should be indented by 4 more spaces (8 total instead of 4)
for i in range(776, 810):
    if lines[i].strip() and not lines[i].startswith('        '):
        if lines[i].startswith('    '):
            lines[i] = '    ' + lines[i]

# Also need to check the except block
for i in range(776, 810):
    if lines[i].strip() == 'except Exception as e:' or lines[i].strip() == 'except Exception:':
        # Next lines should be indented
        pass

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed indentation')