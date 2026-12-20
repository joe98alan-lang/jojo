with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update _fill_topic_cards to use evidence data and create rich cards with badges
old_fill_cards = '''    def _fill_topic_cards(self, topics):
        """Tappable topic buttons (max 6). Never raises."""
        try:
            for w in list(self._cards_frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            for t in (topics or [])[:6]:
                ctk.CTkButton(
                    self._cards_frame, text=f" {t[:60]}",
                    anchor="w", fg_color="#16283F", border_width=1,
                    border_color="#0A84FF",
                    text_color="#F2F2F5",
                    text_color_disabled="#8A8A93",
                    command=lambda _t=t: self._pick_topic_card(_t)).pack(
                        fill="x", pady=2)
        except Exception:  # noqa: BLE001
            pass'''

new_fill_cards = '''    def _fill_topic_cards(self, topics, evidence=None):
        """Tappable topic cards with demand badges (max 6). Never raises."""
        try:
            for w in list(self._cards_frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            
            # If evidence not provided, create simple cards
            if evidence is None:
                for t in (topics or [])[:6]:
                    ctk.CTkButton(
                        self._cards_frame, text=f" {t[:60]}",
                        anchor="w", fg_color="#16283F", border_width=1,
                        border_color="#0A84FF",
                        text_color="#F2F2F5",
                        text_color_disabled="#8A8A93",
                        command=lambda _t=t: self._pick_topic_card(_t)).pack(
                            fill="x", pady=2)
                return
            
            # Rich cards with evidence badges
            for topic, ev in (evidence or [])[:6]:
                card = ctk.CTkFrame(self._cards_frame, fg_color="#1E1E22",
                                    corner_radius=10, border_width=1,
                                    border_color="#34343A")
                card.pack(fill="x", pady=3, padx=2)
                
                # Main topic text
                ctk.CTkLabel(card, text=f"  {topic[:70]}",
                             font=ctk.CTkFont(size=12),
                             text_color="#F2F2F5", anchor="w").pack(
                                 fill="x", padx=12, pady=(8, 2))
                
                # Badge row
                badge_row = ctk.CTkFrame(card, fg_color="transparent")
                badge_row.pack(fill="x", padx=12, pady=(0, 8))
                
                # Demand score badge
                score = ev.get('score', 0)
                why = ev.get('why', 'unknown')
                if score >= 70:
                    score_color = "#34C759"
                elif score >= 40:
                    score_color = "#0A84FF"
                else:
                    score_color = "#FF3B30"
                
                ctk.CTkLabel(badge_row, text=f"Demand: {score}",
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=score_color).pack(side="left", padx=(0, 10))
                
                ctk.CTkLabel(badge_row, text=f"Via: {why}",
                             font=ctk.CTkFont(size=10),
                             text_color="#9A9AA6").pack(side="left", padx=(0, 10))
                
                # Platform badge
                platform = ev.get('platform', 'YT')
                plat_color = "#FF375F" if platform == "IG" else "#0A84FF"
                ctk.CTkLabel(badge_row, text=platform,
                             font=ctk.CTkFont(size=10, weight="bold"),
                             text_color=plat_color,
                             fg_color="#26262B", corner_radius=4,
                             padx=6, pady=2).pack(side="left", padx=(0, 10))
                
                # Make card clickable
                card.bind("<Button-1>", lambda e, t=topic: self._pick_topic_card(t))
                for child in card.winfo_children():
                    child.bind("<Button-1>", lambda e, t=topic: self._pick_topic_card(t))
                    for subchild in child.winfo_children():
                        subchild.bind("<Button-1>", lambda e, t=topic: self._pick_topic_card(t))
        except Exception:  # noqa: BLE001
            pass'''

content = content.replace(old_fill_cards, new_fill_cards)

# Also update _fill_batch to pass evidence
old_fill_batch = '''    def _fill_batch(self, topics):
        self._ensure_page("Ideas")
        self.batch.delete("1.0", "end")
        self.batch.insert("1.0", "\n".join(topics))
        self._fill_topic_cards(topics)
        self._show_page("Ideas")'''

new_fill_batch = '''    def _fill_batch(self, topics, evidence=None):
        self._ensure_page("Ideas")
        self.batch.delete("1.0", "end")
        self.batch.insert("1.0", "\n".join(topics))
        self._fill_topic_cards(topics, evidence)
        self._show_page("Ideas")'''

content = content.replace(old_fill_batch, new_fill_batch)

# Update _scout_work to pass evidence to _fill_batch
old_scout_work = '''            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n" +
                                "\n".join(lines) + "\n")
                self.after(0, lambda: self._fill_batch(topics))'''

new_scout_work = '''            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n" +
                                "\n".join(lines) + "\n")
                # Pass evidence for rich cards
                self.after(0, lambda: self._fill_batch(topics, items))'''

content = content.replace(old_scout_work, new_scout_work)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added topic metadata badges to Ideas page')