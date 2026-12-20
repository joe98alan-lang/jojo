import subprocess, shutil

try:
    p = subprocess.run(["python", "app.py"], capture_output=True, text=True, timeout=20)
    out = "EXITED WITH CODE %s\n%s\n%s" % (p.returncode, p.stdout, p.stderr)
except subprocess.TimeoutExpired as e:
    so = e.stdout.decode(errors="ignore") if isinstance(e.stdout, bytes) else (e.stdout or "")
    se = e.stderr.decode(errors="ignore") if isinstance(e.stderr, bytes) else (e.stderr or "")
    out = "STILL RUNNING AFTER 20 SECONDS (no crash)\n%s\n%s" % (so, se)
open("run_error.txt", "w", encoding="utf-8").write(out)
shutil.copy("app.py", "app.py.patched_failed")
shutil.copy("app.py.bak_before_patch1", "app.py")
print(out[-3500:])
print("RESTORED: app.py is the original again.")