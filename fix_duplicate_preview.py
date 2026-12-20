with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix duplicate Preview button
for i in range(len(lines)):
    if i > 5715 and 'jbtn(vrow, "Preview", "secondary", self.preview_voice, height=34).pack(side="left", padx=(8, 0))' in lines[i]:
        # Remove the duplicate line
        del lines[i]
        print(f"Removed duplicate Preview button at line {i+1}")
        break

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed duplicate Preview button")