import os, sys, re, json, shutil, subprocess, datetime, py_compile, time
from collections import Counter

P = "app.py"
NOWIN = 0x08000000
TS = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
OUT = []

def say(*a):
    s = " ".join(str(x) for x in a)
    try:
        print(s, flush=True)
    except UnicodeEncodeError:
        print(s.encode('ascii', 'replace').decode('ascii'), flush=True)
    OUT.append(s)

def ps(cmd, timeout=90):
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=timeout,
                           creationflags=NOWIN, encoding="utf-8", errors="replace")
        return (r.stdout or "").strip()
    except Exception as e:
        return "ERR " + str(e)

def procs():
    raw = ps("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress")
    try:
        d = json.loads(raw)
    except Exception:
        return []
    return d if isinstance(d, list) else [d]

def find_orphans():
    allp = procs()
    by = {p["ProcessId"]: p for p in allp}
    anc, x = set(), os.getpid()
    while x in by and x not in anc:
        anc.add(x)
        x = by[x].get("ParentProcessId")
    names = [f.lower() for f in os.listdir(".") if f.lower().endswith(".py") and f.lower() != "recover.py"]
    hit = []
    for p in allp:
        if p["ProcessId"] in anc:
            continue
        n = (p.get("Name") or "").lower()
        c = (p.get("CommandLine") or "").lower()
        if n in ("python.exe", "pythonw.exe") and any(f in c for f in names):
            hit.append(p)
        elif n in ("ffmpeg.exe", "ffprobe.exe") and "yt_automation" in c:
            hit.append(p)
    return hit

def kill(pid):
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True, creationflags=NOWIN)

def show(p):
    say("  pid", p["ProcessId"], p.get("Name"), (p.get("CommandLine") or "")[:140])

def compiles():
    try:
        py_compile.compile(P, doraise=True)
        return True, ""
    except Exception as e:
        return False, str(e)[:300]

