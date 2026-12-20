with open('app.py', 'rb') as f:
    content = f.read()

# Find the exact position of the error
pos_accounts = content.find(b'def _settings_build_accounts')
print(f'Found at byte position: {pos_accounts}')

# Check context before the method
context = content[pos_accounts-200:pos_accounts]
print('Context before method:')
print(repr(content[pos_accounts-100:pos_accounts]))

# Check for any tabs in the method definition line
pos_accounts = content.find(b'def _settings_build_accounts')
line_start = content.rfind(b'\n', 0, pos_accounts) + 1
line_end = content.find(b'\n', pos_accounts)
line = content[pos_accounts:content.find(b'\n', pos_accounts)]
print(f'Line: {repr(content[pos_accounts:content.find(b"\n", pos_accounts)])}')

# Check for tabs in the line
for i, ch in enumerate(content[pos_accounts:content.find(b'\n', pos_accounts)]):
    if content[i:j+1] == b'\t':
        print(f'Tab at position {j}')