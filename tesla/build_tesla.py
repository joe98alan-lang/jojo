"""Build the Tesla edition: one .exe a buyer double-clicks, no Python needed
to make it.

    python tesla/build_tesla.py            build + verify
    python tesla/build_tesla.py --install-test
                                          also silent-install to a temp
                                          folder, launch, uninstall

Why an exe around source instead of a frozen binary: the pipeline drags in
torch/transformers/customtkinter and downloads its voice model on first run.
Freezing that with PyInstaller (not installed here, and the laptop has 4 GB
of VRAM to re-download against) produces a 3 GB flaky artifact. The installer
produces what every real Windows app produces: a Start Menu entry, an icon,
an Add/Remove Programs row, and a program that opens when clicked. The buyer
supplies Python, the way a buyer of a Node app supplies Node.

The payload zip is the buyer-safe file list from sync_portable.py, screened
for secrets before it is allowed anywhere near the exe. A build that finds a
key does not warn -- it stops.
"""
import argparse
import ast
import datetime
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from sync_portable import (BUYER_EXCLUDE, ICON_FILES, NEVER_SYNC, SYNC_FILES,
                           TESLA_FILES)  # noqa: E402
from ship_guard import (PORTABLE_VERSION, ShipGuardError,
                        add_owner_override_argument, assert_receipt_current,
                        require_green_suite)  # noqa: E402

TESLA = BASE / "tesla"
BUILD = TESLA / "build"
DIST = TESLA / "dist"
VERSION = PORTABLE_VERSION
CSC = r"C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe"
EXE_NAME = "JOJO-Tesla-Setup.exe"

# Never in a payload, whatever the allowlist says. The voiceprint wav is the
# owner's biometric; output/ is his channel's unfinished work. Matched per
# path component, so ".env.example" ships and ".env" never does.
BLACKLIST_NAMES = set(n.lower() for n in NEVER_SYNC) | {
    "payload.zip", "token.json", "voice_ref", "output", "models",
    "__pycache__", ".git", "venv", ".venv", "credentials.json",
}
BLACKLIST_SUFFIX = (".pem", ".p12", ".key", ".pfx")
BLACKLIST_SUBSTR = ("client_secret", "private_key", "id_rsa")

