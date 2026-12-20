"""Buyer copy law (owner order 2026-11-05, from buyer reports).

Two complaints arrived: the privacy page is something people never finish
reading, and a lot of buyers could not install the app.

The answer to the first is the way the lines are written -- NOT less
information. This test is the proof of that: every host, file, folder,
switch and clause the old page named is still named, while the sentences
get short enough to skim. Tables are measured as cells, because a table is
scanned rather than read; paragraphs are measured as sentences.

The answer to the second lives in the installer, so the same test reads the
installer's and the licence's promises and fails if a document points at a
screen the program does not show, or at a Python version the packages
refuse.

Offline: no network, no render, no ledger written.
Run: python test_buyer_copy.py
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:110])
    if not cond:
        fails.append(name)


def read(rel):
    with open(os.path.join(BASE, rel), encoding="utf-8",
              errors="replace") as fh:
        return fh.read()


def clean(fragment):
    txt = re.sub(r"<[^>]+>", " ", fragment)
    for a, b in (("&mdash;", "-"), ("&middot;", "-"), ("&ndash;", "-"),
                 ("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"),
                 ("&gt;", ">"), ("&quot;", '"'), ("&#9679;", "")):
        txt = txt.replace(a, b)
    return re.sub(r"\s+", " ", txt).strip()


def sentences(text):
    """A new sentence starts after . ! ? on a space -- the way a reader lands
    on one. A licence list of package names is allowed to open a sentence with
    a lowercase name (edge-tts, certifi), so the landing is not guarded by
    case; grep says no abbreviation in this copy ends on a period mid-sentence."""
    return [s.strip() for s in
            re.split(r"(?<=[.!?])\s+", re.sub(r"\s+", " ", text))
            if len(s.split()) > 3]


def page_blocks(rel):
    """Prose blocks and table cells, kept apart on purpose: the buyer's
    complaint was about sentences to read, not about the rows to scan."""
    body = read(rel).split("</style>")[-1]
    body = re.sub(r"<!--.*?-->", " ", body, flags=re.S)
    blocks = []
    for m in re.finditer(r"<(p|li|h1|h2|h3)\b[^>]*>(.*?)</\1>", body,
                         flags=re.S):
        blocks.append(clean(m.group(2)))
    for m in re.finditer(r'<div class="(warn|envblock)[^"]*"[^>]*>(.*?)</div>',
                         body, flags=re.S):
        blocks.append(clean(m.group(2)))
    cells = [clean(m.group(2)) for m in
             re.finditer(r"<(td|th)\b[^>]*>(.*?)</\1>", body, flags=re.S)]
    return [b for b in blocks if len(b.split()) > 1], cells


def paragraphs(text):
    return [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n", text)
            if b.strip()]


def doc_blocks(text):
    """A buyer reads a bullet list item by item, and a section heading
    starts a fresh block. Measuring a whole page as one paragraph would
    report a 67-word sentence that no reader ever has to follow."""
    out, cur = [], ""
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if cur.strip():
                out.append(cur)
            cur = ""
        elif s.startswith("- "):
            if cur.strip():
                out.append(cur)
            cur = s
        elif s.isupper() and "=" not in s and any(c.isalpha() for c in s):
            # A section heading is read as a title, not as the first words of
            # the sentence under it.
            if cur.strip():
                out.append(cur)
            out.append(s)
            cur = ""
        else:
            cur = (cur + " " + s).strip()
    if cur.strip():
        out.append(cur)
    return [re.sub(r"\s+", " ", b) for b in out]


def sop_parts(text):
    """An install SOP has two kinds of line, and a reader treats them
    differently. Prose is read, so it is measured as sentences. A line with a
    wide gap is a label and its value -- a table, scanned -- so each half is
    measured on its own instead of being merged into one long 'sentence'."""
    prose, rows, cur = [], [], ""
    for line in text.splitlines():
        s = line.strip()
        if not s:
            if cur.strip():
                prose.append(cur)
            cur = ""
        elif line.startswith("    ") or re.search(r"\S {2,}\S", s):
            # A line indented under a colon is a command to copy, and a line
            # with a wide gap is a label and its value. Both are scanned, the
            # way the privacy page's tables are -- not read as prose.
            if cur.strip():
                prose.append(cur)
            cur = ""
            rows.extend(p.strip() for p in re.split(r"\s{2,}", s) if p.strip())
        elif s.isupper() and any(c.isalpha() for c in s):
            # A section heading is read as a title, not as the first words of
            # the sentence under it.
            if cur.strip():
                prose.append(cur)
            rows.append(s)
            cur = ""
        else:
            cur = (cur + " " + s).strip()
    if cur.strip():
        prose.append(cur)
    return [re.sub(r"\s+", " ", b) for b in prose], rows


def flat_source(src):
    """The source of a UI label with its string literals joined, so a check
    can read the sentence the buyer sees rather than the way it was wrapped."""
    return re.sub(r'"\s*\n\s*"', "", src)


def cs_code(rel):
    """The installer's C#, with comments stripped: a comment is allowed to
    quote the old wording it replaced, a message shown to a buyer is not."""
    src = read(rel)
    src = re.sub(r"/\*.*?\*/", " ", src, flags=re.S)
    return re.sub(r"//[^\n]*", " ", src)


PAGE_BLOCKS, PAGE_CELLS = page_blocks("docs/PRIVACY.html")
PAGE = " | ".join(PAGE_BLOCKS + PAGE_CELLS)
PROSE = " ".join(PAGE_BLOCKS)
LICENCE = read("LICENSE-BUYER.txt")
CS = cs_code("tesla/TeslaSetup.cs")
APP = read("app.py")
QT = read("app_qt.py")
LAUNCH = read("launcher.py")

# ---------------------------------------------------------------- 1. hosts
# Every host the shipped code can call. This list is the promise: a rewrite
# that quietly dropped a host would be a disclosure failure, not a typo.
HOSTS = ["www.googleapis.com", "upload.youtube.com", "clients3.google.com",
         "aistudio.google.com", "generativelanguage.googleapis.com",
         "api.groq.com", "api.pexels.com", "pixabay.com", "api.elevenlabs.io",
         "edge-tts", "huggingface.co", "github.com", "images-api.nasa.gov",
         "mixkit.co", "image.pollinations.ai", "news.google.com",
         "www.reddit.com", "invidious.f5.si", "graph.facebook.com",
         "graph.instagram.com", "www.dropbox.com",
         "dl.dropboxusercontent.com", "www.cloudflare.com", "youtu.be",
         # B34 (2026-11-06): the Away Link dials a free relay. A buyer who
         # never heard the name cannot decide whether to press the button,
         # so the page has to say it.
         "localhost.run",
         # 2026-12-18: the orders bridge no longer carries a built-in host, so
         # the page must name the setting instead of a server that is gone.
         "JOJO_PORTAL_URL"]
lost = [h for h in HOSTS if h not in PAGE]
check("the privacy page still names every host the code can call",
      not lost, "lost: " + ", ".join(lost))

STORED = [".env", "token.json", ".used_", "outcomes.jsonl",
          ".agent_lessons.json", ".crew_talk.jsonl", "clip_licenses.json",
          ".fail_receipts.jsonl", ".errors.log", "run_error.txt",
          "JOJO_WEB_PASS", "JOJO_WEB_OPEN", ".portal_open",
          "JOJO_READ_TOKEN", "JOJO_SITE_URL", "ARCHIVE_DIR",
          # B34: the Away Link writes one file and nothing else. If a rewrite
          # loses this sentence, the page stops telling the buyer where the
          # link lives.
          "portal_link.json",
          "--rotate-portal-pass", "LICENSE-BUYER.txt",
          "THIRD-PARTY-NOTICES", "~/JOJO Finished Videos",
          "Uninstall JOJO Tesla", "output/",
          "Gemini", "Groq", "Pexels", "Pixabay", "ElevenLabs", "Dropbox",
          "Instagram", "Meta", "Google", "CLIP", "Pexels"]
lost = [f for f in dict.fromkeys(STORED) if f not in PAGE]
check("and every file, folder and switch it says it touches",
      not lost, "lost: " + ", ".join(lost))

# The Windows archive default is asked of the resolver, never typed a second
# time here: a live copy of that drive letter is what made every Mac render
# archive into a folder named "D:". The page has to name the answer a buyer on
# a Windows machine with a D: drive actually gets.
import safe_state

_win_default = safe_state._archive_path_string("nt", True, "", "C:/Users/momo")
check("and the archive folder on the page is the resolver's own answer",
      _win_default in PAGE.replace("\\", "/"), "resolver says " + _win_default)

for clause in ["no licence server", "no updater", "no crash reporter",
               "device id", "fingerprint", "Free creator tools",
               "Made for Kids", "Two days", "2000", "500",
               "every network interface", "buyer's copy never contacts it"]:
    check("the short answer keeps its clause: " + clause[:22],
          clause in PAGE or clause.lower() in PAGE.lower(), clause)

# ------------------------------------------------------------ 2. readability
WORDS = len(PROSE.split())
check("the prose a buyer has to read is under 1000 words",
      WORDS < 1000, "%d prose words over %d blocks (the old page was 1471)"
      % (WORDS, len(PAGE_BLOCKS)))
LONG = [s for b in PAGE_BLOCKS for s in sentences(b)]
worst = max(LONG, key=lambda s: len(s.split())) if LONG else ""
check("no sentence on the page runs past 26 words",
      all(len(s.split()) <= 26 for s in LONG),
      "%d words: %s" % (len(worst.split()), worst[:80]))
avg = sum(len(s.split()) for s in LONG) / max(1, len(LONG))
check("and the average sentence reads like speech", avg <= 14,
      "avg %.1f words over %d sentences" % (avg, len(LONG)))
wide = [c for c in PAGE_CELLS if len(c.split()) > 18]
check("the table cells stay scannable", not wide,
      wide[0][:70] if wide else "")
wide_blocks = [b for b in PAGE_BLOCKS if len(b.split()) > 48]
check("no block is a wall of more than 48 words", not wide_blocks,
      wide_blocks[0][:70] if wide_blocks else "")

# ------------------------------------------------- 3. promises vs the screen
# The page used to say "uninstall and choose Purge". No screen ever showed
# the word Purge; the dialog asked a question whose destructive answer was
# labelled No. Both had to change, and this is where they meet.
check("the page no longer points at a button that does not exist",
      "purge" not in PAGE.lower(), "the word never appears on screen")
check("and the uninstall dialog really asks about keeping the files",
      "Keep your rendered videos" in CS, "see Uninstaller.Run")

# "That declaration is yours to make in Settings > Defaults" -- there is no
# such control, and the uploader already answers it on every video.
KIDS = " ".join(b for b in PAGE_BLOCKS if "Kids" in b or "children" in b)
check("no Made-for-Kids control is promised that the app lacks",
      "Settings > Defaults" not in KIDS
      and "made_for_kids" not in APP and "MadeForKids" not in QT,
      "the app has no such switch")
check("and the page says what the uploader really does instead",
      "not" in KIDS.lower() and "made for kids" in KIDS.lower()
      and "selfDeclaredMadeForKids" in read("upload_engine.py"),
      "uploads leave flagged not-made-for-kids")

# ------------------------------------------------------------- 4. the licence
flat_lic = re.sub(r"\s+", " ", LICENCE)
for clause in ["licensed, not sold", "one operator",
               "Resell, rent, sublicense", "phonemizer-fork", "GPL-3",
               "LGPL-3", "MPL-2.0", "Anton", "Open Font License",
               "FFmpeg", "imageio-ffmpeg", "clip_licenses.json",
               "THIRD-PARTY-NOTICES", "None, as in LICENSE section 4",
               "OFL-Anton.txt", "no telemetry", "token.json",
               "JOJO_SITE_URL", "Edge TTS", "Google TTS"]:
    check("the buyer licence keeps its clause: " + clause[:24],
          clause in flat_lic, clause)

LONG = [s for p in doc_blocks(LICENCE) for s in sentences(p)]
worst = max(LONG, key=lambda s: len(s.split())) if LONG else ""
check("the licence reads in sentences, not in walls",
      all(len(s.split()) <= 26 for s in LONG),
      "%d words: %s" % (len(worst.split()), worst[:80]))

# The phone-console sale page pastes the tier out of this file. Line numbers
# broke the moment the file was reflowed; the heading cannot.
check("the tier is read by its heading, not by a line count",
      "THE MARK ON YOUR VIDEOS" in LICENCE
      and "THE MARK ON YOUR VIDEOS" in LAUNCH and "_lic[4:8]" not in LAUNCH,
      "launcher._sale_html")
_tier = LICENCE.split("THE MARK ON YOUR VIDEOS", 1)[1]
_tier = re.sub(r"\s+", " ", _tier.split("\n\n")[0]).strip()
check("and that heading really is followed by the tier paragraph",
      len(_tier) > 40 and "free tier" in _tier, _tier[:64])

# ------------------------------------------------------- 5. the in-app tabs
def bullets(src, needle):
    """The privacy tuple either shell shows, as the reader sees it: four
    strings, whatever way the source wrapped them.

    Read with Python's own tokenizer, not by hunting one shell's loop: the Tk
    page builds the tuple inside `for line in (...)`, the Qt page hands it to
    `_bullet_list(pcl, (...))`. Both have to be measured on the words the
    reader actually sees. A bullet is a run of adjacent string tokens with no
    comma between them (that is how a long sentence gets wrapped); the tuple
    is the bullets that share one bracket container and are joined by commas.
    The container matters: without it the arguments of the very next call
    (`jlabel(inner, "bullet", "body")`) read as more bullets.
    """
    import ast
    import io
    import tokenize as _tk

    skip = (_tk.NL, _tk.COMMENT, _tk.INDENT, _tk.DEDENT, _tk.ENCODING,
            _tk.ENDMARKER)
    stack, container, nxt = [], 0, 0
    lits, buf, comma, home = [], [], False, 0
    for tok in _tk.generate_tokens(io.StringIO(src).readline):
        if tok.type == _tk.STRING:
            if not buf:
                home = container
            buf.append(tok.string)
            continue
        if tok.type in skip:
            continue
        if buf:
            lits.append((" ".join(buf), comma, home))
            buf = []
        s = tok.string
        if s in "([{":
            stack.append(container)
            nxt += 1
            container = nxt
            comma = False
        elif s in ")]}":
            container = stack.pop() if stack else 0
            comma = False
        else:
            comma = (s == ",")
    if buf:
        lits.append((" ".join(buf), comma, home))

    groups = []
    for text, after_comma, home in lits:
        if groups and after_comma and groups[-1][1] == home:
            groups[-1][0].append(text)
        else:
            groups.append(([text], home))
    for g, _home in groups:
        if any(needle in s for s in g):
            return [ast.literal_eval(s) for s in g]
    raise ValueError("no tuple in this shell carries %r" % needle[:40])


TK = bullets(APP, "Your keys live in .env in this folder")
QT_ = bullets(QT, "Your keys live in .env in this folder")
check("the Privacy tab shows four lines in both shells",
      len(TK) == 4 and len(QT_) == 4, "%d tk / %d qt" % (len(TK), len(QT_)))
check("and they are the same words in both shells", TK == QT_,
      "|".join(TK)[:60])
flat = " ".join(TK)
check("the tab still names where the keys live and what can be called",
      ".env" in flat and "token.json" in flat and "JOJO_WEB_PASS" in flat
      and "Gemini" in flat and "ElevenLabs" in flat and "output/" in flat,
      flat[:60])
LONG = [s for b in TK for s in sentences(b)]
worst = max(LONG, key=lambda s: len(s.split())) if LONG else ""
check("every tab sentence is one breath long",
      all(len(s.split()) <= 20 for s in LONG),
      "%d words: %s" % (len(worst.split()), worst[:80]))
check("the tab copies the installer's honest uninstall wording",
      "purge" not in flat.lower() and "Uninstall, then remove" in flat,
      flat[-70:])
MARK = "the mark on the render and the line in your description are the"
FLAT_APP = flat_source(APP).lower()
FLAT_QT = flat_source(QT).lower()
check("the License tab says what the mark pays for, in both shells",
      MARK in FLAT_APP and MARK in FLAT_QT
      and "your tier lifts the mark" in (FLAT_APP + FLAT_QT),
      "free tier line")

# ----------------------------------------------------------- 6. the installer
check("the installer no longer accepts a Python its packages refuse",
      "MinMinor = 11" in CS and "MaxMinor = 14" in CS
      and "min >= MinMinor && min <= MaxMinor" in CS,
      "the band is one pair of constants")
for stale in ["3.11 or newer", "3.11+", "min >= 9"]:
    check("and no message a buyer can read still says: " + stale,
          stale not in CS, stale)
check("a Python that exists but is refused gets named",
      "RejectedVersion" in CS and "outside what JOJO" in CS,
      "the old text said 'not found' and the buyer reinstalled the same one")
check("the setup verifies the imports before it calls itself done",
      "Verify(target, py, log)" in CS and "CORE=" in CS and "EXTRA=" in CS,
      "importlib.util.find_spec probe")
_at = CS.index('log.Line("Done. "')
check("and it cannot print Done. with a problem standing",
      "if (Problem == null)" in CS[max(0, _at - 400):_at] and "NOT DONE" in CS,
      "Done. sits inside the Problem == null branch")
check("pip failures are counted, not narrated away",
      "Failures.Add(what" in CS and "the app may still work" not in CS,
      "the old line told the buyer to hope")
check("a window closed mid-install is warned about",
      "OnFormClosing" in CS and "half installed" in CS, "busy guard")
check("pip cannot sit waiting on an answer no window can give",
      "--no-input" in CS, "no hidden prompt")
check("free disk is said out loud before the download",
      "DriveInfo" in CS and "AvailableFreeSpace" in CS, "SpaceCheck")
check("the wait is named on the box the buyer ticks",
      "5 to 20 minutes" in CS and "leave this window open" in CS,
      "checkbox + log line")

# the modules app.py needs before it can paint, and nothing else
core = re.search(r'CoreModules = new string\[\] \{(.*?)\};', CS, flags=re.S)
core = re.findall(r'"([^"]+)"', core.group(1)) if core else []
check("the core list is what app.py really imports",
      all(m in core for m in ["customtkinter", "moviepy", "numpy", "PIL",
                              "requests"]), " ".join(core))
req = re.sub(r"\s+", " ", read("requirements.txt")).lower()
need = {"customtkinter": "customtkinter", "moviepy": "moviepy",
        "PIL": "pillow", "numpy": "numpy", "requests": "requests",
        "dotenv": "python-dotenv", "edge_tts": "edge-tts",
        "googleapiclient": "google-api-python-client",
        "google.oauth2": "google-auth-oauthlib"}
# The haystack is lowercased above, so the needle has to be too. Measured
# 2026-12-15: "PySide6" -- the shipped interface, present in requirements.txt as
# `PySide6>=6.6.0` -- was looked up with its capitals and reported as missing,
# which is the other failure mode of this check: a red that blames the product
# for the test's own case handling.
missing = [m for m in core if need.get(m.lower(), m.lower()) not in req]
check("and every core module is a requirement, so the check can fail",
      not missing, "not in requirements.txt: " + ", ".join(missing))
check("planted: the interface the buyer actually launches is required, not "
      "only verified", "pyside6" in req
      and any(m.lower() == "pyside6" for m in core), "")

# ------------------------------------------------- 6b. the install SOPs
# A buyer who cannot install never reaches the privacy page, so the SOP is the
# first document of the product. Every number in it is measured here, and every
# line it puts in quotes is taken out of the program it claims to describe.
import sync_portable as _sp

_lo = int(re.search(r"MinMinor = (\d+)", CS).group(1))
_hi = int(re.search(r"MaxMinor = (\d+)", CS).group(1))
BAND_SPOKE = ("Python 3.%d, " % _lo
              + ", ".join("3.%d" % _v for _v in range(_lo + 1, _hi))
              + " or 3.%d" % _hi)
SOP_W = read("docs/INSTALL-WINDOWS.txt")
SOP_M = read("docs/INSTALL-MACOS.txt")
check("the Windows SOP names the band the installer itself uses",
      BAND_SPOKE in SOP_W, BAND_SPOKE)
check("and the macOS SOP refuses the same Python", BAND_SPOKE in SOP_M,
      BAND_SPOKE)

# Measured 2026-12-18: the installer's rejection screen told the buyer "Version
# 3.14 is too new" two lines under a gate that accepted 3.14. The band was
# widened and the sentence was not, because the sentence was typed next to the
# number instead of read from it. A buyer who believed it would uninstall a
# Python that works. The English is derived from the constants now, so the
# stale build artifacts (tesla/build/TeslaSetup.gen.cs still says 13) are the
# only place the old band survives, and those are regenerated on build.
#
# Scanned as a window around each phrase, not as a list of string literals:
# this file has escaped quotes, and a literal-by-literal pairing silently
# mis-aligns after the first one, which would make the check pass by reading
# nothing. The count is therefore asserted first.
_too = list(re.finditer(r"too (new|old)", flat_source(CS)))
check("the installer still explains its refusal in words",
      len(_too) >= 2, "%d refusal sentences found" % len(_too))
_off = []
flat_cs = flat_source(CS)
for _m in re.finditer(r"too (new|old)", flat_cs):
    _lit = flat_cs[flat_cs.rfind('"', 0, _m.start()) + 1:
                   flat_cs.find('"', _m.end())]
    _off += [x.group(0) for x in re.finditer(r"3\.(\d+)", _lit)
             if _lo <= int(x.group(1)) <= _hi]
check("the installer never calls a Python it accepts unusable", not _off,
      "no version inside 3.%d-%d is named next to 'too new' or 'too old'; "
      "offenders: %s" % (_lo, _hi, _off or "none"))

_entries = list(_sp.SYNC_FILES) + list(_sp.ICON_FILES)
_n = len(_entries)
_mb = sum(os.path.getsize(os.path.join(BASE, f)) for f in _entries
          if os.path.isfile(os.path.join(BASE, f))) / 1048576.0
check("the zip's file count in the SOP is the payload's real length",
      "%d files" % _n in SOP_W, "%d files, %.1f MB unzipped" % (_n, _mb))
_said = re.search(r"(\d+(?:\.\d+)?) MB of Python", SOP_W)
check("and the unzipped size it prints is the size it measures",
      _said is not None and float(_said.group(1)) == round(_mb, 1),
      "SOP says %s MB, payload measures %.2f MB"
      % (_said.group(1) if _said else "?", _mb))

# Measured 2026-12-16: this check went red on its own. Nothing had been done to
# the document; the payload had simply grown 70 KB and the prose still promised
# 7.5 MB. The number is now rewritten from the file list by the packager, so the
# document cannot outlive its own arithmetic -- and the rewrite is tested here,
# because a stamp that silently matches nothing is worse than no stamp: it looks
# maintained.
_SYNC_SRC = read("sync_portable.py")
check("the packager re-stamps that sentence instead of trusting a habit",
      "def stamp_sop_size(" in _SYNC_SRC
      and "stamp_sop_size()" in _SYNC_SRC.split("def _main(")[-1],
      "stamp_sop_size is defined and called inside _main; it must run before "
      "the verdict because the document is inside the fingerprinted tree")
import tempfile as _tf
from pathlib import Path as _Pth
import sync_portable as _sp2
with _tf.TemporaryDirectory(prefix="jojo-stamp-") as _td:
    _db = _Pth(_td)
    (_db / "docs").mkdir()
    _big = _db / "a.py"
    _big.write_bytes(b"x" * 2_000_000)
    (_db / "docs" / "INSTALL-WINDOWS.txt").write_text(
        "It is the app's own 999 files - 0.1 MB of Python\n"
        "and the rest of the document, untouched.\n", encoding="utf-8")
    _n2, _mb2, _ch2 = _sp2.stamp_sop_size(base=_db, entries=["a.py"])
    _txt2 = (_db / "docs" / "INSTALL-WINDOWS.txt").read_text(encoding="utf-8")
    check("the stamp writes the size it measures, not the size it was told",
          _ch2 and "1 files - %.1f MB of Python" % _mb2 in _txt2,
          "got %s files, %.2f MB" % (_n2, _mb2))
    check("and it touches no other word of the document",
          "and the rest of the document, untouched." in _txt2
          and _txt2.count("MB of Python") == 1, _txt2[:80])
    _n3, _mb3, _ch3 = _sp2.stamp_sop_size(base=_db, entries=["a.py"])
    check("a second run changes nothing, so it can run on every sync",
          _ch3 is False, "the stamp is not idempotent")

_deps = re.search(r'depsCheck\.Text = "([^"]+)" \+\s*"([^"]+)"', CS, flags=re.S)
_deps = "".join(_deps.groups()) if _deps else ""
check("the SOP quotes the checkbox the buyer actually ticks",
      _deps in SOP_W, _deps)
_app = re.search(r'AppName = "([^"]+)"', CS).group(1)
check("the SOP prints the sentence a good install really ends with",
      "Done. " + _app + " is in your Start Menu." in SOP_W, _app)
check("and the sentence a broken one ends with",
      _app + " is NOT ready." in SOP_W, "no invented success box")
check("SmartScreen is described by its own button names",
      "More info" in SOP_W and "Run anyway" in SOP_W, "what the buyer presses")
_proof = re.search(r'"FAILURES:",\s*failures if failures else "([^"]+)"',
                   read("smoke_test.py"))
_proof = "FAILURES: " + _proof.group(1) if _proof else ""
check("the proof line in both SOPs is what smoke_test really prints",
      _proof in SOP_W and _proof in SOP_M, _proof)

for stale in ["3.11+", "3.11 or newer", "3.11 and up"]:
    hurt = [rel for rel in ["README.md", "docs/INSTALL-WINDOWS.txt",
                            "docs/INSTALL-MACOS.txt", "THIRD-PARTY-NOTICES",
                            "tools/notices.py", "0 - START JOJO Studio.bat",
                            "0 - Setup (run me first).sh"]
            if stale in read(rel)]
    check("no document a buyer reads still promises: " + stale,
          not hurt, ", ".join(hurt))
check("the notices file names the band, not a floor",
      "Python 3.%d to 3.%d" % (_lo, _hi) in read("THIRD-PARTY-NOTICES"),
      "generated by tools/notices.py")

for nm, txt in [("the Windows starter", read("0 - START JOJO Studio.bat")),
                ("the Mac setup", read("0 - Setup (run me first).sh")),
                ("the Mac starter", read("1 - Start Studio.command"))]:
    check(nm + " refuses an interpreter outside the band",
          "sys.version_info" in txt and "3.%d" % _hi in txt
          and "3.%d" % _lo in txt, "it probes before it runs app.py")
check("the Mac tells the buyer the one line that fixes it",
      "brew install python@3.%d" % _hi in SOP_M
      and "brew install python@3.%d" % _hi in read("0 - Setup (run me first).sh"),
      "python@3.13 is Homebrew's name for the newest band member")

for nm, txt in [("Windows", SOP_W), ("macOS", SOP_M)]:
    prose, rows = sop_parts(txt)
    too = [s for b in prose for s in sentences(b) if len(s.split()) > 26]
    check("the %s SOP reads in sentences too" % nm, not too,
          (too or [""])[0][:70])
    wide = [c for c in rows if len(c.split()) > 18]
    check("and its two-column rows stay scannable on %s" % nm, not wide,
          (wide or [""])[0][:70])

# ------------------ 6c. the size answer, where a buyer is actually looking
# "the setup is 1-2 mb in size, HOW?" is not a document problem, it is a
# location problem: a buyer who does not read the SOP cannot be helped by a
# well-written SOP. So the numbers have to be on the window he is staring at,
# on the first line of the log, in the file's own description and in the Mac
# terminal -- and each of those has to agree with the disk, not with the doc.
_why = re.search(r"public static string WhySoSmall\(\).*?\n        \}\n",
                 CS, flags=re.S)
_why = _why.group(0) if _why else ""
check("the setup window has a sentence for the size question",
      "Installer.WhySoSmall()" in CS and "why.Text" in CS,
      "a Label above the Install button")
_y_why = re.search(r"why\.SetBounds\(24, (\d+)", CS)
_y_next = re.search(r"next\.SetBounds\(\d+, (\d+)", CS)
check("and it is above the button, not in a footnote",
      _y_why and _y_next and int(_y_why.group(1)) < int(_y_next.group(1)),
      "why at y=%s, Install at y=%s"
      % (_y_why.group(1) if _y_why else "?",
         _y_next.group(1) if _y_next else "?"))
check("the sentence is measured, not typed",
      '"This " + mb + " MB file' in _why and "z.Entries" in _why,
      "mb comes from the exe on disk, n from the zip inside it")
check("and it prints that number the same way in every country",
      "CultureInfo" in _why and 'ToString("0.0", System' in _why,
      "a German Windows must not render 1,2 MB as a broken number")
_gb = re.search(r'"([^"]*?about (\d) GB[^"]*?)"', _why)
check("the window speaks the same gigabytes the disk warning uses",
      _gb is not None and ("about %s GB" % _gb.group(2)) in CS,
      "SpaceCheck and the log have to agree with the label")
check("the install log says it too, before the download starts",
      "log.Line(WhySoSmall());" in CS and "could not carry" in CS,
      "so tesla_run.log carries the answer as well")
check("and the file's own Windows description says what it does",
      "unpacks the app" in CS and "downloads its tools on this PC" in CS,
      "right-click > Properties, no install needed")
check("the Windows SOP answers the size question before anything else",
      0 < SOP_W.find("WHY IS THE INSTALLER ONLY 1 MB")
      < SOP_W.find("WHAT IS IN THIS FOLDER"),
      "a skimmer hits it in the first screenful")
check("the SOP also says the window says it",
      "The setup window says it" in SOP_W
      and "above the Install button" in SOP_W,
      "so the buyer is not sent to a document he will not open")
_mac_sh = read("0 - Setup (run me first).sh")
check("the Mac terminal opens with the same answer",
      _mac_sh.find("number that looks wrong") > 0
      and _mac_sh.find("number that looks wrong")
      < _mac_sh.find("0/6 Gatekeeper"),
      "before step 1, where his eyes already are")
check("the Mac SOP credits the scripts, not the reading",
      "depends on the buyer reading this file" in SOP_M,
      "the owner sends the .dmg, the scripts do the talking")
_spoken = ("This 1.2 MB file is the unpacker, not the app. Its %d files "
           "land in seconds; the tools download now -- about 4 GB, 5 to 20 "
           "minutes. Nothing is missing from your copy." % _n)
check("and that line is short enough to read at a glance",
      len(_spoken) <= 190, "%d characters, two lines on the window"
      % len(_spoken))
# The moment before the download is the one moment nobody can fix from
# inside the program, so the SOP hands the owner the exact words to paste --
# and they have to be the words the installer then says.
_sw = re.sub(r"\s+", " ", SOP_W)
_sm = re.sub(r"\s+", " ", SOP_M)
check("both SOPs hand the owner a line for the sale page",
      "is the installer, not the whole program" in _sw
      and "not the whole program" in _sm,
      "the number belongs by the download button, not in a FAQ")
check("the promise on the page is the promise in the window",
      "about 4 GB" in _sw and "about 4 GB" in _sm
      and "5 to 20 minutes" in _deps, "same gigabytes, same minutes")
check("and the band on the page is the band in the code",
      "Python 3.%d to 3.%d" % (_lo, _hi) in _sw
      and "Python 3.%d to 3.%d" % (_lo, _hi) in _sm, BAND_SPOKE)

# ------------------------------------------------- 6c. artifacts on this disk
# Measured 2026-12-18: the suite was green, every mirrored copy matched master,
# and the two files actually for sale in tesla/dist were 45 days old. A buyer
# that week would have received the launcher that refuses Python 3.14 -- the very
# file the same green suite had just fixed -- because nothing anywhere compared a
# built artifact with the payload it claims to hold. A build is allowed to be
# absent on a machine that has not run one; it is not allowed to sit there
# looking current while it carries an old program.
_pay_newest = max([os.path.getmtime(os.path.join(BASE, f)) for f in _entries
                   if os.path.isfile(os.path.join(BASE, f))] or [0])
_dist = os.path.join(BASE, "tesla", "dist")
_art = [n for n in (os.listdir(_dist) if os.path.isdir(_dist) else [])
        if n.endswith(".exe") or (n.startswith("JOJO-Studio-mac-")
                                  and n.endswith(".zip"))]
_cur = [n for n in _art if _sp.VERSION in n]
if os.environ.get("JOJO_PRE_DEPLOY") == "1":
    # Held to post-sync on purpose, not to keep a tidy red list: build_tesla
    # .py runs this suite before it compiles, so a pre-deploy FAIL here would
    # forbid the only action that can clear it. The numbers are printed now
    # rather than saved for later, because a deferral nobody can read is how 45
    # days of staleness stayed invisible behind a green verdict.
    print("DEFER post-sync: the version on sale is built from this payload")
else:
    _late = ["%s is %.0f days behind its own payload"
             % (n, (_pay_newest - os.path.getmtime(os.path.join(_dist, n))) / 86400.0)
             for n in _cur
             if os.path.getmtime(os.path.join(_dist, n)) < _pay_newest]
    check("the version on sale is built from this payload",
          bool(_cur) and not _late,
          ("v%s artifacts: %s" % (_sp.VERSION, ", ".join(_cur) or "none built"))
          + ("" if not _late else " -- " + "; ".join(_late))
          + (" | %d older-version files left in dist" % (len(_art) - len(_cur))
             if len(_art) > len(_cur) else ""))

# Measured 2026-12-18: the age law above was asserted inside the builders' own
# gate, and the gate ran the full suite -- so the only action that can clear the
# law was forbidden by the law. Both installer builds refused with "the version
# on sale is older than the payload inside it" and produced nothing. A rule the
# build itself satisfies must never gate the build, so every build gate runs the
# source scope, and this pins it in the source rather than in my memory.
def _call_span(text, at):
    depth = 0
    for i in range(at, len(text)):
        depth += text[i] == "("
        depth -= text[i] == ")"
        if depth == 0:
            return text[at:i + 1]
    return text[at:]


_gate_calls, _gate_source_scope = 0, 0
for _gf in ("sync_portable.py", "tesla/build_tesla.py", "tesla/build_tesla_mac.py",
            "tesla/stage_mac_zip.py", "tesla/Make DMG.command"):
    _gp = os.path.join(BASE, _gf)
    if not os.path.isfile(_gp):
        continue
    with open(_gp, "rb") as fh:
        _gt = fh.read().decode("utf-8", "replace")
    _at = _gt.find("require_green_suite(")
    while _at != -1:
        _gate_calls += 1
        _gate_source_scope += ("pre_deploy=True"
                              in _call_span(_gt, _at + len("require_green_suite")))
        _at = _gt.find("require_green_suite(", _at + 1)
check("no build gate demands a result only the build can produce",
      _gate_calls >= 4 and _gate_source_scope == _gate_calls,
      "%d of %d gates run the source scope" % (_gate_source_scope, _gate_calls))

DESKTOP = os.path.join(os.path.expanduser("~"), "OneDrive", "Desktop")
COPIES = [("JOJO Studio - Windows", "1 - Install JOJO Studio (Windows).txt",
           "docs/INSTALL-WINDOWS.txt"),
          (os.path.join("JOJO Studio - Windows", "JOJO SETUP"),
           "1 - Install JOJO Studio (Windows).txt", "docs/INSTALL-WINDOWS.txt"),
          ("JOJO Studio - macOS",
           "1 - Build and install JOJO Studio (macOS).txt",
           "docs/INSTALL-MACOS.txt")]
live, drift = 0, []
for folder, name, master in COPIES:
    p = os.path.join(DESKTOP, folder, name)
    if not os.path.exists(p):
        continue
    live += 1
    with open(p, "rb") as fh, open(os.path.join(BASE, master), "rb") as mh:
        if fh.read() != mh.read():
            drift.append(folder)
if os.environ.get("JOJO_PRE_DEPLOY") == "1":
    print("DEFER post-sync: every packaged copy of the SOP is the file in this repo")
else:
    check("every packaged copy of the SOP is the file in this repo",
          not drift, ", ".join(drift) or "%d on this machine" % live)
    if not live:
        print("(skip: no buyer folders on this machine to compare)")

# ------------------------------------------------------------- 7. it ships
SYNC = read("sync_portable.py")
for rel in ["docs/PRIVACY.html", "docs/INSTALL-WINDOWS.txt",
            "docs/INSTALL-MACOS.txt", "LICENSE-BUYER.txt",
            "THIRD-PARTY-NOTICES",
            "tesla/TeslaSetup.cs", "test_buyer_copy.py"]:
    check("the copy, the installer and this test travel together: " +
          rel[:24], rel in SYNC, rel)

print("\nprivacy prose words: %d | blocks: %d | cells: %d"
      % (WORDS, len(PAGE_BLOCKS), len(PAGE_CELLS)))
sys.exit(1 if fails else 0)
