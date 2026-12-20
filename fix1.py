with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix 1: Add variable initializations before _build_create_v2 call
old = '''        self._built_pages = {"Make"}
        # Use v2 builder with fallback for initial Make page
        try:
            self._build_create_v2(self._pages["Make"])'''

new_text = '''        self._built_pages = {"Make"}
        # Initialize variables needed by _build_create_v2
        import tkinter as tk
        self.niche = tk.StringVar(value=NICHES[0])
        self.voice_label = tk.StringVar(value="English Female - Heart (default)")
        self.watermark = tk.BooleanVar(value=True)
        self.visual = tk.BooleanVar(value=True)
        self.clips_str = tk.StringVar(value="2")
        self.thumb_style = tk.StringVar(value="auto")
        self.stagger = tk.BooleanVar(value=False)
        self.fast = tk.BooleanVar(value=False)
        self.reels_upload = tk.BooleanVar(value=False)
        self.review = tk.BooleanVar(value=False)
        self.upload = tk.BooleanVar(value=False)
        self.topic = None
        self.video_title = None
        self._settings_frames = {}
        self._settings_menu_buttons = {}
        
        # Use v2 builder with fallback for initial Make page
        try:
            self._build_create_v2(self._pages["Make"])'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('FIX 1 done')
else:
    print('FIX 1 pattern not found')