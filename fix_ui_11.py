with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix trial demos button - find and replace the specific lines
for i, line in enumerate(lines):
    if 'Make my 3 free demos' in line:
        # Line i+1 has fg_color
        if i + 1 < len(lines):
            lines[i + 1] = lines[i + 1].replace('fg_color="#26262B"', 'fg_color=JOJO_ACCENT')
        # Line i+2 has border_color
        if i + 2 < len(lines):
            lines[i + 2] = lines[i + 2].replace('border_color="#34343A"', 'border_color=JOJO_ACCENT')
        # Add hover_color to line i+1
        if i + 1 < len(lines) and 'hover_color' not in lines[i + 1]:
            lines[i + 1] = lines[i + 1].rstrip().replace(',', ', hover_color="#E55A2B",')
        print(f'Fixed lines around {i+1}')
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')