# Real key shapes seen in this project's .env and Google files. Matched
# against file text, not filenames: a secret's name is not its tell.
SECRET_PATTERNS = [
    ("google api key", re.compile(r"AIza[0-9A-Za-z_\-]{25,}")),
    ("google oauth client secret", re.compile(r"GOCSPX-[0-9A-Za-z_\-]{10,}")),
    ("google access/refresh token", re.compile(r"ya29\.[0-9A-Za-z_\-]{20,}")),
    ("groq/openai/elevenlabs key", re.compile(r"sk-[A-Za-z0-9_\-]{16,}")),
    ("huggingface token", re.compile(r"hf_[0-9A-Za-z]{20,}")),
    ("jwt-ish bearer token", re.compile(r"eyJ[0-9A-Za-z_\-]{24,}\.")),
    ("private key block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    # Shape of the password the portal leaked in chat, NOT the string
    # itself: a scanner that contains the secret it hunts ships the secret.
    ("burned portal password",
     re.compile(r"JOJO\d{4}[^A-Za-z0-9\s]{1,2}\d{1,3}")),
]
# A line like SOME_API_KEY = "abc..." with a value that is not a placeholder.
ASSIGNMENT = re.compile(
    r"^[+\s]*(?:os\.environ(?:\.get)?\s*\(\s*[\"']|[A-Z_]*(?:KEY|TOKEN|"
    r"SECRET|PASS|PASSWORD)[A-Z_]*\s*=\s*)[" r"']?([A-Za-z0-9_\-]{22,})['\"]",
    re.MULTILINE)
PLACEHOLDER = re.compile(r"(your|xxx|replace|example|changeme|placeholder|"
                         r"<|\.{3,})", re.IGNORECASE)


def fail(msg):
    print("BUILD ABORTED: " + msg)
    sys.exit(1)


def _blocked(rel):
    """The path component that keeps this name out of a buyer's machine."""
    for p in [q.lower() for q in Path(rel).parts]:
        if (p in BLACKLIST_NAMES or p.endswith(BLACKLIST_SUFFIX)
                or any(s in p for s in BLACKLIST_SUBSTR)):
            return p
    return None


def collect():
    """The files that ship, as (source path, arcname) pairs.

    An allowlist entry whose path is blocked travels to the owner's copies but
    not into a payload, and only when sync_portable.BUYER_EXCLUDE names it
    file for file. A wildcard would be a door: the day someone adds
    output/.forge/diet_top10.json -- his unpublished shelf -- to SYNC_FILES,
    the build has to say no, not quietly drop it.
    """
    wanted = list(SYNC_FILES) + list(ICON_FILES) + list(TESLA_FILES)
    exclude = list(BUYER_EXCLUDE)
    for rel in exclude:
        if rel not in wanted:
            fail(f"BUYER_EXCLUDE names {rel}, which no allowlist ships")
        if not _blocked(rel):
            fail(f"BUYER_EXCLUDE drops {rel}, which the blacklist does not "
                 f"block -- exclusions are for blocked files only")
    out = []
    for rel in wanted:
        bad = _blocked(rel)
        if bad:
            if rel in exclude:
                print(f"   not in payload (dev tool, blocked by '{bad}'): {rel}")
                continue
            fail("the allowlist itself contains a blocked name: " + rel)
        src = BASE / rel
        if not src.exists():
            fail("missing from the master copy: " + rel)
        out.append((src, rel.replace("\\", "/")))
    return out


def screen(pairs):
    """Stop the build if any secret shape is inside anything about to ship."""
    hits = []
    for src, rel in pairs:
        if src.suffix.lower() not in (".py", ".txt", ".md", ".json",
                                      ".example", ".env", ".html", ""):
            continue
        try:
            text = src.read_text(encoding="utf-8", errors="ignore")
        except Exception as e:
            fail("cannot read " + rel + ": " + str(e))
            continue
        for label, pat in SECRET_PATTERNS:
            m = pat.search(text)
            if m:
                line = text[:m.start()].count("\n") + 1
                hits.append((rel, line, label, m.group(0)[:12] + "..."))
        for m in ASSIGNMENT.finditer(text):
            val = m.group(1)
            if PLACEHOLDER.search(val) or len(val) < 22:
                continue
            hits.append((rel, text[:m.start()].count("\n") + 1,
                         "long literal assigned to a key-shaped name",
                         val[:10] + "..."))
    if hits:
        print("SCREEN FAILED -- these would have shipped:")
        for rel, line, label, sample in hits:
            print("  " + rel + ":" + str(line) + "  " + label + "  " + sample)
        fail("a secret is in the payload")
    return len(pairs)


def check_imports(pairs):
    """Every module the payload's code imports must be present in the payload,
    in the standard library, or named by requirements.txt.

    Portables have crashed with ModuleNotFoundError twice (protocol note in
    sync_portable.py), and the fix each time was "add the file that was
    forgotten". An installer is a worse place for that bug: the buyer cannot
    add a file they were never given.
    """
    shipped = {Path(rel).stem for src, rel in pairs if rel.endswith(".py")}
    third = set()
    req = BASE / "requirements.txt"
    if req.exists():
        for ln in req.read_text(encoding="utf-8", errors="ignore").splitlines():
            ln = ln.split("#")[0].strip()
            m = re.match(r"([A-Za-z0-9_.\-]+)", ln)
            if m:
                third.add(m.group(1).lower().replace("-", "_"))
    # Package name != import name, for the ones this project actually uses.
    # The three at the end were measured on 2026-12-15 rather than assumed, after
    # this check blocked an installer rebuild: requirements.txt names a
    # DISTRIBUTION and the import names a MODULE inside it, so each entry here had
    # to be traceable to a line above it. PySide6 -> PySide6-Essentials ->
    # "shiboken6==6.12.0"; moviepy -> "imageio_ffmpeg>=0.2.0"; transformers ->
    # "huggingface-hub<2.0,>=1.5.0" -- read out of the installed metadata with
    # importlib.metadata.packages_distributions() and .requires(). pytest is
    # deliberately NOT here: nothing in requirements.txt pulls it, so a test that
    # needs it must guard the import and skip out loud.
    third |= {"pil", "pillow", "cv2", "sklearn", "fitz", "google",
              "googleapiclient", "win32api", "win32con", "win32gui",
              "win32process", "pythoncom", "winreg", "pystray", "plyer",
              "windnd", "kokoro_onnx", "dotenv", "setuptools",
              "pkg_resources", "pip", "torch", "transformers", "typing",
              "shiboken6", "imageio_ffmpeg", "huggingface_hub"}
    std = set(sys.stdlib_module_names)
    local = {p.stem for p in BASE.glob("*.py")} | {
        p.name for p in (BASE / "assets").glob("*") if p.is_dir()}
    missing = {}
    outside = {}
    # AST, not a regex over the text. A regex read "(lazy) import openai" in a
    # docstring and "from faster_whisper import" in a comment as real
    # dependencies, so the warning named six packages the app never loads and
    # a buyer-facing report of "not in requirements.txt" stopped meaning
    # anything. Names are now taken from the import statements that exist.
    for src, rel in pairs:
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse(src.read_text(encoding="utf-8", errors="replace"),
                             filename=rel)
        except SyntaxError:
            continue
        roots = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots.add((node.module or "").split(".")[0])
        # Which of those sit inside a try: an import a missing package cannot
        # break, because the code around it already decided what to do.
        guarded = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Try):
                for inner in ast.walk(node):
                    if isinstance(inner, (ast.Import, ast.ImportFrom)):
                        guarded |= ({a.name.split(".")[0]
                                     for a in inner.names}
                                    if isinstance(inner, ast.Import) else
                                    {(inner.module or "").split(".")[0]})
        for root in sorted(roots):
            if not root or root in std or root == "__future__":
                continue
            if root in shipped:
                continue
            if root in local:
                missing.setdefault(root, []).append(rel)
            elif (BASE / (root + ".py")).exists() or (BASE / root).is_dir():
                missing.setdefault(root, []).append(rel)
            else:
                slot = outside.setdefault(root, [[], []])
                slot[0 if root in guarded else 1].append(rel)
    if missing:
        print("PAYLOAD INCOMPLETE -- code imports files that are not in it:")
        for mod in sorted(missing):
            print("  " + mod + ".py  (needed by " +
                  ", ".join(sorted(set(missing[mod]))[:3]) + ")")
        fail("a buyer would hit ModuleNotFoundError")
    # Third-party names requirements.txt never mentions split two ways. Inside
    # a try, a missing package costs one feature and says so -- worth naming,
    # not worth stopping a build for. Outside a try, it is an ImportError in
    # front of a buyer, so it stops the build.
    unknown = sorted(m for m in outside
                     if m.lower() not in third and not m.startswith("_"))
    bare = [m for m in unknown if outside[m][1]]
    if bare:
        print("REQUIREMENTS INCOMPLETE -- imported with no try and no entry:")
        for mod in bare:
            print("  %-18s in %s" % (mod + ".py",
                                     ", ".join(sorted(set(outside[mod][1]))[:3])))
        fail("a buyer without this package gets a crash, not a degraded feature")
    if unknown:
        print("import check: local modules all ship; optional (guarded) " +
              "packages not in requirements.txt: " + ", ".join(unknown))
    else:
        print("import check: every imported module ships or is in requirements")


