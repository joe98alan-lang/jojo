with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# STEP 1: Template cards - fix height and remove expand/stretch
old_step1 = '''        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:
            card = ctk.CTkFrame(template_row, fg_color="#1E1E22",
                                corner_radius=10, border_width=2,
                                border_color="#34343A", width=180)
            card.pack(side="left", padx=4, pady=4, expand=True, fill="x")
            card.pack_propagate(False)'''

new_step1 = '''        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:
            card = ctk.CTkFrame(template_row, fg_color="#1E1E22",
                                corner_radius=10, border_width=2,
                                border_color="#34343A", width=180, height=90)
            card.pack(side="left", padx=4, pady=(4, 8))
            card.pack_propagate(False)'''

content = content.replace(old_step1, new_step1)

# STEP 2: Card text alignment - wraplength 170, padx 12, anchor w, justify left
old_step2 = '''            ctk.CTkLabel(card, text=t_topic, font=ctk.CTkFont(size=11),
                         text_color="#F2F2F5", wraplength=150).pack(anchor="w", padx=10, pady=(0, 8))'''

new_step2 = '''            ctk.CTkLabel(card, text=t_topic, font=ctk.CTkFont(size=11),
                         text_color="#F2F2F5", wraplength=170, anchor="w", justify="left").pack(anchor="w", padx=12, pady=(0, 8))'''

content = content.replace(old_step2, new_step2)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('Steps 1-2 done')