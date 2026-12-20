with open('app.py', 'rb') as f:
    content = f.read()

# Check context between super().__init__ and _build_create_v2 call
super_pos = content.find(b'super().__init__')
call_pos = content.find(b'self._build_create_v2(self._pages["Make"])')

print('super().__init__ at:', super_pos)
print('_build_create_v2 call at:', call_pos)
print('Distance:', call_pos - super_pos)

# Check what's in between
between = content[super_pos:call_pos]
lines = between.split(b'\n')
print('Lines between:', len(lines))

# Look for ctk.CTk() or root creation
for i, line in enumerate(lines):
    if b'ctk.CTk' in line or b'tk.Tk' in line or b'default_root' in line:
        print('  Line', i, ':', line.decode()[:100])