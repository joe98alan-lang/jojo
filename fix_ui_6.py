with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Update active nav button color to use JOJO_ACCENT
old_nav = 'btn.configure(fg_color="#26262B", text_color="#0A84FF",'
new_nav = 'btn.configure(fg_color="#26262B", text_color=JOJO_ACCENT,'
content = content.replace(old_nav, new_nav)

# Also update the border color
old_border = 'border_width=1, border_color="#0A84FF")'
new_border = 'border_width=1, border_color=JOJO_ACCENT")'
content = content.replace(old_border, new_border)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Updated nav button active color')