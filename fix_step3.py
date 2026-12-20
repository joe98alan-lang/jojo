with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# STEP 3: Fix Options card with proper wrapping
# Find the Options card section and fix it

# First, let's find the exact lines for the Options card
opt_start = -1
opt_end = -1
for i, line in enumerate(lines):
    if '# Card 2: Options in three columns' in line:
        opt_start = i
    if opt_start != -1 and '# RIGHT column (Summary + Last video)' in lines[i]:
        opt_end = i
        break

print(f"Options card: lines {opt_start+1} to {opt_end}")

# Also need to update jcheckbox and jlabel to support wraplength
# But since they pass **kw, we can just pass wraplength in the calls

# Let's replace the entire Options card section
# Find the exact section
old_section = None
new_section = None

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the section to replace
old_section = '''        # Card 2: Options in three columns
        card2 = jcard(left)
        card2.pack(fill="x", pady=(0, 12))
        opt_cols = ctk.CTkFrame(card1, fg_color="transparent")
        opt_cols.pack(fill="x", padx=16, pady=8)
        opt_cols.grid_columnconfigure(0, weight=1)
        opt_cols.grid_columnconfigure(1, weight=1)
        opt_cols.grid_columnconfigure(2, weight=1)

        # Look column
        look_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        look_col.grid(row=0, column=0, sticky="nsew", padx=8)
        jlabel(look_col, "Look", "h3").pack(anchor="w", pady=(0, 8))
        self.watermark = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Watermark", self.watermark).pack(anchor="w", pady=4)
        self.visual = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Smart scene match", self.visual).pack(anchor="w", pady=4)
        jlabel(look_col, "Clips per sentence", "muted").pack(anchor="w", pady=(8, 2))
        self.clips_str = tk.StringVar(value="2")
        jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str).pack(fill="x", pady=(0, 8))
        jlabel(look_col, "Thumbnail style", "muted").pack(anchor="w", pady=(8, 2))
        self.thumb_style = tk.StringVar(value="auto")
        jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style).pack(fill="x")

        # Speed column
        speed_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        speed_col.grid(row=0, column=1, sticky="nsew", padx=8)
        jlabel(speed_col, "Speed", "h3").pack(anchor="w", pady=(0, 8))
        self.fast = tk.BooleanVar(value=True)
        jcheckbox(speed_col, "Fast mode", self.fast).pack(anchor="w", pady=4)
        jlabel(speed_col, "Under 3 minutes, simpler visuals.", "muted").pack(anchor="w")

        # Publishing column
        pub_col = ctk.CTkFrame(opt_cols, fg_color="transparent")
        pub_col.grid(row=0, column=2, sticky="nsew", padx=8)
        jlabel(pub_col, "Publishing", "h3").pack(anchor="w", pady=(0, 8))
        self.review = tk.BooleanVar(value=True)
        jcheckbox(pub_col, "Save to Library for review", self.review).pack(anchor="w", pady=4)
        self.upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to YouTube automatically", self.upload).pack(anchor="w", pady=4)
        self.reels_upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to Reels", self.reels_upload).pack(anchor="w", pady=4)
        self.stagger = tk.BooleanVar(value=False)
        self.stagger_cb = jcheckbox(pub_col, "Stagger releases (8:00 / 13:00 / 19:00)", self.stagger)
        self.stagger_cb.configure(state="disabled")
        self.stagger_cb.pack(anchor="w", pady=4)
        def _toggle_stagger():
            if self.upload.get() or self.reels_upload.get():
                self.stagger_cb.configure(state="normal")
            else:
                self.stagger_cb.configure(state="disabled")
                self.stagger.set(False)
        self.upload.trace_add("write", lambda *a: _toggle_stagger())
        self.reels_upload.trace_add("write", lambda *a: _toggle_stagger())'''

new_section = '''        # Card 2: Options in three columns
        card2 = jcard(left)
        card2.pack(fill="x", pady=(0, 12))
        opt_cols = ctk.CTkFrame(card1, fg_color="transparent")
        opt_cols.pack(fill="x", padx=16, pady=8)
        opt_cols.grid_columnconfigure(0, weight=1, uniform="opt")
        opt_cols.grid_columnconfigure(1, weight=1, uniform="opt")
        opt_cols.grid_columnconfigure(2, weight=1, uniform="opt")

        # Look column
        look_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        look_col.grid(row=0, column=0, sticky="nsew", padx=8)
        jlabel(look_col, "Look", "h3").pack(anchor="w", pady=(0, 8))
        self.watermark = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Watermark", self.watermark, wraplength=200).pack(anchor="w", pady=4)
        self.visual = tk.BooleanVar(value=True)
        jcheckbox(look_col, "Smart scene match", self.visual, wraplength=200).pack(anchor="w", pady=4)
        jlabel(look_col, "Clips per sentence", "muted", wraplength=200).pack(anchor="w", pady=(8, 2))
        self.clips_str = tk.StringVar(value="2")
        jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str).pack(fill="x", pady=(0, 8))
        jlabel(look_col, "Thumbnail style", "muted", wraplength=200).pack(anchor="w", pady=(8, 2))
        self.thumb_style = tk.StringVar(value="auto")
        jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style).pack(fill="x")

        # Speed column
        speed_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        speed_col.grid(row=0, column=1, sticky="nsew", padx=8)
        jlabel(speed_col, "Speed", "h3").pack(anchor="w", pady=(0, 8))
        self.fast = tk.BooleanVar(value=True)
        jcheckbox(speed_col, "Fast mode", self.fast, wraplength=200).pack(anchor="w", pady=4)
        jlabel(speed_col, "Under 3 minutes, simpler visuals.", "muted", wraplength=200, anchor="w", justify="left").pack(anchor="w")

        # Publishing column
        pub_col = ctk.CTkFrame(opt_cols, fg_color="transparent", border_width=0)
        pub_col.grid(row=0, column=2, sticky="nsew", padx=8)
        jlabel(pub_col, "Publishing", "h3").pack(anchor="w", pady=(0, 8))
        self.review = tk.BooleanVar(value=True)
        jcheckbox(pub_col, "Save to Library for review", self.review, wraplength=200).pack(anchor="w", pady=4)
        self.upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to YouTube automatically", self.upload, wraplength=200).pack(anchor="w", pady=4)
        self.reels_upload = tk.BooleanVar(value=False)
        jcheckbox(pub_col, "Upload to Reels", self.reels_upload, wraplength=200).pack(anchor="w", pady=4)
        self.stagger = tk.BooleanVar(value=False)
        self.stagger_cb = jcheckbox(pub_col, "Stagger releases (8:00 / 13:00 / 19:00)", self.stagger, wraplength=200)
        self.stagger_cb.configure(state="disabled")
        self.stagger_cb.pack(anchor="w", pady=4)
        def _toggle_stagger():
            if self.upload.get() or self.reels_upload.get():
                self.stagger_cb.configure(state="normal")
            else:
                self.stagger_cb.configure(state="disabled")
                self.stagger.set(False)
        self.upload.trace_add("write", lambda *a: _toggle_stagger())
        self.reels_upload.trace_add("write", lambda *a: _toggle_stagger())'''

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(old_section, new_section)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("STEP 3: Fixed Options card with proper wrapping")