with open('app.py', 'rb') as f:
    content = f.read()

lines = content.split(b'\n')

for i in range(5555, 5570):
    line = lines[i]
    print(f'Line {i+1}: len={len(lines[i])}, first={lines[i][:1]!r}, last={lines[i][-2:]!r}')