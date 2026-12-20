with open('app.py', 'rb') as f:
    content = f.read()

# Find the _build_create_v2 call
pos = content.find(b'self._build_create_v2(self._pages["Make"])')
print('Call at:', pos)

# Check broader context before
context = content[pos-1000:pos]
print(context.decode('utf-8', errors='replace'))