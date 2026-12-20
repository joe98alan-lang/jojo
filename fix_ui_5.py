with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add template cards after hero section, before upload section
old_hero_end = '''        ctk.CTkButton(hero, text=" Make my 3 free demos",
                      fg_color="#26262B", border_width=1,
                      border_color="#34343A",
                      text_color="#F2F2F5",
                      text_color_disabled="#8A8A93",
                       command=self.trial_demos).pack(side="right")
        # All controls below stay visible always (no collapse): every
        # show/hide mechanism smeared ghost duplicates across
        # customtkinter frames. Static layout = zero flicker.
        # (The old _advanced_visible toggle + _toggle_advanced were removed:
        # nothing bound them and _apply hardcodes visible by design.)
        # Uploads stay visible always: burying them under Advanced hid the
        # money path (baby-users thought auto-upload was deleted).
        # Opaque (not transparent): moving rows must repaint their own
        # background or vacated pixels smear as ghost duplicates.
        uprow = ctk.CTkFrame(f, fg_color="#141417")'''

new_hero_end = '''        ctk.CTkButton(hero, text=" Make my 3 free demos",
                      fg_color="#26262B", border_width=1,
                      border_color="#34343A",
                      text_color="#F2F2F5",
                      text_color_disabled="#8A8A93",
                       command=self.trial_demos).pack(side="right")
        
        # Template gallery: quick-start cards for common video types
        templates = ctk.CTkFrame(f, fg_color="#141417")
        templates.pack(fill="x", padx=10, pady=(0, 2))
        ctk.CTkLabel(templates, text="Quick start templates",
                     font=ctk.CTkFont(size=12, weight="bold"),
                     text_color="#9A9AA6").pack(anchor="w", padx=4, pady=(4, 8))
        
        template_row = ctk.CTkFrame(templates, fg_color="transparent")
        template_row.pack(fill="x", padx=4)
        
        def _apply_template(niche: str, topic: str, voice_hint: str = ""):
            self.niche.set(niche)
            self.topic.delete(0, "end")
            self.topic.insert(0, topic)
            self._sync_topic_hint()
            if voice_hint:
                # Try to match voice in dropdown
                for v in self.voice_box._values:
                    if voice_hint.lower() in v.lower():
                        self.voice_label.set(v)
                        break
            self._toast(f"Template applied: {niche} → {topic[:30]}...", "success")
        
        TEMPLATES = [
            ("Finance", "AI Agency Blueprint 2026", "Finance", JOJO_ACCENT),
            ("Tech", "Best AI Tools 2026", "Tech", "#0A84FF"),
            ("Motivation", "Morning Routine for Success", "Motivation", "#22C55E"),
            ("Business", "Small Business Ideas 2026", "Business", "#F59E0B"),
            ("Auto", "Are Gumball Machines a Good Side Hustle?", "Auto", "#EF4444"),
        ]
        
        for t_niche, t_topic, t_color_name, t_color in TEMPLATES:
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
                child.bind("<Button-1>", lambda e, n=t_niche, tp=t_topic: _apply_template(n, tp))
        
        # All controls below stay visible always (no collapse): every
        # show/hide mechanism smeared ghost duplicates across
        # customtkinter frames. Static layout = zero flicker.
        # (The old _advanced_visible toggle + _toggle_advanced were removed:
        # nothing bound them and _apply hardcodes visible by design.)
        # Uploads stay visible always: burying them under Advanced hid the
        # money path (baby-users thought auto-upload was deleted).
        # Opaque (not transparent): moving rows must repaint their own
        # background or vacated pixels smear as ghost duplicates.
        uprow = ctk.CTkFrame(f, fg_color="#141417")'''

content = content.replace(old_hero_end, new_hero_end)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added template gallery to Make page')