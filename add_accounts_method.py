with open('app.py', 'rb') as f:
    content = f.read()

# Find where to insert _settings_build_accounts - after _settings_build_about
pos = content.find(b'def _settings_build_about')
if pos == -1:
    print('Not found')
else:
    # Find the end of _settings_build_about method
    chunk = content[pos:]
    lines = chunk.split(b'\n')
    end_pos = 0
    in_method = False
    for i, line in enumerate(lines):
        if i == 0:
            in_method = True
            continue
        if line.strip() == b'':
            continue
        indent = len(line) - len(line.lstrip())
        if in_method and indent == 4 and line.strip().startswith(b'def '):
            end_pos = i
            break
    
    abs_end = pos + sum(len(l)+1 for l in lines[:end_pos])
    print(f'Insert at: {abs_end}')
    print(f'Context: {content[abs_end-50:abs_end+50]!r}')

    # Create the _settings_build_accounts method
    method_code = b'''
    def _settings_build_accounts(self, f):
        """Build the Accounts sub-page."""
        # YouTube card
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
        
        # Instagram card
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
'''

    # Insert
    new_content = content[:abs_end] + method_code + content[abs_end:]
    
    with open('app.py', 'wb') as f:
        f.write(new_content)
    
    print('Added _settings_build_accounts')