def check_docs(pairs):
    """Every document or asset the shipped code names must be in the payload.

    An import is caught by check_imports; a filename inside a string is not,
    and this project reads its look-and-feel and its help text that way.
    assets/nova-theme.json was missing for a full build: the app booted,
    customtkinter served its stock blue theme, and nothing anywhere reported a
    problem until the install's own widget audit counted 439 off-palette
    colours. A tooltip that promises docs/KEY-SETUP.md to a buyer who was
    never handed it is the same bug with words instead of colours.
    """
    import ast
    shipped = {rel for _src, rel in pairs}
    want = re.compile(r"^(docs|assets)/[A-Za-z0-9_\-./]+$|^[A-Z][A-Z0-9_]*\.md$")
    missing = {}
    unpromised = {}
    # Files that exist because the app made them on this machine. Naming one
    # in shipped code is not a promise to ship it: run_error.txt is the crash
    # log the launcher writes next to the app, and assets/audio/music.json is
    # the ledger of the music beds create_placeholder_audio() synthesises on
    # the first render. Both hold this machine's absolute paths, so packing
    # them would hand a buyer a manifest of files they do not have.
    runtime_named = {"run_error.txt", "assets/audio/music.json"}
    for src, rel in pairs:
        if not rel.endswith(".py"):
            continue
        try:
            tree = ast.parse(src.read_text(encoding="utf-8", errors="replace"),
                             filename=rel)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Constant)
                    and isinstance(node.value, str)):
                continue
            v = node.value.strip().lstrip("./")
            if not want.match(v) or "*" in v or "{" in v:
                continue
            if v in runtime_named:
                continue
            if (BASE / v).is_dir():
                continue  # the pipeline creates its own folders
            if (BASE / v).is_file():
                if v not in shipped:
                    missing.setdefault(v, []).append(rel)  # exists, not packed
            elif v.startswith("docs/"):
                # A help document the interface points at, in a copy that has
                # no such file: the reader is sent somewhere that is not there.
                unpromised.setdefault(v, []).append(rel)
    # Prose makes promises too. LICENSE-BUYER.txt tells the buyer to read
    # THIRD-PARTY-NOTICES and docs/PRIVACY.html; if either were absent the
    # licence would be pointing at a document that does not exist, which is
    # exactly the mistake the hand-typed notices already made.
    root_files = sorted({p.name for p in BASE.iterdir()
                         if p.is_file() and p.suffix in ("", ".txt", ".md")},
                        key=len, reverse=True)
    named = re.compile(r"(?:docs|assets)/[A-Za-z0-9_.\-]+")
    for src, rel in pairs:
        if not rel.endswith((".txt", ".md", ".html")):
            continue
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for v in set(named.findall(text)):
            if v in runtime_named:
                continue
            if (BASE / v).is_dir():
                continue
            if (BASE / v).is_file():
                if v not in shipped:
                    missing.setdefault(v, []).append(rel)
            elif v.startswith("docs/"):
                unpromised.setdefault(v, []).append(rel)
        for name in root_files:
            if name == rel or not re.search(r"\b" + re.escape(name) + r"\b",
                                            text):
                continue
            if name in runtime_named:
                continue
            if name not in shipped:
                missing.setdefault(name, []).append(rel)
    if missing or unpromised:
        print("PAYLOAD INCOMPLETE -- shipped code or paperwork names files "
              "that are not in it:")
        for name in sorted(set(missing) | set(unpromised)):
            who = ", ".join(sorted(set((missing.get(name)
                                        or unpromised.get(name))[:3])))
            print("  %-34s named by %s" % (name, who))
        fail("the app promises a document or an asset the buyer never receives")
    print("doc/asset check: every file named in shipped code travels with it")


