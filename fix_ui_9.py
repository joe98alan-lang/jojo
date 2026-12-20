with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Update trial demos button to use JOJO_ACCENT
for i, line in enumerate(lines):
    if 'ctk.CTkButton(hero, text=" Make my 3 free demos"' in line:
        # Update the next line which has fg_color
        if i + 1 < len(lines):
            lines[i + 1] = lines[i + 1].replace('fg_color="#26262B"', 'fg_color=JOJO_ACCENT')
        # Update border color
        if i + 2 < len(lines):
            lines[i + 2] = lines[i + 2].replace('border_color="#34343A"', f'border_color=JOJO_ACCENT')
        # Update hover color - need to add it if not present
        print(f'Fixed lines {i+1}-{i+3}')
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')