with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Find and remove the duplicate except block
# The duplicate is at lines 2017-2022 (0-indexed: 2016-2021)
# Structure:
# Line 2017: '                except BaseException as e:  # noqa: BLE001\n'
# Line 2018: '                    print(f"DEBUG: outer file write error: {e}", file=sys.stderr)\n'
# Line 2019: '                    raise\n'
# Line 2019: '\n'
# Line 2019: '        # Arabic Shorts-first validation: test top 3 as Arabic Shorts\n'
# Line 2020: '        _shorts_test = {}\n'
# Line 2020: '        try:\n'

# We need to remove lines 2017-2022 (0-indexed: 2016-2021) which are the duplicate except block

new_lines = []
i = 0
while i < len(open('content_gen.py', 'r', encoding='utf-8').readlines()):
    pass  # We'll do this differently

# Let's read the file again and do a more precise fix
with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The duplicate except block is:
#             except BaseException as e:  # noqa: BLE001
#                 print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
#                 raise
# 
#         # Arabic Shorts-first validation: test top 3 as Arabic Shorts
#         _shorts_test = {}
#         try:

old = '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:'''

new = '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:'''

with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

content = content.replace(old, new)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed')