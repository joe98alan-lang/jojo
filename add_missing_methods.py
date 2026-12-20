with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find _write_ui_proof
pos = content.find('def _write_ui_proof')
if pos >= 0:
    # Add missing methods before _write_ui_proof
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

'''
    
    new_content = content[:pos] + methods_code + content[pos:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print('Added missing methods')
else:
    print('_write_ui_proof not found')