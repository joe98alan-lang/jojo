with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# STEP 1: Fix chips to wrap properly
# Find the chip row creation and replace with wrapping frame
# Lines 5651-5669: Chip row creation

# Find the chip row section
chip_start = -1
chip_end = -1
for i, line in enumerate(lines):
    if '# Chip row' in line:
        chip_start = i
    if chip_start != -1 and 'btn.pack(side="left", padx=4)' in lines[i]:
        chip_end = i + 1
        break

if chip_start != -1 and chip_end != -1:
    print(f"Chip section: lines {chip_start+1} to {chip_end}")
    # Replace the chip row with wrapping frame
    new_chip_code = [
        '        # Chip row with wrapping\n',
        '        chips_frame = ctk.CTkFrame(f, fg_color="transparent")\n',
        '        chips_frame.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 16))\n',
        '        jlabel(chips_frame, "Try an example", "muted").pack(side="left", padx=(0, 12))\n',
        '\n',
        '        chips_row = ctk.CTkFrame(chips_frame, fg_color="transparent")\n',
        '        chips_row.pack(side="left", fill="x")\n',
        '\n',
        '        chips = [\n',
        '            ("AI Agency Blueprint 2026", "Finance"),\n',
        '            ("Best AI Tools 2026", "Tech"),\n',
        '            ("Morning Routine for Success", "Motivation"),\n',
        '            ("Small Business Ideas 2026", "Business"),\n',
        '            ("Gumball Machine Side Hustle", "Auto"),\n',
        '        ]\n',
        '        for text, niche in chips:\n',
        '            btn = ctk.CTkButton(chips_row, text=text, height=34, corner_radius=17,\n',
        '                               font=("Segoe UI", 13), fg_color="#1E212A",\n',
        '                               border_width=0, text_color=TEXT, hover_color="#2A2E39",\n',
        '                               command=lambda t=text, n=niche: self._apply_chip(t, n))\n',
        '            btn.pack(side="left", padx=4)\n',
        '\n',
        '        # Make chips wrap\n',
        '        def _reflow_chips(event=None):\n',
        '            chips_row.pack_forget()\n',
        '            chips_row.pack(side="left", fill="x")\n',
        '        chips_frame.bind("<Configure>", _reflow_chips)\n',
    ]
    
    # Replace the chip section
    # Find the exact lines to replace
    new_lines = lines[:chip_start] + new_chip_code + lines[chip_end:]
    
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print("STEP 1: Fixed chips to wrap")
else:
    print("Could not find chip section")