with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the _build_create_v2 call and update variable initializations
old = '''        # Initialize variables needed by _build_create_v2
        import tkinter as tk
        self.niche = tk.StringVar(value=NICHES[0])
        self.voice_label = tk.StringVar(value="English Female - Heart (default)")
        self.watermark = tk.BooleanVar(value=True)
        self.visual = tk.BooleanVar(value=True)
        self.clips_str = tk.StringVar(value="2")
        self.topic = None  # Will be set by jentry
        self.video_title = None  # Will be set by jentry
        
        # Use v2 builder with fallback for initial Make page'''

new_text = '''        # Initialize variables needed by _build_create_v2
        import tkinter as tk
        self.niche = tk.StringVar(value=NICHES[0])
        self.voice_label = tk.StringVar(value="English Female - Heart (default)")
        self.watermark = tk.BooleanVar(value=True)
        self.visual = tk.BooleanVar(value=True)
        self.clips_str = tk.StringVar(value="2")
        self.thumb_style = tk.StringVar(value="auto")
        self.stagger = tk.BooleanVar(value=False)
        self.topic = None  # Will be set by jentry
        self.video_title = None  # Will be set by jentry
        
        # Use v2 builder with fallback for initial Make page'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Updated variable initializations')
else:
    print('Pattern not found')