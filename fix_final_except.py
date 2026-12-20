with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Remove the duplicate except block at lines 2017-2022 (0-indexed: 2016-2021)
# The duplicate block is 6 lines:
# Line 2017: '                except BaseException as e:  # noqa: BLE001\n'
# Line 2018: '                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)\n'
# Line 2019: '                raise\n'
# Line 2020: '\n'
# Line 2020: '        # Arabic Shorts-first validation: test top 3 as Arabic Shorts\n'
# Line 2020: '        _shorts_test = {}\n'
# Line 2021: '        try:\n'

# We need to remove lines 2017-2021 (0-indexed: 2016-2021) - 6 lines
# But keep the comment line and _shorts_test = {} and try:

new_lines = []
skip = False
for i, line in enumerate(open('content_gen.py', 'r', encoding='utf-8').readlines()):
    if i == 2016:  # Line 2017 (0-indexed 2016): '                except BaseException as e:  # noqa: BLE001\n'
        # Skip the duplicate except block (6 lines: except, print, raise, blank, comment, _shorts_test, try)
        # But we need to keep the comment and _shorts_test and try
        # Actually, let's just skip the duplicate except block (lines 2017-2021) and keep the rest
        pass  # We'll handle this differently
    # Actually, let me just write a more precise fix

# Let me write a simpler fix
import sys
with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# The duplicate except block is:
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

content = content.replace(
    '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:''',
    '''            except BaseException as e:  # noqa: BLE001
                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
                raise

        # Arabic Shorts-first validation: test top 3 as Arabic Shorts
        _shorts_test = {}
        try:''')

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed')