with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find _build_create_v2 and extract all self.variable patterns used with jcheckbox, jmenu, jentry
pos = content.find('def _build_create_v2')
chunk = content[pos:pos+10000]

import re
# Find all jcheckbox, jmenu, jentry calls with variable=
vars_needed = set()
for match in re.finditer(r'(jcheckbox|jmenu|jentry)\([^)]*variable=self\.(\w+)', chunk):
    vars_needed.add(match.group(2))

print('Variables needed for jcheckbox/jmenu/jentry:')
for v in sorted(vars_needed):
    print('  ' + v)

# Also find jcheckbox without variable= but with self.xxx as first arg after parent
pattern1 = r'jcheckbox\([^,]+,\s*[\'"][^\'"]+[\'"],\s*self\.(\w+)'
for match in re.finditer(pattern1, chunk):
    vars_needed.add(match.group(1))

pattern2 = r'jcheckbox\([^,]+,\s*self\.(\w+)'
for match in re.finditer(pattern2, chunk):
    vars_needed.add(match.group(1))

print('\nAll vars needed:')
for v in sorted(vars_needed):
    print('  ' + v)