with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add Autopilot to nav items
old_nav = '''        for name, icon in (("Make", ""), ("Ideas", ""), ("Channel", ""),
                            ("Grow", ""), ("Crew", "")):'''

new_nav = '''        for name, icon in (("Make", ""), ("Ideas", ""), ("Channel", ""),
                            ("Grow", ""), ("Crew", ""), ("Autopilot", "")):'''

content = content.replace(old_nav, new_nav)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added Autopilot to nav')