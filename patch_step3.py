with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# ============================================================
# STEP 3: App shell modifications
# ============================================================

# 1. Replace sidebar (lines 689-716) - 0-indexed: 688-715
new_sidebar = [
    '        # Jojo avatar + brand header\n',
    '        header_row = ctk.CTkFrame(side, fg_color="transparent")\n',
    '        header_row.pack(fill="x", padx=16, pady=(16, 2))\n',
    '        ctk.CTkLabel(header_row, text="JOJO", font=("Segoe UI", 20, "bold"),\n',
    '                     text_color=ACCENT).pack(side="left", anchor="w", padx=(0, 10))\n',
    '        self._nav_btns = {}\n',
    '        nav_items = [\n',
    '            ("Create", "Make"),\n',
    '            ("Topics", "Ideas"),\n',
    '            ("Library", "Channel"),\n',
    '            ("Growth", "Grow"),\n',
    '            ("Autopilot", "Crew"),\n',
    '            ("Settings", "Settings"),\n',
    '        ]\n',
    '        for label, page in nav_items:\n',
    '            b = ctk.CTkButton(side, text=label, anchor="w",\n',
    '                              font=("Segoe UI", 14, "bold"),\n',
    '                              fg_color="transparent", text_color=TEXT_MUTED,\n',
    '                              hover_color=BG_RAISED, height=40, corner_radius=RADIUS,\n',
    '                              command=lambda n=page: self._show_page(n))\n',
    '            b.pack(fill="x", padx=8, pady=2)\n',
    '            self._nav_btns[page] = b\n',
    '        # Sidebar footer - connection status\n',
    '        footer = ctk.CTkFrame(side, fg_color="transparent")\n',
    '        footer.pack(side="bottom", fill="x", padx=12, pady=(0, 12))\n',
    '        self.sidebar_yt_label = ctk.CTkLabel(footer, text="\u25cf YouTube not connected",\n',
    '                                            font=("Segoe UI", 12.5), text_color=TEXT_MUTED)\n',
    '        self.sidebar_yt_label.pack(anchor="w", pady=(0, 4))\n',
    '        self.sidebar_status_label = ctk.CTkLabel(footer, text="\u25cf Idle",\n',
    '                                                font=("Segoe UI", 12.5), text_color=TEXT_MUTED)\n',
    '        self.sidebar_status_label.pack(anchor="w")\n',
]

# Replace lines 688-716 (0-indexed: 688-715)
# Original: lines 688-716 (0-indexed 688-715)
# Remove lines 688-716 and insert new sidebar
# Original lines: 688-715 (0-indexed)
# Find exact end - line 716 is "ctk.CTkLabel(side, text="v8"...", line 716 is index 715
# Actually sidebar_end was 714 (1-indexed), so 0-indexed 713
# Let's check: sidebar_end was 714 (1-indexed) = 713 (0-indexed)
# Lines 688-716 (1-indexed) = 687-715 (0-indexed)

new_lines = lines[:687] + new_sidebar + lines[715:]

# Now update bottom bar (lines 752-767 -> 1-indexed, 751-766 0-indexed)
# After sidebar replacement, line numbers shift. Let's rebuild the whole file.

# Better approach: rebuild the whole file with all changes at once
# Let me write a complete patch that rebuilds the __init__ method sections

print("This approach is too fragile. Let me write a complete replacement.")

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Done - need more precise approach")