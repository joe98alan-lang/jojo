with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the location after the variable initializations
old = '''        self.topic = None  # Will be set by jentry
        self.video_title = None  # Will be set by jentry
        
        # Use v2 builder with fallback for initial Make page'''

new_text = '''        self.topic = None  # Will be set by jentry
        self.video_title = None  # Will be set by jentry
        self._settings_frames = {}
        self._settings_menu_buttons = {}
        
        # Use v2 builder with fallback for initial Make page'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Added _settings_frames and _settings_menu_buttons initializations')
else:
    print('Pattern not found')