with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The duplicate except block is exactly:
old = '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:'''

new = '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:'''

content = open('content_gen.py', 'r', encoding='utf-8').read()
content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed')