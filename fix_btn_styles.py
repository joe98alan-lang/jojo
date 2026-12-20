with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add button style constants after JOJO_ACCENT
old_colors = '''NEON = "#0A84FF"  # Glass OS: iOS blue signal on airy light
NEON_DIM = "#0A84FF"
JOJO_ACCENT = "#FF6B35"  # Jojo orange - primary brand accent'''

new_colors = '''NEON = "#0A84FF"  # Glass OS: iOS blue signal on airy light
NEON_DIM = "#0A84FF"
JOJO_ACCENT = "#FF6B35"  # Jojo orange - primary brand accent

# Button style constants for consistency across all pages
BTN_PRIMARY = {"fg_color": JOJO_ACCENT, "hover_color": "#E55A2B", "text_color": "white",
               "font": ctk.CTkFont(size=14, weight="bold")}
BTN_SECONDARY = {"fg_color": "#26262B", "hover_color": "#3A3A42", "border_width": 1,
                 "border_color": "#34343A", "text_color": "#F2F2F5",
                 "text_color_disabled": "#8A8A93",
                 "font": ctk.CTkFont(size=13, weight="bold")}
BTN_GHOST = {"fg_color": "transparent", "hover_color": "#16283F",
             "text_color": "#9A9AA6", "font": ctk.CTkFont(size=14, weight="bold")}
BTN_DANGER = {"fg_color": "#EF4444", "hover_color": "#DC2626", "text_color": "white",
              "font": ctk.CTkFont(size=13, weight="bold")}
BTN_SUCCESS = {"fg_color": "#34C759", "hover_color": "#28A745", "text_color": "black",
               "font": ctk.CTkFont(size=13, weight="bold")}
BTN_ACCENT_BLUE = {"fg_color": NEON, "hover_color": "#0071E3", "text_color": "white",
                   "font": ctk.CTkFont(size=13, weight="bold")}
BTN_ACCENT_PINK = {"fg_color": "#FF375F", "hover_color": "#E0244A", "text_color": "white",
                   "font": ctk.CTkFont(size=13, weight="bold")}'''

content = content.replace(old_colors, new_colors)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added button style constants')