def test_run(secs=12):
    p = subprocess.Popen([sys.executable, P], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", creationflags=NOWIN)
    try:
        out, err = p.communicate(timeout=secs)
        crashed = True
    except subprocess.TimeoutExpired:
        kill(p.pid)
        try:
            out, err = p.communicate(timeout=10)
        except Exception:
            out, err = "", ""
        crashed = False
    bad = crashed or ("Traceback" in (err or ""))
    return (not bad), (err or "")[-600:]

say("== 1 BACKGROUND PROCESSES ==")
hit = find_orphans()
say("project python/ffmpeg processes found:", len(hit))
for p in hit:
    show(p)
    kill(p["ProcessId"])
time.sleep(2)
say("still running after kill:", len(find_orphans()))
say("top CPU right now:")
say(ps("Get-Process | Sort-Object CPU -Descending | Select-Object -First 8 Name,Id,@{n='CPUsec';e={[int]$_.CPU}},@{n='MB';e={[int]($_.WorkingSet64/1MB)}} | Format-Table -AutoSize | Out-String"))
say("scheduled tasks pointing at this project (REPORT ONLY, nothing changed):")
say(ps(r"""Get-ScheduledTask | Where-Object { (($_.Actions | ForEach-Object { $_.Execute + ' ' + $_.Arguments }) -join ' ') -match 'yt_automation|app\.py' } | Select-Object -ExpandProperty TaskName | Out-String""") or "none")
say("startup folder and Run key entries (REPORT ONLY):")
say(ps(r"""Get-ChildItem "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup" | Select-Object -ExpandProperty Name | Out-String""") or "none")
say(ps(r"""(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' | Format-List | Out-String) -split "`n" | Where-Object { $_ -match 'yt_automation|app\.py|jojo' } | Out-String""") or "none")

say("== 2 RESTORE WORKING APP ==")
broken = "app.py.broken_" + TS
shutil.copy(P, broken)
say("current app.py saved as", broken, os.path.getsize(P), "bytes")
cands = ["app.py.bak_mockups_20261019_041959", "app.py.bak_final", "app.py.bak_before_patch2"]
restored = None
for c in cands:
    if not os.path.exists(c):
        say(c, "-> missing")
        continue
    txt = open(c, encoding="utf-8", errors="replace").read()
    if "_build_create_v2" in txt:
        say(c, "-> skipped (contains the redesign)")
        continue
    shutil.copy(c, P)
    ok, e = compiles()
    if not ok:
        say(c, "-> compile failed:", e)
        continue
    ok, err = test_run(12)
    say(c, "-> run test:", "OK" if ok else "FAILED " + err[-300:])
    if ok:
        restored = c
        break
if not restored:
    shutil.copy(broken, P)
    say("NO CANDIDATE WORKED. The broken app.py was put back. Nothing else was changed.")

SNIP = '''# --- hide console windows for every subprocess (Windows) ---
import subprocess as _jsp, sys as _jsys
if _jsys.platform == "win32" and not getattr(_jsp, "_jojo_nowin", False):
    _jsp._jojo_nowin = True
    _jorig = _jsp.Popen.__init__
    def _jpopen(self, *a, **k):
        k["creationflags"] = k.get("creationflags", 0) | 0x08000000
        _jorig(self, *a, **k)
    _jsp.Popen.__init__ = _jpopen
# --- end ---'''

if restored:
    say("== 3 HIDE POP-UP CONSOLE WINDOWS ==")
    base = open(P, encoding="utf-8").read()
    if "_jojo_nowin" in base:
        say("already present, skipped")
    else:
        lines = base.split("\n")
        idx = next((i for i, l in enumerate(lines) if re.match(r"^(import|from)\s+customtkinter", l)), None)
        if idx is None:
            say("customtkinter import line not found, skipped")
        else:
            lines[idx + 1:idx + 1] = SNIP.split("\n")
            open(P, "w", encoding="utf-8").write("\n".join(lines))
            ok, e = compiles()
            if ok:
                ok, err = test_run(12)
            else:
                err = e
            if ok:
                say("applied and tested OK")
            else:
                shutil.copy(restored, P)
                say("FAILED, rolled back:", err[-300:])

say("== 4 FACTS FOR THE NEXT PATCH (read-only) ==")
src = open(P, encoding="utf-8", errors="replace").read()
L = src.split("\n")
say("lines:", len(L), "| bytes:", len(src.encode("utf-8")))
cols = Counter(m.upper() for m in re.findall(r"#[0-9A-Fa-f]{6}\b", src))
say("top colors:", ", ".join(k + "x" + str(v) for k, v in cols.most_common(30)))
i = next((n for n, l in enumerate(L) if '"Ideas"' in l and '"Make"' in l), None)
say("code around the first line containing both Make and Ideas:")
if i is not None:
    for n in range(max(0, i - 3), min(len(L), i + 10)):
        line = L[n][:150]
        try:
            say("  %d: %s" % (n + 1, line))
        except UnicodeEncodeError:
            say("  %d: %s" % (n + 1, line.encode('ascii', 'replace').decode('ascii')))
say("page builders:", ", ".join("%s@%d" % (m.group(1), n + 1) for n, l in enumerate(L) for m in [re.match(r"\s*def (_build_\w+)", l)] if m))

def lines_where(title, pred, limit=12):
    say(title)
    c = 0
    for n, l in enumerate(L):
        if pred(l):
            line = l.strip()[:120]
            try:
                say("  %d: %s" % (n + 1, line))
            except UnicodeEncodeError:
                say("  %d: %s" % (n + 1, line.encode('ascii', 'replace').decode('ascii')))
            c += 1
            if c >= limit:
                break

def fast_after(l):
    m = re.search(r"\.after\(\s*(\d+)\s*,", l)
    return bool(m) and int(m.group(1)) < 1000

lines_where("after() calls under 1000 ms (possible polling):", fast_after, 15)
say("while True:", sum("while True" in l for l in L), "| time.sleep:", src.count("time.sleep("), "| Thread starts:", src.count("threading.Thread("), "| subprocess uses:", src.count("subprocess."))
lines_where("Thread lines:", lambda l: "threading.Thread(" in l, 10)
lines_where("subprocess lines:", lambda l: "subprocess." in l, 10)

say("== 5 PROCESSES LEFT AFTER THE TEST RUNS ==")
left = find_orphans()
say("count:", len(left))
for p in left:
    show(p)
    kill(p["ProcessId"])

say("== RESULT ==")
say("RESTORED FROM:", restored or "NONE (broken file put back)")
say("broken copy kept as:", broken)
open("recovery_report.txt", "w", encoding="utf-8").write("\n".join(OUT))