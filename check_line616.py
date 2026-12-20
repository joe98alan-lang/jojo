with open('app.py', 'rb') as f:
    content = f.read()

content = content.replace(b'\r\n', b'\n').replace(b'\r', b'\n')
lines = content.split(b'\n')

for i in range(610, 630):
    line = lines[i]
    indent = len(line) - len(line.lstrip())
    print('Line {}: indent={} {}'.format(i+1, indent, repr(line[:100])))