with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add toast to connect_youtube
old_connect = '''    def connect_youtube(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Waiting for YouTube login in browser...")
        threading.Thread(target=self._connect_work, daemon=True).start()'''

new_connect = '''    def connect_youtube(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Waiting for YouTube login in browser...")
        self._toast("Opening browser for YouTube auth...", "info")
        threading.Thread(target=self._connect_work, daemon=True).start()'''

content = content.replace(old_connect, new_connect)

# Add toast to preview_voice
old_preview = '''    def preview_voice(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Rendering voice preview...")
        threading.Thread(target=self._preview_work, args=(voice,), daemon=True).start()'''

new_preview = '''    def preview_voice(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Rendering voice preview...")
        self._toast("Generating voice preview...", "info")
        threading.Thread(target=self._preview_work, args=(voice,), daemon=True).start()'''

content = content.replace(old_preview, new_preview)

# Add toast to show_retention
old_retention = '''    def show_retention(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        if getattr(self, "_retention_busy", False):
            return
        self.status.set("Fetching retention data...")
        threading.Thread(target=self._retention_work, daemon=True).start()'''

new_retention = '''    def show_retention(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        if getattr(self, "_retention_busy", False):
            return
        self.status.set("Fetching retention data...")
        self._toast("Fetching retention data...", "info")
        threading.Thread(target=self._retention_work, daemon=True).start()'''

content = content.replace(old_retention, new_retention)

# Add toast to manual_upload
old_manual = '''    def manual_upload(self):
        if not self.manual_path:
            return
        self.status.set("Uploading to YouTube...")
        threading.Thread(target=self._manual_upload_work, daemon=True).start()'''

new_manual = '''    def manual_upload(self):
        if not self.manual_path:
            return
        self.status.set("Uploading to YouTube...")
        self._toast("Uploading video to YouTube...", "info")
        threading.Thread(target=self._manual_upload_work, daemon=True).start()'''

content = content.replace(old_manual, new_manual)

# Add toast to post_reels
old_reels = '''    def post_reels(self):
        if getattr(self, "_reels_busy", False):
            return
        url = (self.reels_url.get() or "").strip()
        if not url:
            self._append("\nReels: no video URL.\n")
            return
        self._reels_busy = True
        self.status.set("Posting to Reels...")
        threading.Thread(target=self._post_reels_work, args=(url,), daemon=True).start()'''

new_reels = '''    def post_reels(self):
        if getattr(self, "_reels_busy", False):
            return
        url = (self.reels_url.get() or "").strip()
        if not url:
            self._append("\nReels: no video URL.\n")
            return
        self._reels_busy = True
        self.status.set("Posting to Reels...")
        self._toast("Posting to Instagram Reels...", "info")
        threading.Thread(target=self._post_reels_work, args=(url,), daemon=True).start()'''

content = content.replace(old_reels, new_reels)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added toasts to connect, preview, retention, upload, reels')