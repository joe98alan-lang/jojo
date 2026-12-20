with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix Crew v2 activity_frame ScrollableFrame
for i, line in enumerate(lines):
    if 'self.activity_frame = ctk.CTkScrollableFrame(act_card, fg_color=BG_APP, height=200)' in line:
        lines[i] = line.replace(
            'ctk.CTkScrollableFrame(act_card, fg_color=BG_APP, height=200)',
            'ctk.CTkScrollableFrame(act_card, fg_color=BG_APP, scrollbar_fg_color=BG_APP, scrollbar_button_color=BORDER_STRONG, scrollbar_button_hover_color=TEXT_PLACEHOLDER, height=200)'
        )
        print(f'Fixed line {i+1}: {lines[i].strip()}')

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed Crew v2 activity_frame scrollbar colors")