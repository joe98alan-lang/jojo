with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix Growth v2 ScrollableFrame scrollbar colors
for i, line in enumerate(lines):
    if 'self.rising_topics_frame = ctk.CTkScrollableFrame(rising_card, fg_color=BG_CARD, height=200)' in line:
        lines[i] = line.replace(
            'ctk.CTkScrollableFrame(rising_card, fg_color=BG_CARD, height=200)',
            'ctk.CTkScrollableFrame(rising_card, fg_color=BG_CARD, scrollbar_fg_color=BG_CARD, scrollbar_button_color=BORDER_STRONG, scrollbar_button_hover_color=TEXT_PLACEHOLDER, height=200)'
        )
        print(f'Fixed line {i+1}: {lines[i].strip()}')

    if 'self.winners_frame = ctk.CTkScrollableFrame(winners_card, fg_color=BG_CARD, height=200)' in line:
        lines[i] = line.replace(
            'ctk.CTkScrollableFrame(winners_card, fg_color=BG_CARD, height=200)',
            'ctk.CTkScrollableFrame(winners_card, fg_color=BG_CARD, scrollbar_fg_color=BG_CARD, scrollbar_button_color=BORDER_STRONG, scrollbar_button_hover_color=TEXT_PLACEHOLDER, height=200)'
        )
        print(f'Fixed line {i+1}: {lines[i].strip()}')

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed Growth v2 scrollbar colors")