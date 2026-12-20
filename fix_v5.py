with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The structure:
# Line 1870: try (indent 4) - FUNCTION LEVEL
# Line 1965: try (indent 8) - MAIN LOGIC TRY (MISSING EXCEPT/FINALLY!)
# Line 1970: try (indent 12) - closed at 1978
# Line 1986: try (indent 12) - OUTER TRY - closed at 2064
# Line 2066: return (indent 12) - inside try at line 1965
# Line 2071: except (indent 4) - I added this incorrectly

# Fix:
# 1. Remove the incorrect except at line 2071 (index 2070)
# 2. Add finally: pass at indent 8 for try at line 1965 (after line 2070)
# 3. Add finally: pass at indent 4 for function-level try at line 1870

# First, let's find the exact indices
# Line 2070 (index 2069) is the last line of the return statement
# Line 2071 (index 2070) is the incorrect except I added

new_lines = []
skip_next = False
for i, line in enumerate(lines):
    if skip_next:
        skip_next = False
        continue
    # Skip the incorrect except block I added (lines 2071-2072, indices 2070-2071)
    if i == 2070 and 'except Exception:  # noqa: BLE001' in line:
        skip_next = True  # Also skip the next line (the return)
        continue
    if i == 2071 and 'return {"winner": "", "candidates": [], "file": "", "version": 0, "dialect": dialect}' in line:
        continue
    new_lines.append(line)

# Now add the finally blocks
# After line 2070 (index 2069 in original, but indices shifted after removal)
# Find the last line of the return statement
for i, line in enumerate(new_lines):
    if i > 2060 and '"dialect": dialect}' in line and line.strip().endswith('}'):
        # This is the last line of the return statement
        # Add finally for try at line 1965 (indent 8)
        new_lines.insert(i + 1, '        finally:\n')
        new_lines.insert(i + 2, '            pass\n')
        # Add finally for function-level try at line 1870 (indent 4)
        new_lines.insert(i + 3, '    finally:\n')
        new_lines.insert(i + 4, '        pass\n')
        break

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed!')