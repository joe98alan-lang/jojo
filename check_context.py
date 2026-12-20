with open('app.py', 'rb') as f:
    content = f.read()

# Find the transition between _settings_show and _add_to_batch
pos_show = content.find(b'def _settings_show')
pos_add = content.find(b'def _add_to_batch(self):')

print('_settings_show at:', content.find(b'def _settings_show'))
print('_add_to_batch at:', content.find(b'def _add_to_batch(self):'))

# Get the transition area
section = content[content.find(b'def _settings_show'):content.find(b'def _add_to_batch')]
print('Length of section:', len(content[content.find(b'def _settings_show'):content.find(b'def _add_to_batch')]))

# Check the last 200 bytes before _add_to_batch
context = content[content.find(b'def _add_to_batch')-200:content.find(b'def _add_to_batch')+100]
print('Context before _add_to_batch:')
print(repr(content[content.find(b'def _add_to_batch')-200:content.find(b'def _add_to_batch')+200]))