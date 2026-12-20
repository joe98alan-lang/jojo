with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Remove the duplicate except block at lines 2017-2022 (1-indexed)
# 0-indexed: 2016-2021 (6 lines)
# Line 2017: '                except BaseException as e:  # noqa: BLE001\n'
# Line 2018: '                print(f"DEBUG: outer file write error: {e}", file=sys.stderr)\n'
# Line 2019: '                raise\n'
# Line 2020: '\n'
# Line 2020: '        # Arabic Shorts-first validation: test top 3 as Arabic Shorts\n'
# Line 2021: '        _shorts_test = {}\n'
# Line 2021: '        try:\n'

new_lines = []
for i, line in enumerate(open('content_gen.py', 'r', encoding='utf-8').readlines()):
    # Skip lines 2017-2022 (1-indexed) = indices 2016-2021 (0-indexed)
    if 2016 <= i <= 2021:
        continue
    new_lines.append(line)

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed')