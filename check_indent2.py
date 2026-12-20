with open('app.py', 'rb') as f:
    content = f.read()

lines = content.split(b'\n')

# Check line 5561 (index 5560) and surrounding lines
for i in range(5555, 5570):
    line = lines[i]
    print(f'Line {i+1}: len={len(lines[i])}, first={lines[i][:1]!r}, last={lines[i][-2:]!r}, hex={lines[i].hex()[:80]}')

# Also check for any non-printable characters
for i in range(5555, 5570):
    line = lines[i]
    for j, byte in enumerate(lines[i]):
        if lines[i][j] < 32 and lines[i][j] not in (9, 10, 13):
            print(f'Line {i+1}, pos {j}: control char {hex(lines[i][j])}')
        if lines[i][j] > 127:
            print(f'Line {i+1}, pos {j}: non-ASCII {hex(lines[i][j])}')