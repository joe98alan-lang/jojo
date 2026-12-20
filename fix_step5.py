with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# STEP 5: Fix variable bindings - remove duplicate variable declarations in v2 Create page
# The v2 Create page should use the variables from __init__, not create new ones

# Fix 1: Remove duplicate self.voice_label creation
content = content.replace(
    'self.voice_label = tk.StringVar(value="English Female - Heart (default)")\n        self.voice_box = jmenu(vrow, [], variable=self.voice_label)',
    'self.voice_box = jmenu(vrow, [], variable=self.voice_label)'
)

# Fix 2: Remove duplicate self.watermark
content = content.replace(
    'self.watermark = tk.BooleanVar(value=True)\n        jcheckbox(look_col, "Watermark", self.watermark, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(look_col, "Watermark", self.watermark, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 3: Remove duplicate self.visual
content = content.replace(
    'self.visual = tk.BooleanVar(value=True)\n        jcheckbox(look_col, "Smart scene match", self.visual, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(look_col, "Smart scene match", self.visual, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 4: Remove self.clips_str = tk.StringVar(value="2")
content = content.replace(
    'self.clips_str = tk.StringVar(value="2")\n        jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str).pack(fill="x", pady=(0, 8))',
    'jmenu(look_col, ["1", "2", "3", "4"], variable=self.clips_str).pack(fill="x", pady=(0, 8))'
)

# Fix 4: Remove self.thumb_style = tk.StringVar(value="auto")
content = content.replace(
    'self.thumb_style = tk.StringVar(value="auto")\n        jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style).pack(fill="x")',
    'jmenu(look_col, ["auto", "money", "clean"], variable=self.thumb_style).pack(fill="x")'
)

# Fix 5: Remove self.fast = tk.BooleanVar(value=True)
content = content.replace(
    'self.fast = tk.BooleanVar(value=True)\n        jcheckbox(speed_col, "Fast mode", self.fast, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(speed_col, "Fast mode", self.fast, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 5: Remove self.review = tk.BooleanVar(value=True)
content = content.replace(
    'self.review = tk.BooleanVar(value=True)\n        jcheckbox(pub_col, "Save to Library for review", self.review, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(pub_col, "Save to Library for review", self.review, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 6: Remove self.upload = tk.BooleanVar(value=False)
content = content.replace(
    'self.upload = tk.BooleanVar(value=False)\n        jcheckbox(pub_col, "Upload to YouTube automatically", self.upload, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(pub_col, "Upload to YouTube automatically", self.upload, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 6: Remove self.reels_upload = tk.BooleanVar(value=False)
content = content.replace(
    'self.reels_upload = tk.BooleanVar(value=False)\n        jcheckbox(pub_col, "Upload to Reels", self.reels_upload, wraplength=200).pack(anchor="w", pady=4)',
    'jcheckbox(pub_col, "Upload to Reels", self.reels_upload, wraplength=200).pack(anchor="w", pady=4)'
)

# Fix 7: Remove self.stagger = tk.BooleanVar(value=False) (duplicate)
content = content.replace(
    'self.stagger = tk.BooleanVar(value=False)\n        self.stagger_cb = jcheckbox(pub_col, "Stagger releases (8:00 / 13:00 / 19:00)", self.stagger, wraplength=200)',
    'self.stagger_cb = jcheckbox(pub_col, "Stagger releases (8:00 / 13:00 / 19:00)", self.stagger, wraplength=200)'
)

# Fix 7: Remove duplicate self.voice_label creation
content = content.replace(
    'self.voice_label = tk.StringVar(value="English Female - Heart (default)")\n        self.voice_box = jmenu(vrow, [], variable=self.voice_label)',
    'self.voice_box = jmenu(vrow, [], variable=self.voice_label)'
)

# Fix 8: Fix self.niche assignment
content = content.replace(
    'self.niche = jmenu(niche_col, NICHES)',
    'jmenu(niche_col, NICHES, variable=self.niche)'
)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("STEP 5: Fixed variable bindings")