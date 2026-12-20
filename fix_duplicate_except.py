with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and remove the duplicate 'except BaseException as e:' block
# The duplicate is at lines 2017-2022 (0-indexed: 2016-2021)

new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    # Check for the duplicate except block at line 2017 (0-indexed: 2016)
    if i == 2016 and 'except BaseException as e:  # noqa: BLE001' in line and i > 2010:
        # Check if this is the duplicate (second) except block
        # Look ahead to see if this is the duplicate
        if i + 3 < len(lines) and 'print(f"DEBUG: outer file write error:' in lines[i+1] and 'raise' in lines[i+2]:
            # This is the duplicate except block - skip it and the next 2 lines
            i += 3  # Skip the duplicate except block (3 lines)
            continue
    new_lines.append(line)
    i += 1

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed')