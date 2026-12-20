with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the duplicate hover_color on line 883
for i, line in enumerate(lines):
    if i == 782 and line.count('hover_color') > 1:
        # Replace the line with correct version
        lines[i] = '                      fg_color=JOJO_ACCENT, hover_color="#E55A2B", border_width=1,\n'
        print(f'Fixed line {i+1}')
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')