def make_payload(pairs, receipt):
    if (not receipt or receipt.get("verdict") not in ("green", "override")
            or not receipt.get("receipt_sha256")):
        fail("a payload requires a receipted green/owner-override suite")
    assert_receipt_current(receipt)
    BUILD.mkdir(parents=True, exist_ok=True)
    zip_path = BUILD / "payload.zip"
    if zip_path.exists():
        zip_path.unlink()
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    note = (
        "JOJO TESLA " + VERSION + "\n"
        "built " + stamp + "\n"
        "files in this payload: " + str(len(pairs)) + "\n"
        "\n"
        "This is the installed application. To start it, use the\n"
        "'JOJO Tesla' shortcut in your Start Menu or on the desktop.\n"
        "To move it or remove it, use Windows Settings > Apps.\n"
        "\n"
        "Your API keys live in .env next to these files. The installer\n"
        "created that file empty from .env.example -- open it in Notepad,\n"
        "paste your own keys, save, and start the app again.\n"
        "Suite verdict: " + receipt["verdict"] + "\n"
        "Owner override: " + str(bool(receipt.get("owner_override"))) + "\n"
        "Guard receipt SHA-256: " + receipt["receipt_sha256"] + "\n"
    )
    with zipfile.ZipFile(str(zip_path), "w", zipfile.ZIP_DEFLATED) as z:
        for src, rel in pairs:
            z.write(str(src), rel)
        z.writestr("TESLA-BUILD.txt", note)
        # The installer extracts every zip entry, so the buyer artifact carries
        # the same durable verdict that authorized its build.
        z.writestr("SHIP-GUARD-RECEIPT.json",
                   json.dumps(receipt, indent=2, sort_keys=True) + "\n")
    return zip_path


