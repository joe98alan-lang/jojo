with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

lines = content.split('\n')
for i, line in enumerate(lines):
    f_count = line.count('f"') + line.count("f'")
    if f_count > 0:
        open_braces = line.count('{')
        close_braces = line.count('}')
        if open_braces != close_braces:
            print(f'Line {i+1}: {repr(line[:200])}')