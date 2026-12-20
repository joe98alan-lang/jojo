with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find where _add_to_batch starts
insert_pos = -1
for i, line in enumerate(lines):
    if 'def _add_to_batch(self):' in line:
        insert_pos = i
        break

if insert_pos == -1:
    print("ERROR: _add_to_batch not found")
else:
    print(f"Inserting at line {insert_pos+1}")

    new_methods = [
        '',
        '    def _settings_show(self, name):',
        '    """Switch to the named settings sub-page."""',
        '    # Create frame if not exists',
        '    if name not in self._settings_frames:',
        '        frame = ctk.CTkScrollableFrame(self.settings_content, fg_color="transparent")',
        '        self._settings_frames[name] = frame',
        '        builder = getattr(self, f"_settings_build_{name}", None)',
        '        if builder:',
        '            try:',
        '                builder(self._settings_frames[name])',
        '            except Exception as e:',
        '                import traceback',
        '                with open("run_error.txt", "a", encoding="utf-8") as f:',
        '                    f.write(f"[{name}] build failed: {e}\\n{traceback.format_exc()}\\n")',
        '        # Hide all, show target',
        '        for frame in self._settings_frames.values():',
        '            frame.pack_forget()',
        '        self._settings_frames[name].pack(fill="both", expand=True, padx=0, pady=0)',
        '        # Update menu button states',
        '        for label, key in [("Accounts", "accounts"), ("Defaults", "defaults"), ',
        '                           ("AI", "ai"), ("Storage", "storage"), ',
        '                           ("License", "license"), ("About", "about")]:',
        '            btn = self._settings_menu_buttons.get(key)',
        '            if btn:',
        '                if key == name:',
        '                    btn.configure(fg_color="#2A1A12", text_color="#FF8A57")',
        '                else:',
        '                    btn.configure(fg_color="transparent", text_color="#9A9AA6")',
        '',
        '    def _settings_build_accounts(self, f):',
        '    """Build the Accounts sub-page."""',
        '    # YouTube card',
        '    yt_card = jcard(f)',
        '    yt_card.pack(fill="x", padx=16, pady=(0, 12))',
        '    yh = ctk.CTkFrame(yt_card, fg_color="transparent")',
        '    yh.pack(fill="x", padx=16, pady=(12, 8))',
        '    jlabel(yh, "YouTube", "h3").pack(side="left")',
        '    self.yt_badge = jbadge(yh, "Not connected", "err")',
        '    self.yt_badge.pack(side="right")',
        '    yt_ch = ctk.CTkFrame(yt_card, fg_color="transparent")',
        '    yt_ch.pack(fill="x", padx=16, pady=(0, 12))',
        '    jlabel(yt_ch, "YouTube", "h3").pack(side="left")',
        '    self.yt_channel_label = jlabel(yt_ch, "Connect to see channel", "muted")',
        '    self.yt_channel_label.pack(anchor="w")',
        '    jbtn(yt_ch, "Re-authorize", "secondary", self.connect_youtube).pack(side="right", padx=8)',
        '    jbtn(yt_ch, "Disconnect", "danger", lambda: self._confirm_disconnect_yt()).pack(side="right")',
        '',
        '        # Instagram card',
        '        ig_card = jcard(f)',
        '        ig_card.pack(fill="x", padx=16, pady=(0, 12))',
        '        jlabel(ig_card, "Instagram Reels (optional)", "h3").pack(side="left")',
        '        self.ig_badge = jbadge(ig_h, "Not connected", "err")',
        '        self.ig_badge.pack(side="right")',
        '',
        '        ig_grid = ctk.CTkFrame(ig_card, fg_color="transparent")',
        '        ig_grid.pack(fill="x", padx=16, pady=(0, 12))',
        '        ig_grid.grid_columnconfigure(1, weight=1)',
        '        jlabel(ig_grid, "IG User ID", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)',
        '        self.ig_user = jentry(ig_grid, placeholder="Paste your ID")',
        '        self.ig_user.grid(row=0, column=1, sticky="ew", padx=8)',
        '        jlabel(ig_grid, "Access Token", "muted").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)',
        '        self.ig_token = jentry(ig_grid, placeholder="Paste your token", show="*")',
        '        self.ig_token.grid(row=1, column=1, sticky="ew", padx=8, pady=4)',
        '        ig_btns = ctk.CTkFrame(ig_card, fg_color="transparent")',
        '        ig_btns.pack(fill="x", padx=16, pady=(0, 12))',
        '        jbtn(ig_btns, "Save", "primary", self.save_reels_creds).pack(side="left", padx=(0, 8))',
        '        jbtn(ig_btns, "Test connection", "secondary", lambda: self._toast("IG test not implemented", "info")).pack(side="left", padx=8)',
        '        jlabel(ig_card, "How do I get these?", "muted").pack(anchor="w", padx=16, pady=(0, 12))',
        '',
        '        # AI key card',
        '        ai_card = jcard(f)',
        '        ai_card.pack(fill="x", padx=16, pady=(0, 12))',
        '        jlabel(ai_card, "AI script writer", "h3").pack(anchor="w", padx=16, pady=(12, 8))',
        '        ai_grid = ctk.CTkFrame(ai_card, fg_color="transparent")',
        '        ai_grid.pack(fill="x", padx=16, pady=(0, 12))',
        '        ai_grid.grid_columnconfigure(1, weight=1)',
        '        jlabel(ai_grid, "Gemini key", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)',
        '        self.ai_key = jentry(ai_grid, placeholder="Paste key", show="*")',
        '        self.ai_key.grid(row=0, column=1, sticky="ew", padx=8)',
        '        jbtn(ai_grid, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).grid(row=0, column=2, padx=8)',
        '',
        '    def _settings_build_defaults(self, f):',
        '    """Defaults sub-page."""',
        '    jlabel(f, "Defaults (coming soon)", "muted").pack(pady=20)',
        '',
        '    def _settings_build_ai(self, f):',
        '    """AI sub-page."""',
        '    jlabel(f, "AI (coming soon)", "muted").pack(pady=20)',
        '',
        '    def _settings_build_storage(self, f):',
        '    """Storage sub-page."""',
        '    jlabel(f, "Storage (coming soon)", "muted").pack(pady=20)',
        '',
        '    def _settings_build_license(self, f):',
        '    """License sub-page."""',
        '    jlabel(f, "License (coming soon)", "muted").pack(pady=20)',
        '',
        '    def _settings_build_about(self, f):',
        '    """About sub-page."""',
        '    jlabel(f, "About (coming soon)", "muted").pack(pady=20)',
        '',
        '    def _settings_show(self, name):',
        '    """Switch to the named settings sub-page."""',
        '    # Create frame if not exists',
        '    if name not in self._settings_frames:',
        '        frame = ctk.CTkScrollableFrame(self.settings_content, fg_color="transparent")',
        '        self._settings_frames[name] = frame',
        '        builder = getattr(self, f"_settings_build_{name}", None)',
        '        if builder:',
        '            try:',
        '                builder(self._settings_frames[name])',
        '            except Exception as e:',
        '                import traceback',
        '                with open("run_error.txt", "a", encoding="utf-8") as f:',
        '                    f.write(f"[{name}] build failed: {e}\\n{traceback.format_exc()}\\n")',
        '        # Hide all, show target',
        '        for frame in self._settings_frames.values():',
        '            frame.pack_forget()',
        '        self._settings_frames[name].pack(fill="both", expand=True, padx=0, pady=0)',
        '        # Update menu button states',
        '        for label, key in [("Accounts", "accounts"), ("Defaults", "defaults"), ',
        '                           ("AI", "ai"), ("Storage", "storage"), ',
        '                           ("License", "license"), ("About", "about")]:',
        '            btn = self._settings_menu_buttons.get(key)',
        '            if btn:',
        '                if key == name:',
        '                    btn.configure(fg_color="#2A1A12", text_color="#FF8A57")',
        '                else:',
        '                    btn.configure(fg_color="transparent", text_color="#9A9AA6")',
        '',
    ]

# Read the file
with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find where _add_to_batch starts
insert_pos = -1
for i, line in enumerate(lines):
    if 'def _add_to_batch(self):' in line:
        insert_pos = i
        break

if insert_pos == -1:
    print("ERROR: _add_to_batch not found")
else:
    print(f"Inserting at line {insert_pos+1}")

    new_lines = lines[:insert_pos] + new_methods + lines[insert_pos:]

    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)

    print("Added missing Settings v2 methods")