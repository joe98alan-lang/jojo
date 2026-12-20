with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the last methods and _write_ui_proof indentation
old = '''    def _confirm_disconnect_ig(self):
        """Confirm Instagram disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect Instagram", "Disconnect your Instagram account?"):
            self.ig_badge.configure(text="Not connected", style="err")
            self._toast("Instagram disconnected", "info")

def _write_ui_proof(self):
        """Write UI proof to file."""'''

new_text = '''    def _confirm_disconnect_ig(self):
        """Confirm Instagram disconnect."""
        import tkinter.messagebox as messagebox
        if messagebox.askyesno("Disconnect Instagram", "Disconnect your Instagram account?"):
            self.ig_badge.configure(text="Not connected", style="err")
            self._toast("Instagram disconnected", "info")

    def _write_ui_proof(self):
        """Write UI proof to file."""'''

if old in content:
    content = content.replace(old, new_text)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed _write_ui_proof indentation')
else:
    print('Pattern not found')