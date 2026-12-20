with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find _write_ui_proof and insert methods before it
pos = content.find('def _write_ui_proof')
if pos >= 0:
    methods_code = '''

    def _apply_chip(self, topic, niche):
        """Apply a chip selection to the form."""
        self.topic.delete(0, "end")
        self.topic.insert(0, topic)
        self.niche.set(niche)
        self._update_run_state()
        self._toast("Applied: {} ({})".format(topic, niche), "info")

    def _confirm_clear_batch(self):
        """Confirm clearing the batch queue."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Clear All", "Remove all topics from the batch queue?"):
            self.batch.delete("1.0", "end")
            self._fill_topic_cards([])
            self._toast("Batch cleared", "info")

    def connect_instagram(self):
        """Connect Instagram account."""
        self._toast("Instagram connection not implemented yet", "info")

    def _confirm_disconnect_yt(self):
        """Confirm YouTube disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect YouTube", "Disconnect your YouTube account?"):
            self.yt_badge.configure(text="Not connected", style="err")
            self.yt_channel_label.configure(text="Connect to see channel")
            self._toast("YouTube disconnected", "info")

    def _confirm_disconnect_ig(self):
        """Confirm Instagram disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect Instagram", "Disconnect your Instagram account?"):
            self.ig_badge.configure(text="Not connected", style="err")
            self._toast("Instagram disconnected", "info")

    def _add_to_batch(self):
        """Add selected topics to the batch queue."""
        try:
            selected = []
            for widget in self._topic_cards_frame.winfo_children():
                if hasattr(widget, 'selected') and widget.selected:
                    for child in widget.winfo_children():
                        if isinstance(child, ctk.CTkLabel):
                            topic_text = child.cget('text')
                            if topic_text.strip():
                                selected.append(topic_text.strip())
                                break
            if selected:
                self.batch.delete('1.0', 'end')
                self.batch.insert('1.0', '\n'.join(selected))
                self._toast('Added {} topics to batch'.format(len(selected)), 'success')
            else:
                self._toast('No topics selected', 'warning')
        except Exception as e:
            self._toast('Add to batch failed: {}'.format(e), 'error')

    def _create_from_batch(self):
        """Create videos from the current batch queue."""
        try:
            batch_text = self.batch.get("1.0", "end-1c").strip()
            if not batch_text:
                self._toast("Batch is empty", "warning")
                return
            topics = [t.strip() for t in batch_text.split('\n') if t.strip()]
            if topics:
                self.topic.delete(0, "end")
                self.topic.insert(0, topics[0])
                self._show_page("Make")
                self._toast("Starting creation of {} videos".format(len(topics)), "info")
                self.run_pipeline()
            else:
                self._toast("No valid topics in batch", "warning")
        except Exception as e:
            self._toast("Create from batch failed: {}".format(e), "error")

    def _settings_show(self, name):
        """Switch to the named settings sub-page."""
        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content, fg_color=BG_APP, scrollbar_fg_color=BG_APP, scrollbar_button_color=BORDER)
            self._settings_frames[name] = frame
            builder = getattr(self, "_settings_build_{}".format(name), None)
            if builder:
                try:
                    builder(self._settings_frames[name])
                except Exception as e:
                    import traceback
                    with open("run_error.txt", "a", encoding="utf-8") as f:
                        f.write("[{}] build failed: {}\\n{}\\n".format(name, e, traceback.format_exc()))
        for frame in self._settings_frames.values():
            frame.pack_forget()
        self._settings_frames[name].pack(fill="both", expand=True, padx=0, pady=0)
        for label, key in [("Accounts", "accounts"), ("Defaults", "defaults"),
                           ("AI", "ai"), ("Storage", "storage"),
                           ("License", "license"), ("About", "about")]:
            btn = self._settings_menu_buttons.get(key)
            if btn:
                if key == name:
                    btn.configure(fg_color="#2A1A12", text_color="#FF8A57")
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

    def _settings_build_accounts(self, f):
        yt_card = jcard(f)
        yt_card.pack(fill="x", padx=16, pady=(0, 12))
        yh = ctk.CTkFrame(yt_card, fg_color="transparent")
        yh.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(yh, "YouTube", "h3").pack(side="left")
        self.yt_badge = jbadge(yh, "Not connected", "err")
        self.yt_badge.pack(side="right")
        yt_ch = ctk.CTkFrame(yt_card, fg_color="transparent")
        yt_ch.pack(fill="x", padx=16, pady=(0, 12))
        jlabel(yt_ch, "YouTube", "h3").pack(side="left")
        self.yt_channel_label = jlabel(yt_ch, "Connect to see channel", "muted")
        self.yt_channel_label.pack(anchor="w")
        jbtn(yt_ch, "Re-authorize", "secondary", self.connect_youtube).pack(side="right", padx=8)
        jbtn(yt_ch, "Disconnect", "danger", lambda: self._confirm_disconnect_yt()).pack(side="right")
        ig_card = jcard(f)
        ig_card.pack(fill="x", padx=16, pady=(0, 12))
        ig_h = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_h.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(ig_h, "Instagram Reels (optional)", "h3").pack(side="left")
        self.ig_badge = jbadge(ig_h, "Not connected", "err")
        self.ig_badge.pack(side="right")
        ig_grid = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_grid.pack(fill="x", padx=16, pady=(0, 12))
        ig_grid.grid_columnconfigure(1, weight=1)
        jlabel(ig_grid, "IG User ID", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ig_user = jentry(ig_grid, placeholder="Paste your ID")
        self.ig_user.grid(row=0, column=1, sticky="ew", padx=8)
        jlabel(ig_grid, "Access Token", "muted").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ig_token = jentry(ig_grid, placeholder="Paste your token", show="*")
        self.ig_token.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        ig_btns = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_btns.pack(fill="x", padx=16, pady=(0, 12))
        jbtn(ig_btns, "Connect Instagram", "primary", self.connect_instagram).pack(side="right")
        jbtn(ig_btns, "Disconnect", "danger", lambda: self._confirm_disconnect_ig()).pack(side="right", padx=8)

    def _settings_build_defaults(self, f):
        jlabel(f, "Defaults (coming soon)", "muted").pack(pady=20)

    def _settings_build_ai(self, f):
        jlabel(f, "AI (coming soon)", "muted").pack(pady=20)

    def _settings_build_storage(self, f):
        jlabel(f, "Storage (coming soon)", "muted").pack(pady=20)

    def _settings_build_license(self, f):
        jlabel(f, "License (coming soon)", "muted").pack(pady=20)

    def _settings_build_about(self, f):
        jlabel(f, "About (coming soon)", "muted").pack(pady=20)

'''
    content = content[:pos] + methods_code + content[pos:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Added missing methods')
else:
    print('_write_ui_proof not found')