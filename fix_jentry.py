with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix jentry to handle 'variable' argument by converting to 'textvariable'
old_jentry = '''def jentry(parent, placeholder="", **kw):
    try:
        return ctk.CTkEntry(parent, placeholder_text=placeholder,
                           fg_color=BG_APP, border_width=1, border_color=BORDER,
                           height=40, corner_radius=RADIUS,
                           text_color=TEXT, placeholder_text_color=TEXT_PLACEHOLDER,
                           font=("Segoe UI", 14), **kw)
    except Exception:
        return ctk.CTkEntry(parent, placeholder_text=placeholder, **kw)'''

new_jentry = '''def jentry(parent, placeholder="", **kw):
    try:
        # Handle 'variable' kwarg by converting to 'textvariable' for CTkEntry
        if 'variable' in kw:
            kw['textvariable'] = kw.pop('variable')
        return ctk.CTkEntry(parent, placeholder_text=placeholder,
                           fg_color=BG_APP, border_width=1, border_color=BORDER,
                           height=40, corner_radius=RADIUS,
                           text_color=TEXT, placeholder_text_color=TEXT_PLACEHOLDER,
                           font=("Segoe UI", 14), **kw)
    except Exception:
        return ctk.CTkEntry(parent, placeholder_text=placeholder, **kw)'''

with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(old_jentry, new_jentry)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed jentry to handle 'variable' argument")