with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Add _create_from_batch method and fix Channel v2 settings_section
# Find where to insert - after _add_to_batch

# Find the end of _add_to_batch method
insert_pos = -1
for i, line in enumerate(lines):
    if 'def _add_to_batch' in line:
        # Find the end of this method
        for j in range(i+1, len(lines)):
            if lines[j].strip().startswith('def ') or lines[j].strip().startswith('class '):
                insert_pos = j
                break
        break

if insert_pos != -1:
    new_methods = '''
    def _create_from_batch(self):
        """Create videos from the current batch queue."""
        try:
            batch_text = self.batch.get("1.0", "end-1c").strip()
            if not batch_text:
                self._toast("Batch is empty", "warning")
                return
            topics = [t.strip() for t in batch_text.split('\\n') if t.strip()]
            if topics:
                self.topic.delete(0, "end")
                self.topic.insert(0, topics[0])
                self._show_page("Make")
                self._toast(f"Starting creation of {len(topics)} videos", "info")
                self.run_pipeline()
            else:
                self._toast("No valid topics in batch", "warning")
        except Exception as e:
            self._toast(f"Create from batch failed: {e}", "error")

'''
    new_lines = lines[:insert_pos] + new_methods.splitlines(keepends=True) + lines[insert_pos:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print('Added _create_from_batch method')
else:
    print('Could not find insertion point')