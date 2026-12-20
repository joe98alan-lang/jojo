with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# STEP 2: Fix Niche and Voice rows
# Find the Niche + Voice row section and replace with side-by-side layout
# Current code around line 5689-5703

new_niche_voice = [
    '        # Niche + Voice row - side by side\n',
    '        nv_row = ctk.CTkFrame(card1, fg_color="transparent")\n',
    '        nv_row.pack(fill="x", padx=16, pady=(0, 12))\n',
    '        nv_row.grid_columnconfigure(0, weight=1)\n',
    '        nv_row.grid_columnconfigure(1, weight=1)\n',
    '        # Niche column\n',
    '        niche_col = ctk.CTkFrame(nv_row, fg_color="transparent")\n',
    '        niche_col.grid(row=0, column=0, sticky="ew", padx=(0, 8))\n',
    '        jlabel(niche_col, "Niche", "muted").pack(anchor="w", pady=(0, 4))\n',
    '        self.niche = jmenu(niche_col, NICHES)\n',
    '        self.niche.pack(fill="x", padx=0, pady=(0, 0))\n',
    '        # Voice column\n',
    '        voice_col = ctk.CTkFrame(nv_row, fg_color="transparent")\n',
    '        voice_col.grid(row=0, column=1, sticky="ew", padx=(8, 0))\n',
    '        jlabel(voice_col, "Voice", "muted").pack(anchor="w", pady=(0, 4))\n',
    '        vrow = ctk.CTkFrame(voice_col, fg_color="transparent")\n',
    '        vrow.pack(fill="x")\n',
    '        self.voice_label = tk.StringVar(value="English Female - Heart (default)")\n',
    '        self.voice_box = jmenu(vrow, [], variable=self.voice_label)\n',
    '        self.voice_box.pack(side="left", fill="x", expand=True)\n',
    '        self._load_voices()\n',
    '        jbtn(vrow, "Preview", "secondary", self.preview_voice, height=34).pack(side="left", padx=(8, 0))\n',
]

# Find the current niche/voice section
nv_start = -1
nv_end = -1
for i, line in enumerate(lines):
    if '# Niche + Voice row' in lines[i]:
        nv_start = i
    if nv_start != -1 and 'self._load_voices()' in lines[i]:
        nv_end = i + 1
        break

print(f"NV section: lines {nv_start+1} to {nv_end}")

if nv_start != -1 and nv_end != -1:
    new_lines = lines[:nv_start] + new_niche_voice + lines[nv_end:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(lines[:nv_start] + new_niche_voice + lines[nv_end:])
    print("STEP 2: Fixed Niche and Voice rows")
else:
    print("Could not find NV section")