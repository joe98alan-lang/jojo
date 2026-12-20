with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the trace_add callback to use self._build_settings_content()
old_trace = 'self.settings_section.trace_add("write", lambda *a: _build_settings_content())'
new_trace = 'self.settings_section.trace_add("write", lambda *a: self._build_settings_content())'

content = content.replace(old_trace, new_trace)

# Also fix the direct call
old_call = '_build_settings_content()\n        def _build_accounts_section(self):'
new_call = 'self._build_settings_content()\n    def _build_accounts_section(self):'

content = content.replace(old_call, new_call)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed _build_settings_content calls")