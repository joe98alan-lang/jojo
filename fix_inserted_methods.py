with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Remove the incorrectly inserted methods (lines 1151-1185, 0-indexed: 1150-1184)
# Keep lines 0-1149, skip 1150-1184, keep 1185 onwards
new_lines = lines[:1150] + lines[1185:]

# Now find _write_ui_proof in the new list
write_ui_pos = -1
for i, line in enumerate(new_lines):
    if 'def _write_ui_proof' in line:
        write_ui_pos = i
        break

print('_write_ui_proof at line:', write_ui_pos+1)

# Add the missing methods before _write_ui_proof
methods_code = [
    '\n',
    '    def _apply_chip(self, topic, niche):\n',
    '        """Apply a chip selection to the form."""\n',
    '        self.topic.delete(0, "end")\n',
    '        self.topic.insert(0, topic)\n',
    '        self.niche.set(niche)\n',
    '        self._update_run_state()\n',
    '        self._toast("Applied: {} ({})".format(topic, niche), "info")\n',
    '\n',
    '    def _confirm_clear_batch(self):\n',
    '        """Confirm clearing the batch queue."""\n',
    '        import tkinter.messagebox as messagebox\n',
    '        if messagebox.askyesno("Clear All", "Remove all topics from the batch queue?"):\n',
    '            self.batch.delete("1.0", "end")\n',
    '            self._fill_topic_cards([])\n',
    '            self._toast("Batch cleared", "info")\n',
    '\n',
    '    def connect_instagram(self):\n',
    '        """Connect Instagram account."""\n',
    '        self._toast("Instagram connection not implemented yet", "info")\n',
    '\n',
    '    def _confirm_disconnect_yt(self):\n',
    '        """Confirm YouTube disconnect."""\n',
    '        import tkinter.messagebox as messagebox\n',
    '        if messagebox.askyesno("Disconnect YouTube", "Disconnect your YouTube account?"):\n',
    '            self.yt_badge.configure(text="Not connected", style="err")\n',
    '            self.yt_channel_label.configure(text="Connect to see channel")\n',
    '            self._toast("YouTube disconnected", "info")\n',
    '\n',
    '    def _confirm_disconnect_ig(self):\n',
    '        """Confirm Instagram disconnect."""\n',
    '        import tkinter.messagebox as messagebox\n',
    '        if messagebox.askyesno("Disconnect Instagram", "Disconnect your Instagram account?"):\n',
    '            self.ig_badge.configure(text="Not connected", style="err")\n',
    '            self._toast("Instagram disconnected", "info")\n',
    '\n',
]

# Insert before _write_ui_proof
new_lines = new_lines[:write_ui_pos] + methods_code + new_lines[write_ui_pos:]

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)

print('Fixed indentation and added methods correctly')