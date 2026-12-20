with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update GENERATE button to use JOJO_ACCENT
old_btn = '''        self.btn_run = ctk.CTkButton(f, text="  GENERATE VIDEO",
                                      font=ctk.CTkFont(size=18, weight="bold"),
                                      fg_color=NEON, hover_color="#0071E3",
                                      text_color="white",'''

new_btn = '''        self.btn_run = ctk.CTkButton(f, text="  GENERATE VIDEO",
                                      font=ctk.CTkFont(size=18, weight="bold"),
                                      fg_color=JOJO_ACCENT, hover_color="#E55A2B",
                                      text_color="white",'''

content = content.replace(old_btn, new_btn)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Updated GENERATE button color')