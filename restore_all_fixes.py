with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Add variable initializations before _build_create_v2 call in __init__
# Find the __init__ method and the end where it calls _build_create_v2
import re

# First, let's find a good spot to add the initializations - right before the v2 builder call
# The pattern is: "# Use v2 builder with fallback for initial Make page"
old = '''        # Use v2 builder with fallback for initial Make page
        try:
            self._build_create_v2(self._pages["Make"])'''

new_text = '''        # Initialize variables needed by _build_create_v2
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
        self.topic = None  # Will be set by jentry
        self.video_title = None  # Will be set by jentry
        self._settings_frames = {}
        self._settings_menu_buttons = {}
        
        # Use v2 builder with fallback for initial Make page
        try:
            self._build_create_v2(self._pages["Make"])'''

if old in content:
    content = content.replace(old, new_text)
    print('1. Added variable initializations')
else:
    print('1. Pattern not found for variable init')

# 2. Fix infinite recursion in _build_ideas_v2
old2 = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._ensure_page("Ideas")
        self._load_ai_key()

    def _schedule_publish(self):'''

new_text2 = '''        jbtn(ai_row, "Test key", "secondary", lambda: self._toast("AI key test not implemented", "info")).pack(side="left", padx=8)

        self._load_ai_key()

    def _schedule_publish(self):'''

if old2 in content:
    content = content.replace(old2, new_text2)
    print('2. Fixed infinite recursion in _build_ideas_v2')
else:
    print('2. Pattern not found for recursion fix')

# 3. Add missing methods before _write_ui_proof
pos = content.find('def _write_ui_proof')
if pos >= 0:
    methods_code = '''

    def _apply_chip(self, topic, niche):
        """Apply a chip selection to the form."""
        self.topic.delete(0, "end")
        self.topic.insert(0, topic)
        self.niche.set(niche)
        self._update_run_state()
        self._toast("Applied: {} ({})".format(topic, niche), "info")

    def _confirm_clear_batch(self):
        """Confirm clearing the batch queue."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Clear All", "Remove all topics from the batch queue?"):
            self.batch.delete("1.0", "end")
            self._fill_topic_cards([])
            self._toast("Batch cleared", "info")

    def connect_instagram(self):
        """Connect Instagram account."""
        self._toast("Instagram connection not implemented yet", "info")

    def _confirm_disconnect_yt(self):
        """Confirm YouTube disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect YouTube", "Disconnect your YouTube account?"):
            self.yt_badge.configure(text="Not connected", style="err")
            self.yt_channel_label.configure(text="Connect to see channel")
            self._toast("YouTube disconnected", "info")

    def _confirm_disconnect_ig(self):
        """Confirm Instagram disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect Instagram", "Disconnect your Instagram account?"):
            self.ig_badge.configure(text="Not connected", style="err")
            self._toast("Instagram disconnected", "info")

    def _add_to_batch(self):
        """Add selected topics to the batch queue."""
        try:
            selected = []
            for widget in self._topic_cards_frame.winfo_children():
                if hasattr(widget, 'selected') and widget.selected:
                    for child in widget.winfo_children():
                        if isinstance(child, ctk.CTkLabel):
                            topic_text = child.cget('text')
                            if topic_text.strip():
                                selected.append(topic_text.strip())
                                break
            if selected:
                self.batch.delete('1.0', 'end')
                self.batch.insert('1.0', '\n'.join(selected))
                self._toast('Added {} topics to batch'.format(len(selected)), 'success')
            else:
                self._toast('No topics selected', 'warning')
        except Exception as e:
            self._toast('Add to batch failed: {}'.format(e), 'error')

    def _create_from_batch(self):
        """Create videos from the current batch queue."""
        try:
            batch_text = self.batch.get("1.0", "end-1c").strip()
            if not batch_text:
                self._toast("Batch is empty", "warning")
                return
            topics = [t.strip() for t in batch_text.split('\n') if t.strip()]
            if topics:
                self.topic.delete(0, "end")
                self.topic.insert(0, topics[0])
                self._show_page("Make")
                self._toast("Starting creation of {} videos".format(len(topics)), "info")
                self.run_pipeline()
            else:
                self._toast("No valid topics in batch", "warning")
        except Exception as e:
            self._toast("Create from batch failed: {}".format(e), "error")

    def _write_ui_proof(self):'''

    new_content = content[:pos] + methods_code + content[pos:]
    content = new_content
    print('3. Added missing methods')

# 4. Add _settings_show method and _settings_frames/_settings_menu_buttons init
# The _settings_show method should be added with the other settings methods
pos2 = content.find('def _settings_build_about')
if pos2 >= 0:
    # Find the end of _settings_build_about
    next_def = content.find('\n    def ', pos2 + 10)
    if next_def == -1:
        next_def = len(content)
    
    settings_show_code = '''

    def _settings_show(self, name):
        """Switch to the named settings sub-page."""
        # Create frame if not exists
        if name not in self._settings_frames:
            frame = ctk.CTkScrollableFrame(self.settings_content, fg_color=BG_APP, scrollbar_fg_color=BG_APP, scrollbar_button_color=BORDER)
            self._settings_frames[name] = frame
            builder = getattr(self, "_settings_build_{}".format(name), None)
            if builder:
                try:
                    builder(self._settings_frames[name])
                except Exception as e:
                    import traceback
                    with open("run_error.txt", "a", encoding="utf-8") as f:
                        f.write("[{}] build failed: {}\\n{}\\n".format(name, e, traceback.format_exc()))
        # Hide all, show target
        for frame in self._settings_frames.values():
            frame.pack_forget()
        self._settings_frames[name].pack(fill="both", expand=True, padx=0, pady=0)
        # Update menu button states
        for label, key in [("Accounts", "accounts"), ("Defaults", "defaults"),
                           ("AI", "ai"), ("Storage", "storage"),
                           ("License", "license"), ("About", "about")]:
            btn = self._settings_menu_buttons.get(key)
            if btn:
                if key == name:
                    btn.configure(fg_color="#2A1A12", text_color="#FF8A57")
                else:
                    btn.configure(fg_color="transparent", text_color="#9A9AA6")

'''
    # Insert before the next method
    content = content[:next_def] + settings_show_code + content[next_def:]
    print('4. Added _settings_show method')

# 5. Fix _settings_build_accounts to use self.connect_instagram etc (they now exist)
# The method already uses them, so it should work now

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print('All fixes applied')