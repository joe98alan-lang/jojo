"""Secret scan: key-shaped strings must never land in code. Placeholders
(PASTE_YOURS, example, test fixtures) are allowlisted by shape. Run:
python scan_secrets.py (exit 1 on hit). Never prints values."""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
PATS = [r"AKIA[0-9A-Z]{12,}", r"AIza[0-9A-Za-z\-_]{20,}",
        r"sk-(live|proj)-[0-9A-Za-z]{8,}", r"xox[bap]-[0-9A-Za-z-]+",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"GROQ_API_KEY\s*=\s*gsk_[0-9A-Za-z]{8,}",
        r"PEXELS_API_KEY\s*=\s*[0-9A-Za-z]{16,}",
        r"ELEVENLABS_API_KEY\s*=\s*[0-9a-z]{16,}",
        r"OPENAI_API_KEY\s*=\s*sk-[0-9A-Za-z]{8,}"]
ALLOW = ("paste_", "PASTE", "example", "placeholder", "xxx", "YOUR_KEY",
         "test_", "fixture", "abcdef", "1234567890abcdef")
SKIP_DIRS = (".git", "__pycache__", "node_modules", ".venv", "output",
             "assets")
SKIP_FILES = ("scan_secrets.py",)

hits = []
for root, dirs, files in os.walk(BASE):
    dirs[:] = [d for d in dirs if d not in SKIP_DIRS
               and not d.startswith(".")]
    for fn in files:
        if fn in SKIP_FILES or not fn.endswith((".py", ".json", ".md",
                                                ".txt", ".yaml", ".yml")):
            continue
        p = os.path.join(root, fn)
        try:
            if os.path.getsize(p) > 500000:
                continue
            s = open(p, encoding="utf-8", errors="replace").read()
        except Exception:
            continue
        for pat in PATS:
            for m in re.finditer(pat, s):
                v = m.group(0)
                if any(a in v for a in ALLOW):
                    continue
                hits.append(f"{os.path.relpath(p, BASE)}: "
                            f"{pat[:18]}... (redacted)")
                break
if hits:
    print("SECRET-SCAN FAIL:")
    for h in hits[:10]:
        print(" ", h)
    sys.exit(1)
print("secret-scan clean")
