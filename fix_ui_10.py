with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update trial demos button - need to match the exact text
old_trial = '''        ctk.CTkButton(hero, text=" Make my 3 free demos",
                      fg_color="#26262B", border_width=1,
                      border_color="#34343A",
                      text_color="#F2F2F5",
                      text_color_disabled="#8A8A93",
                       command=self.trial_demos).pack(side="right")'''

new_trial = '''        ctk.CTkButton(hero, text=" Make my 3 free demos",
                      fg_color=JOJO_ACCENT, hover_color="#E55A2B",
                      border_width=1, border_color=JOJO_ACCENT,
                      text_color="#F2F2F5",
                      text_color_disabled="#8A8A93",
                       command=self.trial_demos).pack(side="right")'''

content = content.replace(old_trial, new_trial)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed trial demos button!')