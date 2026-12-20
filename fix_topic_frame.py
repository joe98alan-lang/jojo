with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix _topic_cards_frame pack - remove expand=True
for i, line in enumerate(lines):
    if 'self._topic_cards_frame.pack(fill="both", expand=True' in line:
        print(f"Found at line {i+1}: {lines[i].strip()}")
        lines[i] = line.replace('pack(fill="both", expand=True', 'pack(fill="x"')
        print(f"Fixed line {i+1}")
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Fixed _topic_cards_frame pack')