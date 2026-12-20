with open('content_gen.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the main file write try/except structure
# The issue is: try block ends, then except, then another except, then print, then comment
# Need to remove the duplicate print and the extra except block

# Find the problematic section and fix it
lines = content.split('\n')
new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    # Check for the problematic pattern
    if 'print("DEBUG: main file written", file=sys.stderr)' in line and i > 0 and 'except Exception as e:' in lines[i+1]:
        # This is the duplicate print after the except block
        # Skip this line and the next except block
        new_lines.append(lines[i])  # keep the first print
        # Skip the next except block and the duplicate print
        i += 2  # skip the 'except Exception as e:' line
        i += 1  # skip the print line in except
        i += 1  # skip 'raise'
        i += 1  # skip the duplicate print
        continue
    new_lines.append(line)
    i += 1

content = '\n'.join(new_lines)
with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Fixed')