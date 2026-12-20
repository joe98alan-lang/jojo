with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the problematic area
for i, line in enumerate(lines):
    if 'def _settings_build_accounts' in line:
        print(f'Line {i+1}: {repr(lines[i].rstrip())}')
        # Check previous 5 lines
        for j in range(max(0, i-5), i+5):
            print(f'{j+1}: {repr(lines[j].rstrip())}')
        break