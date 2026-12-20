with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Insert template gallery after line 886 (trial_demos button) and before line 887 (comment)
# Find the exact insertion point
insert_idx = -1
for i, line in enumerate(lines):
    if 'command=self.trial_demos).pack(side="right")' in line:
        insert_idx = i + 1
        break

if insert_idx > 0:
    template_code = [
        '\n',
        '        # Template gallery: quick-start cards for common video types\n',
        '        templates = ctk.CTkFrame(f, fg_color="#141417")\n',
        '        templates.pack(fill="x", padx=10, pady=(0, 2))\n',
        '        ctk.CTkLabel(templates, text="Quick start templates",\n',
        '                     font=ctk.CTkFont(size=12, weight="bold"),\n',
        '                     text_color="#9A9AA6").pack(anchor="w", padx=4, pady=(4, 8))\n',
        '\n',
        '        template_row = ctk.CTkFrame(templates, fg_color="transparent")\n',
        '        template_row.pack(fill="x", padx=4)\n',
        '\n',
        '        def _apply_template(niche: str, topic: str, voice_hint: str = ""):\n',
        '            self.niche.set(niche)\n',
        '            self.topic.delete(0, "end")\n',
        '            self.topic.insert(0, topic)\n',
        '            self._sync_topic_hint()\n',
        '            if voice_hint:\n',
        '                for v in self.voice_box._values:\n',
        '                    if voice_hint.lower() in v.lower():\n',
        '                        self.voice_label.set(v)\n',
        '                        break\n',
        '            self._toast(f"Template applied: {niche} -> {topic[:30]}...", "success")\n',
        '\n',
        '        TEMPLATES = [\n',
        '            ("Finance", "AI Agency Blueprint 2026", "Finance", JOJO_ACCENT),\n',
        '            ("Tech", "Best AI Tools 2026", "Tech", "#0A84FF"),\n',
        '            ("Motivation", "Morning Routine for Success", "Motivation", "#22C55E"),\n',
        '            ("Business", "Small Business Ideas 2026", "Business", "#F59E0B"),\n',
        '            ("Auto", "Are Gumball Machines a Good Side Hustle?", "Auto", "#EF4444"),\n',
        '        ]\n',
        '\n',
        '        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:\n',
        '            card = ctk.CTkFrame(template_row, fg_color="#1E1E22",\n',
        '                                corner_radius=10, border_width=1,\n',
        '                                border_color="#34343A", width=180)\n',
        '            card.pack(side="left", padx=4, pady=4, expand=True, fill="x")\n',
        '            card.pack_propagate(False)\n',
        '\n',
        '            # Color accent bar at top\n',
        '            accent = ctk.CTkFrame(card, fg_color=t_color, height=4, corner_radius=0)\n',
        '            accent.pack(fill="x", padx=0, pady=0)\n',
        '\n',
        '            ctk.CTkLabel(card, text=t_niche, font=ctk.CTkFont(size=11, weight="bold"),\n',
        '                         text_color=t_color).pack(anchor="w", padx=10, pady=(8, 2))\n',
        '            ctk.CTkLabel(card, text=t_topic, font=ctk.CTkFont(size=11),\n',
        '                         text_color="#F2F2F5", wraplength=150).pack(anchor="w", padx=10, pady=(0, 8))\n',
        '\n',
        '            # Make card clickable\n',
        '            card.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))\n',
        '            for child in card.winfo_children():\n',
        '                child.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))\n',
        '\n',
    ]
    
    new_lines = lines[:insert_idx] + template_code + lines[insert_idx:]
    
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print(f'Inserted template gallery at line {insert_idx + 1}')
else:
    print('Could not find insertion point')