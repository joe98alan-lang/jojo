with open('app.py', 'rb') as f:
    content = f.read()

# Check for BOM
print('BOM:', content.startswith(b'\xef\xbb\xbf'))

# Check for null bytes
print('Null bytes:', content.count(b'\x00'))

# Check line endings
cr_count = content.count(b'\r\n')
lf_count = content.count(b'\n') - content.count(b'\r\n')
print(f'CRLF: {content.count(b"\r\n")}, LF only: {content.count(b"\n") - content.count(b"\r\n")}')

# Check for any non-ASCII in first 10000 bytes
for i in range(10000):
    if content[i] > 127:
        print(f'Non-ASCII at {i}: {hex(content[i])}')

# Check for any null bytes in first 10000 bytes
for i in range(10000):
    if content[i] == 0:
        print(f'Null byte at {i}')