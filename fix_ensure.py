with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find _ensure_page method
start = -1
end = -1
for i, line in enumerate(lines):
    if 'def _ensure_page' in line and 'name: str' in line:
        start = i
    if start != -1 and end == -1:
        # Find the end of the method (next def or class)
        if i > start and line.strip().startswith('def ') and '_ensure_page' not in line:
            end = i
            break

if start == -1:
    print("ERROR: _ensure_page not found")
else:
    print(f"_ensure_page at lines {start+1}-{end+1}")

# Print the method
for i in range(start, min(end, len(lines))):
    clean = lines[i].encode('ascii', 'ignore').decode('ascii')
    if lines[i].strip():
        print(f'{i+1}: {clean.rstrip()}')