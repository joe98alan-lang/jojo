import ast, re

src = open("app.py", encoding="utf-8").read()
lines = src.splitlines()
tree = ast.parse(src)

wanted = ["__init__", "_build_create", "_build_channel", "_refresh_dashboard",
          "_save_settings", "_restore_settings"]

out = ["### FILE START (lines 1-140)", "\n".join(lines[:140])]
found = []
for cls in tree.body:
    if isinstance(cls, ast.ClassDef) and cls.name == "Studio":
        for node in cls.body:
            if isinstance(node, ast.FunctionDef) and node.name in wanted:
                found.append(node.name)
                out.append(f"### {node.name} (lines {node.lineno}-{node.end_lineno})")
                out.append("\n".join(lines[node.lineno - 1:node.end_lineno]))

text = "\n\n".join(out)
text = re.sub(r"AIza[0-9A-Za-z_\-]{20,}", "XXXX", text)
text = re.sub(r"ya29\.[0-9A-Za-z_\-\.]{20,}", "XXXX", text)
text = re.sub(r"1//[0-9A-Za-z_\-]{20,}", "XXXX", text)
text = re.sub(r"""(?i)((?:token|secret|password|api_?key)\w*\s*=\s*)(["'])[^"']{8,}\2""", r"\1\2XXXX\2", text)

open("extract_for_claude.txt", "w", encoding="utf-8").write(text)
print("FOUND:", found)
print("MISSING:", [w for w in wanted if w not in found])
print("LINES IN OUTPUT FILE:", len(text.splitlines()))