"""The copy he clicks must equal the code we changed.

Proven 2026-11-07: he said "after everything, jojo still stutters", and the
answer was not a new fix. The app his Desktop shortcut launches lives in
AppData/Local/Programs/JOJO Tesla, and sync_portable.py never listed that
folder -- its targets were the Desktop portables and the sale copies. So five
days of UI work landed everywhere except in front of him. Measured that night
before the fix: app_qt.py in his app dated 2026-11-02 against master
2026-11-05, 43 files differing, 50 missing outright, research_engine.py among
them -- which means the truth teeth he was told were installed could not even
import there.

This test is the reason it cannot happen again quietly: it compares the app on
his machine, file for file, against the code this tool is standing in. Offline,
writes nothing.
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append((name, detail))
        print(f"  FAIL {name} :: {detail}")
    else:
        print(f"  ok   {name}")


def md5(path):
    try:
        return hashlib.md5(open(path, "rb").read()).hexdigest()
    except Exception:
        return ""


HERE = os.path.dirname(os.path.abspath(__file__))

import sync_portable as S  # noqa: E402

# [1] the mechanism exists -- his own installed app is a sync target
check("sync_portable names his own installed copy",
      bool(getattr(S, "OWN_COPIES", [])), str(getattr(S, "OWN_COPIES", "MISSING")))

check("the Windows app folder is in that list",
      any("JOJO Tesla" in str(p) for p in S.OWN_COPIES),
      str([str(p) for p in S.OWN_COPIES])[:120])

# [2] an OWN copy keeps its keys. Sale copies get secrets quarantined on
# every sync; his own app holds his live channel credentials, and stripping
# them would log him out of his own product.
_src = open(os.path.join(HERE, "sync_portable.py"), encoding="utf-8").read()
check("the secret sweep is guarded by OWN_COPIES",
      "if dst not in OWN_COPIES:" in _src,
      "NEVER_SYNC deletion runs unguarded")

# [3] every declared payload file, not just the four files that once exposed
# the installed-copy drift. Voice references are part of the payload too.
payload = list(dict.fromkeys(list(S.SYNC_FILES) + list(S.TESLA_FILES)
                            + list(S.ICON_FILES)))
voice_dir = os.path.join(HERE, "assets", "voice_ref")
voice_names = sorted(name for name in os.listdir(voice_dir)
                     if name.endswith(".wav")) if os.path.isdir(voice_dir) else []
payload.extend("assets/voice_ref/" + name for name in voice_names)
missing_sources = [name for name in payload
                   if not os.path.isfile(os.path.join(HERE, name))]
check("every declared payload file exists in the source",
      not missing_sources, ", ".join(missing_sources))

targets = [p for p in (list(S.PORTABLES) + list(S.OWN_COPIES))
           if os.path.isdir(str(p))]
stale = []
secret_leaks = []
for dst in targets:
    label = os.path.basename(str(dst))
    for name in payload:
        a, b = os.path.join(HERE, name), os.path.join(str(dst), name)
        if not os.path.exists(b):
            stale.append(f"{label}/{name} ABSENT")
        elif md5(a) != md5(b):
            stale.append(f"{label}/{name}")
    copied_voices = sorted(name for name in os.listdir(
        os.path.join(str(dst), "assets", "voice_ref"))
        if name.endswith(".wav")) if os.path.isdir(
            os.path.join(str(dst), "assets", "voice_ref")) else []
    if copied_voices != voice_names:
        stale.append(f"{label}/assets/voice_ref set differs")
    if dst not in S.OWN_COPIES:
        secret_leaks.extend(f"{label}/{name}" for name in S.NEVER_SYNC
                            if os.path.exists(os.path.join(str(dst), name)))

detail = (f"{len(stale)} mismatch(es): " + ", ".join(stale[:12])
          + (" ..." if len(stale) > 12 else ""))
check("no copy is behind on any synced file", not stale, detail)
check("sale copies carry no live credential files",
      not secret_leaks, ", ".join(secret_leaks))
print(f"  compared {len(payload)} payload files across {len(targets)} copies")
if not targets:
    # Nothing installed next to this folder -- a bare checkout or a Mac. The
    # check above passed without measuring, so say so in the receipt rather
    # than letting a green line imply a synced machine.
    print("  note no copy is installed here; the comparison above was empty")

# [4] the file that broke this: a copy without research_engine.py cannot
# receipt a claim, and the gate reports "no promise-figures" instead of
# saying the module is missing.
for dst in targets:
    if "JOJO Tesla" not in str(dst):
        continue
    check("his installed app can import the research lane",
          os.path.exists(os.path.join(str(dst), "research_engine.py")),
          "quality_gate's receipt test silently degrades without it")

print()
if FAILS:
    print(f"{len(FAILS)} CHECK(S) FAILED")
    sys.exit(1)
print("ALL CHECKS PASS")
