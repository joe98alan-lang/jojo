with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the inserted methods (they start at indent 4 but should be at indent 8)
# Find _apply_chip to _settings_build_about
start_idx = -1
end_idx = -1
for i, line in enumerate(lines):
    if 'def _apply_chip' in line and line.startswith('    def'):
        start_idx = i
        break

if start_idx >= 0:
    for i in range(start_idx, len(lines)):
        if 'def _ensure_page' in lines[i]:
            end_idx = i
            break

print('start_idx:', start_idx)
print('end_idx:', end_idx)

if start_idx >= 0 and end_idx >= 0:
    # Fix indentation for all lines from start_idx to end_idx-1
    for i in range(start_idx, end_idx):
        line = lines[i]
        if line.strip() and line.startswith('    ') and not line.startswith('        '):
            # 4 spaces -> 8 spaces
            lines[i] = '    ' + line
        elif line.startswith('        ') and not line.startswith('            '):
            # 8 spaces -> 12 spaces (for method bodies)
            pass  # already correct
        elif line.startswith('            ') and not line.startswith('                '):
            # 12 spaces -> 16 spaces
            pass  # already correct

    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(lines)
    print('Fixed indentation for inserted methods')
else:
    print('Could not find inserted methods')