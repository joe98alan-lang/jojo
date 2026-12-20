with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix remaining transparent color issues
for i, line in enumerate(lines):
    if 'CTkScrollableFrame' in line and 'fg_color="transparent"' in line:
        lines[i] = line.replace('fg_color="transparent"', 'fg_color=BG_APP')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed remaining transparent color issues")