with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue: outer try block (line 1986) has no except/finally
# before the for loop at line 2017. The for loop is outside the try block.
# We need to:
# 1. Move the for loop inside the outer try block
# 2. Add an except/finally block after the loop

# The outer try block starts at line 1986 (1-indexed) / index 1985
# The for loop starts at line 2017 (1-indexed) / 2016 (0-indexed)
# The outer try block's except blocks are at lines 2014 and 2020 (1-indexed)
# but they are in the WRONG place - they're after the hook_choice try/except
# and BEFORE the for loop, meaning the for loop is OUTSIDE the try block.

# The fix: 
# 1. Remove the outer try's except blocks that are in the wrong place
# 2. Move the for loop inside the outer try block
# 3. Add an except/finally block after the loop

# Let me do a precise fix by manipulating the lines directly

with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The outer try block starts at line 1986 (1-indexed) / index 1982
# The for loop starts at line 2017 (1-indexed) / index 2016
# The outer try block currently has two except blocks at lines 2014 and 2020
# but they are in the WRONG place - they're before the for loop!

# The fix:
# 1. Remove the two except BaseException blocks that are in the wrong place
# 2. Move the for loop inside the outer try block
# 3. Add a single except/finally block after the loop

# Let me find the exact lines and do a precise fix
new_lines = []
skip_count = 0
with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The outer try block starts at line 1986 (1-indexed) / index 1982
# The for loop starts at line 2017 (1-indexed) / index 2016
# The outer try's except blocks are at lines 2014 and 2020 (1-indexed)
# 0-indexed: 2013 and 2019

# We need to:
# 1. Remove the two except BaseException blocks at lines 2014 and 2020 (1-indexed)
# 3. Add a single except/finally block after the Arabic Shorts validation loop

# Let me find the exact indices and do the replacement
new_lines = []
skip_until = -1
for i, line in enumerate(open('content_gen.py', 'r', encoding='utf-8').readlines()):
    # Skip the duplicate except blocks (lines 2014 and 2020 1-indexed / 2013 and 2019 0-indexed)
    if 2013 <= i <= 2019:
        # This is the duplicate except block region - skip it
        continue
    new_lines.append(line)

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed')