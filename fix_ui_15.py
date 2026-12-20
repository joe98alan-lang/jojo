with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Replace sidebar header with avatar version
# Lines 413-416 are the old header
new_header = [
    '        # Jojo avatar + brand header\n',
    '        header_row = ctk.CTkFrame(side, fg_color="transparent")\n',
    '        header_row.pack(fill="x", padx=16, pady=(16, 2))\n',
    '        # Jojo avatar: orange circle with "J" initial\n',
    '        avatar = ctk.CTkLabel(header_row, text="J", font=ctk.CTkFont(size=18, weight="bold"),\n',
    '                              text_color="white", width=36, height=36, corner_radius=18,\n',
    '                              fg_color=JOJO_ACCENT)\n',
    '        avatar.pack(side="left", padx=(0, 10))\n',
    '        ctk.CTkLabel(header_row, text="JOJO", font=ctk.CTkFont(size=22, weight="bold"),\n',
    '                     text_color=JOJO_ACCENT).pack(side="left", anchor="w")\n',
    '        ctk.CTkLabel(side, text="STUDIO", font=ctk.CTkFont(size=11),\n',
    '                     text_color="#9A9AA6").pack(anchor="w", padx=18, pady=(0, 14))\n',
]

# Replace lines 413-416 (0-indexed: 412-415)
new_lines = lines[:412] + new_header + lines[416:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed sidebar header with avatar')