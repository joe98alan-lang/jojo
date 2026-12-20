with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update sidebar header to include Jojo avatar
old_sidebar = '''        ctk.CTkLabel(side, text=" JOJO", font=ctk.CTkFont(size=22, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=16, pady=(16, 2))
        ctk.CTkLabel(side, text="STUDIO", font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=18, pady=(0, 14))'''

new_sidebar = '''        # Jojo avatar + brand header
        header_row = ctk.CTkFrame(side, fg_color="transparent")
        header_row.pack(fill="x", padx=16, pady=(16, 2))
        # Jojo avatar: orange circle with "J" initial
        avatar = ctk.CTkLabel(header_row, text="J", font=ctk.CTkFont(size=18, weight="bold"),
                              text_color="white", width=36, height=36, corner_radius=18,
                              fg_color=JOJO_ACCENT)
        avatar.pack(side="left", padx=(0, 10))
        ctk.CTkLabel(header_row, text="JOJO", font=ctk.CTkFont(size=22, weight="bold"),
                     text_color=JOJO_ACCENT).pack(side="left", anchor="w")
        ctk.CTkLabel(side, text="STUDIO", font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=18, pady=(0, 14))'''

content = content.replace(old_sidebar, new_sidebar)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Updated sidebar header with Jojo avatar')