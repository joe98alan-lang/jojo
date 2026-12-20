with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()
for i, line in enumerate(lines):
    if 'for name, icon in' in line and 'Make' in line:
        clean = line.encode('ascii', 'ignore').decode('ascii')
        print(f'{i+1}: {clean.strip()}')
        for j in range(i, i+10):
            clean = lines[j].encode('ascii', 'ignore').decode('ascii')
            print(f'{j+1}: {clean.rstrip()}')