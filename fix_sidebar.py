with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix 1: Update sidebar buttons (lines 724-732)
# Replace the for loop with new labels
new_sidebar = [
    '        self._nav_btns = {}\n',
    '        for name, icon, label in (("Make", "", "Create"), ("Ideas", "", "Topics"), ("Channel", "", "Library"),\n',
    '                            ("Grow", "", "Growth"), ("Crew", "", "Autopilot"), ("Settings", "", "Settings")):\n',
    '            b = ctk.CTkButton(side, text=f"{icon}  {label}", anchor="w",\n',
    '                              font=ctk.CTkFont(size=14, weight="bold"),\n',
    '                              fg_color="transparent", text_color="#9A9AA6",\n',
    '                               hover_color="#16283F", height=44,\n',
    '                              command=lambda n=name: self._show_page(n))\n',
    '            b.pack(fill="x", padx=10, pady=3)\n',
    '            self._nav_btns[name] = b\n',
]

# Replace lines 723-732 (0-indexed: 722-731)
# Find the exact lines
for i in range(720, 740):
    if 'for name, icon in' in lines[i] and 'Make' in lines[i]:
        start = i
        break

# Find the end of the for loop
end = start
for i in range(start, min(start+20, len(lines))):
    if 'self._nav_btns[name] = b' in lines[i]:
        end = i + 1
        break

print(f"Sidebar start: {start+1}, end: {end+1}")
# Replace
new_lines = lines[:start] + new_sidebar + lines[end:]
with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print("Sidebar updated")