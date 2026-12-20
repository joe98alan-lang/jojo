with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Check the area around line 5561
for i in range(5555, 5570):
    line = lines[i]
    print(f'{i+1}: {repr(lines[i].rstrip())}')