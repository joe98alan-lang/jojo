with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# The issue is an extra 'try:' at the Arabic Shorts validation level
# that doesn't have a matching 'except' or 'finally'
# Find and remove the unnecessary 'try:' line

# Find the line with '        try:' that comes after '_shorts_test = {}'
new_lines = []
skip_next = False
for i, line in enumerate(open('content_gen.py', 'r', encoding='utf-8').readlines()):
    if i > 2020 and '        try:' in line and '_shorts_test = {}' in lines[i-1]:
        # Skip this 'try:' line
        continue
    new_lines.append(line)

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed')