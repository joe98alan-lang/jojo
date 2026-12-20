with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add hover effects to template cards
old_template_loop = '''        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:
            card = ctk.CTkFrame(template_row, fg_color="#1E1E22",
                                corner_radius=10, border_width=1,
                                border_color="#34343A", width=180)
            card.pack(side="left", padx=4, pady=4, expand=True, fill="x")
            card.pack_propagate(False)

            # Color accent bar at top
            accent = ctk.CTkFrame(card, fg_color=t_color, height=4, corner_radius=0)
            accent.pack(fill="x", padx=0, pady=0)

            ctk.CTkLabel(card, text=t_niche, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=t_color).pack(anchor="w", padx=10, pady=(8, 2))
            ctk.CTkLabel(card, text=t_topic, font=ctk.CTkFont(size=11),
                         text_color="#F2F2F5", wraplength=150).pack(anchor="w", padx=10, pady=(0, 8))

            # Make card clickable
            card.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))
            for child in card.winfo_children():
                child.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))'''

new_template_loop = '''        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:
            card = ctk.CTkFrame(template_row, fg_color="#1E1E22",
                                corner_radius=10, border_width=2,
                                border_color="#34343A", width=180)
            card.pack(side="left", padx=4, pady=4, expand=True, fill="x")
            card.pack_propagate(False)

            # Color accent bar at top
            accent = ctk.CTkFrame(card, fg_color=t_color, height=4, corner_radius=0)
            accent.pack(fill="x", padx=0, pady=0)

            ctk.CTkLabel(card, text=t_niche, font=ctk.CTkFont(size=11, weight="bold"),
                         text_color=t_color).pack(anchor="w", padx=10, pady=(8, 2))
            ctk.CTkLabel(card, text=t_topic, font=ctk.CTkFont(size=11),
                         text_color="#F2F2F5", wraplength=150).pack(anchor="w", padx=10, pady=(0, 8))

            # Hover effect
            def _on_enter(e, c=card, tc=t_color):
                c.configure(border_color=tc, border_width=3)
            def _on_leave(e, c=card):
                c.configure(border_color="#34343A", border_width=2)
            card.bind("<Enter>", _on_enter)
            card.bind("<Leave>", _on_leave)
            for child in card.winfo_children():
                child.bind("<Enter>", _on_enter)
                child.bind("<Leave>", _on_leave)

            # Make card clickable
            card.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))
            for child in card.winfo_children():
                child.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))'''

content = content.replace(old_template_loop, new_template_loop)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added hover effects to template cards')