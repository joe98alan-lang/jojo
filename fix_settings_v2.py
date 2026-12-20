with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the Settings v2 builder - replace the test connection buttons with stub handlers
# Line 5562: jbtn(ig_btns, "Test connection", "secondary", self._test_ig_connection).pack(side="left", padx=8)
# Line 5580: jbtn(ai_grid, "Test key", "secondary", self._test_ai_key).grid(row=0, column=2, padx=8)

# Find and fix the test connection button
for i, line in enumerate(lines):
    if 'self._test_ig_connection' in line and 'jbtn' in line:
        lines[i] = line.replace('self._test_ig_connection', 'lambda: self._toast("IG test not implemented", "info")')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

# Fix the test AI key button
for i, line in enumerate(lines):
    if 'self._test_ai_key' in line and 'jbtn' in line:
        lines[i] = line.replace('self._test_ai_key', 'lambda: self._toast("AI key test not implemented", "info")')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed Settings v2 test buttons")