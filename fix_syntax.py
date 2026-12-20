import py_compile, shutil, os, sys, subprocess, traceback, datetime, json, re

P = "app.py"
BAK = "app.py.bak_mockups_v2_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# Fix the syntax error in ideas_v2 - jlabel with textvariable
src = src.replace(
    'jlabel(bottombar, textvariable=self.topics_selected_var, "body").pack(side="left", padx=16, pady=12)',
    'jlabel(bottombar, "", "body", textvariable=self.topics_selected_var).pack(side="left", padx=16, pady=12)'
)

# Also fix any similar issues
src = src.replace(
    'jlabel(bottombar, textvariable=self.growth_selected_var, "body").pack(side="left", padx=16, pady=12)',
    'jlabel(bottombar, "", "body", textvariable=self.growth_selected_var).pack(side="left", padx=16, pady=12)'
)

# Also fix the jlabel calls that might have similar issues
# Find and fix any jlabel calls with textvariable as positional
import re
# Pattern: jlabel(parent, textvariable=..., "kind")
src = re.sub(r'jlabel\(([^,]+),\s*textvariable=([^,]+),\s*"([^"]+)"\)',
             r'jlabel(\1, "", "\3", textvariable=\2)', src)

# Also fix jlabel calls where text is empty string and kind is passed
# jlabel(parent, "", "kind", textvariable=...)
src = re.sub(r'jlabel\(([^,]+),\s*"([^"]*)",\s*"([^"]+)",\s*textvariable=([^)]+)\)',
             r'jlabel(\1, "\2", "\3", textvariable=\4)', src)

# Fix jlabel calls with textvariable and kind as positional
src = re.sub(r'jlabel\(([^,]+),\s*textvariable=([^,]+),\s*"([^"]+)"\)',
             r'jlabel(\1, "", "\3", textvariable=\2)', src)

# Save
with open(P, "w", encoding="utf-8") as f:
    f.write(open(P, encoding="utf-8").read().replace(
        'jlabel(bottombar, textvariable=self.topics_selected_var, "body").pack(side="left", padx=16, pady=12)',
        'jlabel(bottombar, "", "body", textvariable=self.topics_selected_var).pack(side="left", padx=16, pady=12)'
    ).replace(
        'jlabel(bottombar, textvariable=self.growth_selected_var, "body").pack(side="left", padx=16, pady=12)',
        'jlabel(bottombar, "", "body", textvariable=self.growth_selected_var).pack(side="left", padx=16, pady=12)'
    ))

print("Fixing syntax errors...")
with open(P, encoding="utf-8") as f:
    src = f.read()

# Fix all jlabel calls with textvariable
src = re.sub(r'jlabel\(([^,]+),\s*textvariable=([^,]+),\s*"([^"]+)"\)',
             r'jlabel(\1, "", "\3", textvariable=\2)', src)

with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("Fixed syntax errors. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy("app.py.bak_mockups_v2_20261019_043049", P)
    raise SystemExit(1)