def compile_exe(zip_path):
    DIST.mkdir(parents=True, exist_ok=True)
    exe = DIST / EXE_NAME
    # Not Path.with_suffix: on "JOJO-Tesla-Setup-1.1.0" it treats ".0" as the
    # extension and replaces it, shipping the buyer a file called
    # JOJO-Tesla-Setup-1.1.exe for a build the app itself reports as 1.1.0.
    out_name = DIST / ("JOJO-Tesla-Setup-" + VERSION + ".exe")
    for p in (exe, out_name):
        if p.exists():
            try:
                p.unlink()
            except Exception:
                fail("cannot overwrite " + p.name +
                     " (it is running -- close it first)")
    icon = BASE / "assets" / "app.ico"
    # TeslaSetup.cs is a template: the version it reports to Windows Add/Remove
    # Programs and to the exe's own file properties comes from VERSION here, so
    # there is exactly one number to bump and no way to ship an exe that
    # disagrees with the payload stamp it writes into TESLA-BUILD.txt.
    src = (TESLA / "TeslaSetup.cs").read_text(encoding="utf-8")
    for token in ("__TESLA_VERSION__", "__TESLA_ASSEMBLY_VERSION__"):
        if token not in src:
            fail("TeslaSetup.cs no longer carries " + token)
    src = (src.replace("__TESLA_VERSION__", VERSION)
              .replace("__TESLA_ASSEMBLY_VERSION__", VERSION + ".0"))
    gen = BUILD / "TeslaSetup.gen.cs"
    BUILD.mkdir(parents=True, exist_ok=True)
    gen.write_text(src, encoding="utf-8")
    args = [CSC, "-nologo", "-target:winexe",
            "-out:" + str(out_name),
            "-resource:" + str(zip_path) + ",PAYLOAD",
            "-r:System.dll", "-r:System.Core.dll", "-r:System.Drawing.dll",
            "-r:System.Windows.Forms.dll", "-r:System.IO.Compression.dll",
            "-r:System.IO.Compression.FileSystem.dll",
            "-r:Microsoft.CSharp.dll",
            str(gen)]
    if icon.exists():
        args.insert(4, "-win32icon:" + str(icon))
    r = subprocess.run(args, capture_output=True, text=True)
    print((r.stdout or "").strip())
    if (r.stderr or "").strip():
        print(r.stderr.strip())
    if r.returncode != 0 or not out_name.exists():
        fail("csc.exe returned " + str(r.returncode))
    try:
        import shutil
        shutil.copy2(str(out_name), str(exe))
    except Exception as e:
        print("WARN: stable-name copy failed: " + str(e))
    return exe


def run_exe(exe, *flags):
    p = subprocess.run([str(exe)] + list(flags), capture_output=True,
                       text=True, timeout=900)
    for s in (p.stdout, p.stderr):
        if s and s.strip():
            print(s.strip())
    return p


def _windows_titled(needle="JOJO Studio", timeout=0):
    """Every visible window whose title contains needle, as [(hwnd, pid, title)]."""
    import ctypes
    from ctypes import wintypes
    import time
    user32 = ctypes.windll.user32
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def _each(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        if needle in buf.value:
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            found.append((hwnd, pid.value, buf.value))
        return True

    deadline = time.time() + timeout
    while True:
        found.clear()
        user32.EnumWindows(_each, 0)
        if found or time.time() >= deadline:
            return list(found)
        time.sleep(1)


def _descendant_pids(root_pid):
    """Pids of processes whose parent is root_pid -- the app pythonw the
    launcher starts, which is what actually owns the window."""
    try:
        q = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-CimInstance Win32_Process -Filter "
             "\"ParentProcessId=%d\" | ForEach-Object ProcessId" % root_pid],
            capture_output=True, text=True, timeout=60)
        return {int(x) for x in q.stdout.split() if x.strip().isdigit()}
    except Exception:
        return set()


def _dump(path, label, n=12):
    p = Path(path)
    if not p.exists():
        return
    lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
    print("   " + label + " (" + p.name + "):")
    for ln in lines[-n:]:
        print("   " + ln)


