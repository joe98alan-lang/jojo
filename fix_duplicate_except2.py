with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Remove the duplicate except block at lines 2017-2022 (0-indexed: 2016-2021)
# The duplicate block is:
#             except BaseException as e:  # noqa: BLE001
#                 print(f"DEBUG: outer file write error: {e}", file=sys.stderr)
#                 raise
# 
#         # Arabic Shorts-first validation: test top 3 as Arabic Shorts
#         _shorts_test = {}
#         try:

new_lines = []
i = 0
while i < len(lines):
    if i == 2016 and 'except BaseException as e:  # noqa: BLE001' in lines[i]:
        # Skip the duplicate except block (lines 2017-2022, 0-indexed 2016-2021)
        # Skip 6 lines: except, print, raise, blank, comment, _shorts_test, try
        i += 7  # Skip 7 lines (except, print, raise, blank, comment, _shorts_test, try)
        continue
    new_lines.append(lines[i])
    i += 1

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed')