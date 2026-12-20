with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove the busy check from connect_youtube - it should work anytime
old_connect = '''    def connect_youtube(self):
        """One-time channel linking. Browser opens once; afterwards uploads are silent."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Waiting for YouTube login in browser...")
        self._toast("Opening browser for YouTube auth...", "info")
        threading.Thread(target=self._connect_work, daemon=True).start()'''

new_connect = '''    def connect_youtube(self):
        """One-time channel linking. Browser opens once; afterwards uploads are silent.
        Works independently of production pipeline (no busy guard)."""
        self.status.set("Waiting for YouTube login in browser...")
        self._toast("Opening browser for YouTube auth...", "info")
        threading.Thread(target=self._connect_work, daemon=True).start()'''

content = content.replace(old_connect, new_connect)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed connect_youtube - removed busy guard')