with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue: outer try block (line ~1983) doesn't have except/finally
# before the for loop at line ~2017. We need to wrap the for loop
# inside the outer try block and add an except/finally block.

# Let me do a precise fix by replacing the section from line 1983 (try:)
# to the end of the Arabic Shorts validation loop with proper structure.

with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The outer try starts at line 1983 (0-indexed: 1982)
# The for loop starts at line 2017 (0-indexed: 2016)
# We need to insert an except/finally block before the for loop,
# and indent the for loop to be inside the outer try block.

# Actually, the structure should be:
# try: (line 1983)
#   sidecar write
#   hook_choice write
#   Arabic Shorts loop
# except BaseException as e:
#   ...

# Currently the for loop is OUTSIDE the outer try block.
# We need to indent the for loop and add except/finally after it.

# Let me find the exact lines and do a targeted fix.
new_lines = []
with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find the line where the outer try block ends (before the for loop)
# The outer try starts at line 1983 (0-indexed: 1982)
# The for loop starts at line 2017 (0-indexed: 2016)

# We need to insert an except/finally block before the for loop,
# and indent the for loop to be inside the outer try block.

new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    # Check if we're at the for loop that's outside the try block
    if i == 2016 and '            for _c in _top3:' in lines[i]:
        # Before this for loop, we need to close the outer try block
        # But the outer try block should encompass the for loop
        # So we need to restructure: the for loop should be INSIDE the outer try
        # and we need to add except/finally after the loop
        
        # Actually, the structure should be:
        # try: (outer)
        #   sidecar write
        #   hook_choice write
        #   for loop (Arabic Shorts)
        # except BaseException as e:
        #   ...
        
        # Currently the for loop is at the same indentation as the outer try,
        # meaning it's outside the try block.
        # We need to indent the for loop and everything after it
        # to be inside the outer try block, and add except/finally.
        
        # This is complex. Let me do a more targeted fix.
        pass
    
    # For now, let me just add the missing except/finally block
    # before the for loop, and indent the for loop and following code.
    
    new_lines.append(line)
    i += 1

# This is getting too complex. Let me do a simpler approach:
# Just add the missing except/finally block before the for loop.

print("Manual fix needed - the structure is too complex for automated fix")