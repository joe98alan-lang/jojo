with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and remove the nested _build_settings_content function from _update_stat_cards
# It starts at "        def _build_settings_content():" and ends before "    def _build_accounts_section(self):"

new_lines = []
i = 0
in_nested = False
while i < len(lines):
    line = lines[i]
    stripped = line.strip()
    
    # Detect start of nested _build_settings_content (inside _update_stat_cards)
    if not in_nested and 'def _build_settings_content():' in lines[i] and not lines[i].strip().startswith('def _build_settings_content(self):'):
        print(f"Found nested at line {i+1}")
        # Skip until we hit _build_accounts_section
        while i < len(lines) and not lines[i].strip().startswith('def _build_accounts_section(self):'):
            i += 1
        print(f"Skipped nested function, continuing at line {i+1}")
        continue
    
    new_lines.append(lines[i])
    i += 1

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print("Removed nested function")