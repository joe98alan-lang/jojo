with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the unterminated string on line 768
for i, line in enumerate(lines):
    if i == 767 and 'border_color=JOJO_ACCENT")' in line:
        lines[i] = line.replace('border_color=JOJO_ACCENT")', 'border_color=JOJO_ACCENT)')
        print(f'Fixed line {i+1}')
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')