def launch_proof(target):
    """Start the installed app exactly as the shortcut does, then audit what
    it paints.

    Files on disk only prove what was packed. This proves the pack runs: the
    window must appear, and the live widget tree must ask for nothing outside
    theme.py. Proven necessary -- an install cleared every file check while
    its own button helper fell back to customtkinter's stock blue, and five
    blue pills shipped on a dark Make page.

    The window is only accepted when it belongs to a process this check
    started. Without that rule the proof passed against the owner's running
    copy, which carries the same title, while the install it was supposed to
    be testing had already died.
    """
    import time
    exe = target / "JOJO-Tesla.exe"
    errfile = target / "launch_stderr.txt"
    before = {w[1] for w in _windows_titled()}
    env = dict(os.environ, JOJO_TESLA_QUIET="1", PYTHONIOENCODING="utf-8")
    with open(errfile, "w", encoding="utf-8") as fh:
        p = subprocess.Popen([str(exe), "--run"], cwd=str(target), env=env,
                             stdout=subprocess.DEVNULL, stderr=fh)
    win = None
    deadline = time.time() + 120
    while time.time() < deadline:
        kids = _descendant_pids(p.pid) | {p.pid}
        fresh = [w for w in _windows_titled()
                 if w[1] in kids and w[1] not in before]
        if fresh:
            win = fresh[0]
            break
        if p.poll() is not None and not kids:
            break
        time.sleep(1)
    if win is None:
        print("FAIL: the installed app never opened a window of its own")
        _dump(errfile, "what the launcher reported")
        _dump(target / "run_error.txt", "the app's own crash log")
        _dump(Path(os.environ.get("LOCALAPPDATA", "")) / "JOJO" / "tesla.log",
              "tail of the launcher log")
        return False
    print("launch PASS: window %r (pid %d), started by this build"
          % (win[2], win[1]))
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(win[1])],
                   capture_output=True)
    try:
        p.wait(timeout=20)
    except Exception:
        p.kill()
    # The same audits, run from inside the install, so the artifact a buyer
    # receives is what gets measured.
    for script, marker, why in (
            ("test_palette.py", "PALETTE AUDIT",
             "does not paint in the shipped palette"),
            ("test_pages.py", "PAGE AUDIT",
             "draws more than one page frame at once")):
        q = subprocess.run([sys.executable, script], cwd=str(target),
                           capture_output=True, text=True, timeout=900)
        out = (q.stdout or "") + (q.stderr or "")
        line = [ln for ln in out.splitlines() if marker in ln]
        print("   " + (line[-1] if line else "no verdict printed"))
        if q.returncode == 3:
            continue  # nothing to measure without a display; not a failure
        if q.returncode != 0 or not line or "clean" not in line[-1]:
            print("FAIL: the installed app " + why)
            return False
    return True


