with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the main file write section - remove the erroneous raise and duplicate print
old = '''                print("DEBUG: main file written", file=sys.stderr)
                raise
            print("DEBUG: main file written", file=sys.stderr)'''

new = '''                print("DEBUG: main file written", file=sys.stderr)'''

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed main file write section')