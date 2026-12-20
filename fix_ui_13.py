with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the duplicate hover_color on line 883
lines[882] = '                      fg_color=JOJO_ACCENT, hover_color="#E55A2B", border_width=1, border_color=JOJO_ACCENT,\n'

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')