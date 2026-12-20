with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add tooltip helper class before Studio class
tooltip_class = '''
class ToolTip:
    """Simple tooltip for CTk widgets. Shows on hover, hides on leave."""
    def __init__(self, widget, text: str, delay: int = 500):
        self.widget = widget
        self.text = text
        self.delay = delay
        self.tip_window = None
        self.after_id = None
        widget.bind("<Enter>", self._on_enter)
        widget.bind("<Leave>", self._on_leave)
        widget.bind("<ButtonPress>", self._on_leave)
    
    def _on_enter(self, event=None):
        self.after_id = self.widget.after(self.delay, self._show)
    
    def _on_leave(self, event=None):
        if self.after_id:
            self.widget.after_cancel(self.after_id)
            self.after_id = None
        self._hide()
    
    def _show(self):
        if self.tip_window:
            return
        x = self.widget.winfo_rootx() + 20
        y = self.widget.winfo_rooty() + self.widget.winfo_height() + 4
        self.tip_window = ctk.CTkToplevel(self.widget)
        self.tip_window.wm_overrideredirect(True)
        self.tip_window.wm_geometry(f"+{x}+{y}")
        self.tip_window.attributes("-topmost", True)
        label = ctk.CTkLabel(self.tip_window, text=self.text,
                             font=ctk.CTkFont(size=11),
                             text_color="#F2F2F5", padx=10, pady=6,
                             fg_color="#1E1E22", corner_radius=6,
                             text_color_disabled="#8A8A93")
        label.pack()
        # Auto-hide after 5 seconds
        self.widget.after(5000, self._hide)
    
    def _hide(self):
        if self.tip_window:
            try:
                self.tip_window.destroy()
            except Exception:
                pass
            self.tip_window = None


'''

# Insert before "class Studio"
content = content.replace('class Studio(ctk.CTk):', tooltip_class + 'class Studio(ctk.CTk):')

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added ToolTip class')