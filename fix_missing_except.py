with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue: outer try block (line ~1986) has NO except/finally block
# before the for loop at line ~2017.
# The structure is:
# Line 1986: try: (outer)
# Line 1988-1997: sidecar write
# Line 1997: print("DEBUG: sidecar written...")
# Line 1998: try: (hook_choice inner try)
# Line 2014: except BaseException as e: (hook_choice error handler)
# Line 2017: for _c in _top3:  <- OUTSIDE the outer try!
# Line 2033: try: (another try block)

# The fix: The outer try block needs an except/finally block
# that wraps the Arabic Shorts validation loop (line 2017).
# We need to:
# 1. Move the for loop inside the outer try block
# 2. Add an except/finally block after the loop

# Let me find the exact lines and do a precise fix
with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the outer try block start (line 1983 1-indexed / 1982 0-indexed)
# Find the for loop (line 2017)
# The outer try block ends BEFORE the for loop (missing except/finally)

# Let me find the exact line numbers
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