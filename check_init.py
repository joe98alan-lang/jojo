with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Check the __init__ method around the variable initializations and _build_create_v2 call
pos = content.find('self._built_pages = {"Make"}')
if pos >= 0:
    chunk = content[pos-500:pos+1000]
    print(chunk)