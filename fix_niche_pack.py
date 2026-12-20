with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the niche menu packing issue
# Find and fix the niche menu packing

for i, line in enumerate(lines):
    if 'jmenu(niche_col, NICHES, variable=self.niche)' in line:
        print(f"Found at line {i+1}: {lines[i].strip()}")
        lines[i] = '        self.niche_menu = jmenu(niche_col, NICHES, variable=self.niche)\n'
        # Next line should be the pack call
        if i+1 < len(lines) and 'self.niche.pack(fill="x", padx=0, pady=(0, 0))' in lines[i+1]:
            lines[i+1] = '        self.niche_menu.pack(fill="x", padx=0, pady=(0, 0))\n'
            print(f"Fixed line {i+2}")
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed niche menu packing")