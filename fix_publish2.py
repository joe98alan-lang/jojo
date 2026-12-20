with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Add _publish_now method before _build_channel_v2
insert_pos = -1
for i, line in enumerate(lines):
    if 'def _build_channel_v2' in line:
        insert_pos = i
        break

if insert_pos != -1:
    new_method = '''
    def _publish_now(self):
        """Publish a video immediately."""
        self._toast("Publish now not implemented yet", "info")

'''
    new_lines = lines[:insert_pos] + [new_method + '\n'] + lines[insert_pos:]
    with open('app.py', 'w', encoding='utf-8') as f:
        f.writelines(new_lines)
    print("Added _publish_now method")
else:
    print("Could not find _build_channel_v2")