def install_test(exe):
    """Silent round trip: install to a throwaway folder, prove the files and
    the Windows registration exist, prove the installed app runs, then
    uninstall and prove they are gone."""
    import tempfile
    import shutil
    root = Path(tempfile.mkdtemp(prefix="tesla_test_"))
    target = root / "JOJO Tesla"
    ok = True
    try:
        p = run_exe(exe, "--silent", "--target=" + str(target), "--no-deps",
                    "--no-desktop")
        if p.returncode != 0:
            print("FAIL: silent install returned " + str(p.returncode))
            return False
        for must in ("app.py", "main.py", "requirements.txt", "TESLA-BUILD.txt",
                     "JOJO-Tesla.exe", ".env"):
            if not (target / must).exists():
                print("FAIL: expected " + must + " after install")
                ok = False
        secrets = [n for n in (".env.example",) if (target / n).exists()]
        if not secrets:
            print("FAIL: no .env.example in the install")
            ok = False
        for bad in NEVER_SYNC + ["client_secrets.json", "token.json"]:
            if (target / bad).exists() and bad != ".env":
                print("FAIL: secret " + bad + " landed in the install")
                ok = False
        reg = subprocess.run(
            ["reg", "query",
             r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\JOJOTesla"],
            capture_output=True, text=True)
        if reg.returncode != 0:
            print("FAIL: no Add/Remove Programs entry")
            ok = False
        else:
            print("ARP entry present:")
            for ln in (reg.stdout or "").splitlines()[1:6]:
                print("   " + ln.strip())
        # .env must be the empty template, never the master's keys.
        env_txt = (target / ".env").read_text(encoding="utf-8", errors="ignore")
        for label, pat in SECRET_PATTERNS:
            if pat.search(env_txt):
                print("FAIL: the installed .env carries a " + label)
                ok = False
        # Running beats listing: the folder must actually open a window, and
        # the window must paint in the shipped palette.
        if not launch_proof(target):
            ok = False
        # The guard, on the copy that is still sitting in dist: an uninstall
        # aimed at a folder that is not an install must refuse, not rmdir it.
        guard = run_exe(exe, "--uninstall", "--purge",
                        "--target=" + str(DIST))
        if guard.returncode != 3:
            print("FAIL: uninstall did not refuse its own build folder "
                  "(returned " + str(guard.returncode) + ")")
            ok = False
        elif not exe.exists():
            print("FAIL: the refusal still deleted the setup exe")
            ok = False
        else:
            print("guard PASS: uninstall refused to wipe " + DIST.name)
        # A buyer removes the app through the runner inside the install, and
        # so does this test -- Paths.ExeDir is then the install, not dist.
        run_exe(target / "JOJO-Tesla.exe", "--uninstall", "--purge")
        # The uninstaller hands folder deletion to a detached cmd; give it
        # the few seconds it promised before judging.
        import time
        for _ in range(20):
            if not target.exists():
                break
            time.sleep(1)
        if target.exists():
            print("WARN: folder still present after uninstall: " + str(target))
            ok = False
        reg2 = subprocess.run(
            ["reg", "query",
             r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\JOJOTesla"],
            capture_output=True, text=True)
        if reg2.returncode == 0:
            print("FAIL: Add/Remove Programs entry survived uninstall")
            ok = False
    finally:
        try:
            shutil.rmtree(str(root), ignore_errors=True)
        except Exception:
            pass
    print("INSTALL TEST: " + ("PASS" if ok else "FAIL"))
    return ok


def refresh_notices():
    """Re-derive THIRD-PARTY-NOTICES from the packages, before anything is
    packed.

    The file used to be typed by hand and said "no copyleft ships" while
    requirements.txt carried LGPL and GPL packages. tools/notices.py reads the
    licence out of each installed distribution and refuses to write a claim it
    cannot support, so a build can no longer ship a stale notice.
    """
    gen = BASE / "tools" / "notices.py"
    if not gen.exists():
        fail("tools/notices.py is missing, so the notices cannot be re-derived")
    p = subprocess.run([sys.executable, str(gen)], capture_output=True,
                       text=True, timeout=600)
    for ln in (p.stdout or "").splitlines():
        print("  " + ln)
    if p.returncode != 0:
        print((p.stderr or "").strip())
        fail("the third-party notices could not be generated")


def _main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--install-test", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    add_owner_override_argument(ap)
    a = ap.parse_args(argv)
    # Notices are source, not a destination artifact. Derive them BEFORE the
    # suite so the tested fingerprint includes the exact file that will ship.
    refresh_notices()
    try:
        receipt = require_green_suite(
            "tesla/build_tesla.py", base=BASE, pre_deploy=True,
            owner_override=a.owner_red_override, version=VERSION)
    except ShipGuardError as exc:
        print("BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1
    pairs = collect()
    print("payload files: " + str(screen(pairs)) + " (secret screen passed)")
    check_imports(pairs)
    check_docs(pairs)
    zp = make_payload(pairs, receipt)
    print("payload zip: " + str(zp) + " (" +
          str(zp.stat().st_size // 1024) + " KB)")
    assert_receipt_current(receipt)
    exe = compile_exe(zp)
    print("setup exe: " + str(exe) + " (" +
          str(exe.stat().st_size // 1024) + " KB)")
    if not a.no_verify:
        p = run_exe(exe, "--verify")
        if p.returncode != 0:
            fail("the built exe cannot read its own payload")
    if a.install_test:
        if not install_test(exe):
            fail("install round trip did not clean up")
    print("TESLA BUILD OK -- " + EXE_NAME + " v" + VERSION)
    return 0


def main(argv=None):
    try:
        return _main(argv)
    except ShipGuardError as exc:
        print("BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
