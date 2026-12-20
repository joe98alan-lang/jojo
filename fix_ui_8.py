with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Update voice preview button to use JOJO_ACCENT
for i, line in enumerate(lines):
    if 'self.btn_preview_voice = ctk.CTkButton(yt, text=" Preview Voice", fg_color="#26262B"' in line:
        lines[i] = line.replace('fg_color="#26262B"', 'fg_color=JOJO_ACCENT')
        # Also update hover color
        if i + 1 < len(lines):
            next_line = lines[i + 1]
            if 'hover_color="#3A3A42"' in next_line:
                lines[i + 1] = next_line.replace('hover_color="#3A3A42"', 'hover_color="#E55A2B"')
        print(f'Fixed line {i+1}')
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)
print('Fixed!')