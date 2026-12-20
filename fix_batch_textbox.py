with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Fix the batch textbox - remove expand=True to prevent layout thrashing in scrollable frame
old_batch = '''        self.batch = ctk.CTkTextbox(f, font=("Segoe UI", 13))
        self.batch.pack(fill="both", expand=True, padx=10, pady=(0, 10))'''

new_batch = '''        self.batch = ctk.CTkTextbox(f, font=("Segoe UI", 13), height=200)
        self.batch.pack(fill="x", padx=10, pady=(0, 10))'''

content = open('app.py', 'r', encoding='utf-8').read()
content = content.replace(old_batch, new_batch)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)

print("Fixed batch textbox layout")