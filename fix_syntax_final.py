with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue: outer try block (line ~1986) doesn't have except/finally
# before the for loop at line ~2017. The for loop is outside the try block.
# We need to:
# 1. Move the for loop inside the outer try block
# 2. Add an except/finally block after the loop

# Let me find the exact lines and do a precise fix
with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the outer try block start (line ~1986)
# Find the for loop start (~line 2017)
# Find the outer try's except blocks

outer_try_line = -1
for_loop_line = -1
outer_except1 = -1
outer_except2 = -1

for i, line in enumerate(lines):
    if '            try:' in line and i > 1980 and 'Write sidecar file' in lines[i+1] if i+1 < len(lines) else False:
        print(f'Outer try at line {i+1}')
    if 'for _c in _top3:' in line:
        print(f'For loop at line {i+1}')
    if 'except BaseException as e:  # noqa: BLE001' in line:
        if i+1 < len(lines) and 'file write error' in lines[i+1]:
            print(f'File write error except at line {i+1}')
        elif i+1 < len(lines) and 'outer file write error' in lines[i+1]:
            print(f'Outer file write error except at line {i+1}')
        elif 'hook_choice error' in lines[i+1] if i+1 < len(lines) else False:
            print(f'Hook choice error except at line {i+1}')
        else:
            print(f'Except at line {i+1}: {lines[i].strip()}')

print("Done scanning")