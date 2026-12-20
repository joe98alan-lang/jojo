with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The finally blocks were inserted in the wrong place (before the return instead of after)
# Let me fix this by:
# 1. Removing the misplaced finally blocks
# 2. Adding them after the return statement

# Current state (lines 2066-2074):
# 2066:         finally:
# 2067:             pass
# 2068:     finally:
# 2069:         pass
# 2070:             return {"winner": _top[0] if _top else "",
# 2071:                     "candidates": _top, "file": _path, "version": _ver,
# 2072:                     "scores": _scores, "sidecar": _sidecar,
# 2073:                     "logged": _logged, "dissent": _dissent, "hold": _hold,
# 2074:                     "shorts_test": _shorts_test, "dialect": dialect}

# The return statement is at lines 2070-2074 (indices 2069-2073)
# The finally blocks should be AFTER line 2074 (index 2073)

# Remove the misplaced finally blocks (lines 2066-2069, indices 2065-2068)
new_lines = []
for i, line in enumerate(lines):
    if 2065 <= i <= 2068:  # Skip the misplaced finally blocks
        continue
    new_lines.append(line)

# Now add the finally blocks after the return statement
# Find the last line of the return statement (line with "dialect": dialect} at indent 20)
for i, line in enumerate(new_lines):
    if i > 2065 and '"dialect": dialect}' in line and line.strip().endswith('}'):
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