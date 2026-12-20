with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Remove wraplength from all jcheckbox calls since CTkCheckBox doesn't support it
content = content.replace(', wraplength=200', '')

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Removed wraplength from jcheckbox calls")