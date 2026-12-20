"""Parks that can still find their own video, and a janitor that archives
the papers with it. Offline, sandboxed, no ledger writes.
Run: python test_park_resume.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import failreceipt
import health
import main
import safe_state
import upload_engine

TMP = Path(tempfile.mkdtemp(prefix="parkresume_"))
ARCH = TMP / "archive"
ARCH.mkdir()
OUT = TMP / "output"
OUT.mkdir()
PARKED = OUT / ".parked"
PARKED.mkdir()
_back = {}

_OLD = time.time() - 4 * 86400   # older than the 2-day janitor rule


def _mk(name, parent=None, text="x"):
    p = (parent or OUT) / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    os.utime(p, (_OLD, _OLD))
    return p


def _backdate_dir(p):
    for q in [p, *p.rglob("*")]:
        os.utime(q, (_OLD, _OLD))


try:
    # ---- 1. the resolver: a park's path is a memory, not a promise ----
    # output/ means the sandbox for the whole file: the resolver reads the
    # module global at call time, so it has to be pointed here once, up front.
    _back["main_out"] = main.OUTPUT_DIR
    main.OUTPUT_DIR = OUT
    _live = _mk("ZZ_keep_final.mp4")
    check("resolver keeps a live path",
          main.find_parked_video(str(_live)) == str(_live))
    _outmoved = str(OUT / "ZZ_inout_final.mp4")
    _mk("ZZ_inout_final.mp4")
    check("resolver falls back to output/ by name",
          main.find_parked_video(str(TMP / "deleted" / "ZZ_inout_final.mp4"))
          == _outmoved, main.find_parked_video(
              str(TMP / "deleted" / "ZZ_inout_final.mp4")))
    _arc = ARCH / "ZZ_archived_final.mp4"
    _arc.write_text("x")
    check("resolver follows a final into the archive",
          main.find_parked_video(
              str(OUT / "ZZ_archived_final.mp4"), extra_dirs=[ARCH])
          == str(_arc), main.find_parked_video(
              str(OUT / "ZZ_archived_final.mp4"), extra_dirs=[ARCH]))
    _deep = ARCH / "07_Topic_Folder"
    _deep.mkdir()
    (_deep / "ZZ_nested_final.mp4").write_text("x")
    check("resolver searches archive folders, not only its top level",
          main.find_parked_video(
              str(OUT / "ZZ_nested_final.mp4"), extra_dirs=[ARCH])
          == str(_deep / "ZZ_nested_final.mp4"))
    check("a video that is nowhere reports gone, honestly",
          main.find_parked_video(str(OUT / "ZZ_never_existed_final.mp4"),
                                 extra_dirs=[ARCH]) == "")
    check("an empty path is not a video", main.find_parked_video("") == "")

    # ---- 2. the janitor leaves a parked video alone ----
    _park_fp = _mk("ZZ_parkedvid_final.mp4")
    _mk("ZZ_parkedvid_cuts.json")
    (PARKED / "ZZ_park.json").write_text(
        '{"run_id": "ZZ_park", "file": "%s", "title": "t"}'
        % str(_park_fp).replace("\\", "\\\\"), encoding="utf-8")
    _stray = _mk("ZZ_stray_final.mp4")
    _plan = [q.name for q, _s, _r in health._janitor_plan(OUT, time.time())]
    check("a parked final is not swept", "ZZ_parkedvid_final.mp4" not in _plan,
          _plan[:6])
    check("a parked final keeps its cuts file",
          "ZZ_parkedvid_cuts.json" not in _plan, _plan[:6])
    check("an unparked final IS swept", "ZZ_stray_final.mp4" in _plan,
          _plan[:6])

    # ---- 3. archiving a final archives its papers with it ----
    _fam = _mk("ZZ_family_final.mp4")
    _fcuts = _mk("ZZ_family_cuts.json", text='{"cuts": [], "lines": []}')
    _fmeta = _mk("ZZ_family_final.mp4.meta.json", text='{"localizations": {}}')
    _fgate = _mk("ZZ_family_final.gate.json", text='{"verdict": "PASS"}')
    _fspot = _mk("lines.txt", parent=OUT / "ZZ_family_spotcheck",
                 text="[1] (hook) the whole spoken line, untruncated")
    _backdate_dir(OUT / "ZZ_family_spotcheck")
    _back["health_base"] = health.BASE_DIR
    _back["archive_dir"] = safe_state.archive_dir
    health.BASE_DIR = TMP
    safe_state.archive_dir = lambda: str(ARCH)
    _freed, _acts = health.janitor(dry_run=False)
    check("final moved into the archive",
          (ARCH / "ZZ_family_final.mp4").is_file()
          and not _fam.exists(), _acts[:2])
    check("cuts file archived beside it",
          (ARCH / "ZZ_family_cuts.json").is_file(),
          sorted(x.name for x in ARCH.iterdir())[:8])
    check("meta (localized titles) archived beside it",
          (ARCH / "ZZ_family_final.mp4.meta.json").is_file())
    check("gate receipt archived beside it",
          (ARCH / "ZZ_family_final.gate.json").is_file())
    check("spotcheck lines archived beside it",
          (ARCH / "ZZ_family_spotcheck" / "lines.txt").is_file())
    check("the archive is a copy, not a second park",
          not (OUT / "ZZ_stray_final.mp4").exists()
          and (ARCH / "ZZ_stray_final.mp4").is_file())

    # ---- 4. park -> janitor moves it -> --retry-parked ships it ----
    # (archive_dir stays pointed at the sandbox: that is the folder the
    # resolver has to be able to reach, which is the whole point.)
    health.BASE_DIR = _back["health_base"]
    OUT2 = TMP / "out2"
    (OUT2 / ".parked").mkdir(parents=True)
    _ship_fp = OUT2 / "ZZ_retryvid_final.mp4"
    _ship_fp.write_text("bytes")
    (OUT2 / "ZZ_retryvid_final.gate.json").write_text(
        '{"verdict": "PASS", "score": 96}', encoding="utf-8")
    main.OUTPUT_DIR = OUT2
    _emits = []
    failreceipt.emit = lambda *a, **k: _emits.append(a[:2]) or {}
    main._set_ship = lambda *a, **k: True
    _park_path = main.park_upload("ZZ_retryvid", str(_ship_fp),
                                  "Start 24 7 online business", "d", ["t"],
                                  "22", None, None, "gates red: TEST")
    check("park_upload wrote a record beside the video",
          bool(_park_path) and os.path.isfile(_park_path), _park_path)
    # the janitor does what it always does: archive the final, delete local
    shutil.move(str(_ship_fp), str(ARCH / "ZZ_retryvid_final.mp4"))
    check("the parked video is now invisible to its own record",
          not _ship_fp.exists())
    _seen = {}
    main.grandfather_ok = lambda f, t: (True, "")
    main._record_upload = lambda *a, **k: None
    upload_engine.get_authenticated_service = lambda *a, **k: object()
    upload_engine.load_localizations = lambda f: {}

    def _fake_upload(yt, path, title, *a, **kw):
        _seen["path"] = path
        _seen["localizations"] = kw.get("localizations")
        return "ZZFAKEID"

    upload_engine.upload_video = _fake_upload
    _class_stub = type("VS", (), {"__init__": lambda s: None,
                                 "mark_shipped_for_final":
                                     lambda s, f: None})
    _back["image_engine"] = sys.modules.get("image_engine")
    sys.modules["image_engine"] = type("IE", (),
                                       {"VideoSourcingSystem": _class_stub})()
    _summary = main.retry_parked()
    check("retry ships the archived video", "1 shipped" in _summary,
          _summary)
    check("it shipped the ARCHIVED path",
          _seen.get("path") == str(ARCH / "ZZ_retryvid_final.mp4"),
          _seen.get("path"))
    check("the park record is consumed once shipped",
          not os.path.exists(_park_path), _park_path)
    check("the park landed in the fail ledger while it waited",
          ("youtube", "gates red: TEST") in _emits, _emits)

    # ---- 5. found is not the same as allowed: a rejected park stays put ----
    _bad_fp = OUT2 / "ZZ_badvid_final.mp4"
    _bad_fp.write_text("bytes")
    (OUT2 / "ZZ_badvid_final.gate.json").write_text(
        '{"verdict": "FAIL", "failed": ["arithmetic"]}', encoding="utf-8")
    _bad_park = main.park_upload("ZZ_badvid", str(_bad_fp), "t", "d", ["t"],
                                 "22", None, None,
                                 "quality-gate FAIL: ['arithmetic']")
    shutil.move(str(_bad_fp), str(ARCH / "ZZ_badvid_final.mp4"))
    _seen.clear()
    _buf = io.StringIO()
    with contextlib.redirect_stdout(_buf):
        _summary2 = main.retry_parked()
    check("a rejected park is never shipped", "0 shipped" in _summary2,
          _summary2)
    check("it says the gate said no, not that the file is lost",
          "REJECTED" in _buf.getvalue() and "quality teeth" in _buf.getvalue(),
          [ln for ln in _buf.getvalue().splitlines() if "parked" in ln][-1:])
    check("the park record survives for the re-render",
          os.path.exists(_bad_park), _bad_park)
    check("but its pointer is repaired while it waits",
          json.loads(open(_bad_park, encoding="utf-8").read()).get("file")
          == str(ARCH / "ZZ_badvid_final.mp4"),
          json.loads(open(_bad_park, encoding="utf-8").read()).get("file"))
finally:
    health.BASE_DIR = _back.get("health_base", health.BASE_DIR)
    safe_state.archive_dir = _back.get("archive_dir", safe_state.archive_dir)
    main.OUTPUT_DIR = _back.get("main_out", main.OUTPUT_DIR)
    if "image_engine" in _back:
        sys.modules["image_engine"] = _back["image_engine"]
    shutil.rmtree(TMP, ignore_errors=True)

# ---------------------------------------------------------------------------
# PUBLIC LAW: a shape opinion cannot keep a video off the internet, and a
# missing proof cannot let one onto it. Measured 2026-12-16 -- the channel had
# published nothing for 21 days while 11 finished videos sat parked on
# ['hook_30s','twist','action_floor','bar:66<70'], and the one file that did
# get uploaded went out PRIVATE because upload_engine demanded a byte/run
# identity that no writer in the repo ever wrote. A rule nothing can satisfy is
# not a rule, it is a lock with no key. These checks run on throwaway
# directories and a fake YouTube: no network, no ledger, no upload.
# ---------------------------------------------------------------------------
import quality_gate

_pubtmp = Path(tempfile.mkdtemp(prefix="publiclaw_"))
try:
    def _mk(name, receipt, body=b"real rendered bytes"):
        fp = _pubtmp / name
        fp.write_bytes(body)
        if receipt is not None:
            # The reader looks for "<stem>.gate.json" beside the file, and the
            # files this law protects are named "<run>_final.mp4".
            (_pubtmp / (name.rsplit(".", 1)[0] + ".gate.json")).write_text(
                json.dumps(receipt), encoding="utf-8")
        return str(fp)

    # 1. shape-only FAIL is not a truth failure.
    _shapeF = _mk("shape_final.mp4", {"verdict": "FAIL", "failed": [
        "hook_30s", "twist", "action_floor", "bar:66<70",
        "hook:50<70 (rework the method line)"]})
    check("a shape-only FAIL receipt lets the video go public",
          upload_engine._gate_passes_for_video(_shapeF), _shapeF)
    _rcpt1 = json.loads(open(_shapeF.rsplit(".", 1)[0] + ".gate.json",
                             encoding="utf-8").read())
    check("and the legacy receipt gets its bytes bound, with the binding dated",
          _rcpt1.get("identity_bound") == "upload" and bool(
              _rcpt1.get("video_sha256")), _rcpt1.get("identity_bound"))

    # 2. a truth tooth still holds the door, identity or not.
    _truthF = _mk("truth_final.mp4", {"verdict": "FAIL",
                                      "failed": ["audio: NOT MEASURED"]})
    check("a dead microphone is still fatal",
          not upload_engine._gate_passes_for_video(_truthF), _truthF)
    check("a truth tooth is fatal even when everything else is clean",
          not upload_engine._gate_passes_for_video(_mk(
              "truth2_final.mp4", {"verdict": "FAIL", "failed": [
                  "hook_30s", "evidence", "bar:80<70"]})), "evidence")
    check("a FAIL that names no defect proves nothing and ships nothing",
          not upload_engine._receipt_allows_public({"verdict": "FAIL",
                                                    "failed": []}),
          "empty failed list")

    # 3. PASS is not enough if the bytes are not the judged bytes.
    _drift = _mk("drift_final.mp4", {"verdict": "PASS", "failed": [],
                                     "video_sha256": "0" * 64,
                                     "run_id": ""})
    check("a PASS receipt for different bytes is not a PASS for these bytes",
          not upload_engine._gate_passes_for_video(_drift), _drift)
    check("no receipt at all is not public",
          not upload_engine._gate_passes_for_video(_mk("bare_final.mp4",
                                                       None)), "bare")

    # 4. the split itself, on the names the gate really files.
    _fatal, _reported = main.merge_teeth_split(
        ["hook_30s", "twist", "audio: NOT MEASURED", "cadence",
         "hook:50<70 (rework the method line)", "arithmetic", "graphics",
         "bar:66<70", "title_lint: feed truncates"])
    check("opinions report", _reported == ["hook_30s", "twist", "cadence",
                                           "hook:50<70 (rework the method line)",
                                           "graphics", "bar:66<70"], _reported)
    check("facts decide", _fatal == ["audio: NOT MEASURED", "arithmetic",
                                     "title_lint: feed truncates"], _fatal)
    check("a truth tooth cannot escape on a suffix",
          quality_gate.fatal_teeth(["audio: NOT MEASURED"])
          == ["audio: NOT MEASURED"], quality_gate.fatal_teeth(
              ["audio: NOT MEASURED"]))
    check("a shape list cannot be mistaken for a verdict",
          quality_gate.fatal_teeth(["hook_30s", "bar:66<70"]) == [],
          quality_gate.fatal_teeth(["hook_30s", "bar:66<70"]))

    # 5. promotion is earned, never asked for. The fake YouTube counts calls:
    # an unproven file must not even reach the API.
    class _NoApi:
        calls = 0

        def videos(self):
            _NoApi.calls += 1
            raise AssertionError("the API was reached without a bound receipt")

    _unproven = _mk("unproven_final.mp4", {"verdict": "FAIL",
                                           "failed": ["silence"]})
    _r1 = upload_engine.set_privacy("VID_UNPROVEN", _unproven, "public",
                                    youtube=_NoApi())
    check("public is refused before the network is touched",
          _r1["ok"] is False and _NoApi.calls == 0, _r1)
    check("and it says which door it hit",
          "gate receipt" in _r1["why"], _r1["why"])

    class _FakeYT:
        """One object that behaves like the API: update() records what was
        asked, list() answers with the state the channel actually holds. A
        channel that refuses to move is modelled with `stay`."""

        def __init__(self, state, stay=False):
            self.state = state
            self.stay = stay
            self.written = []

        def videos(self):
            return self

        def update(self, part=None, body=None):
            self.written.append((part, body))
            if not self.stay:
                self.state = (body or {}).get("status", {}).get("privacyStatus")
            return self

        def list(self, part=None, id=None):  # noqa: A002
            return self

        def execute(self):
            return {"items": [{"status": {"privacyStatus": self.state}}]}

    _earned = _mk("earned_final.mp4", None)
    # Bound at gate time, the way main.py now writes it: the digest is computed
    # from the bytes that exist, so the receipt is written AFTER the file.
    (_pubtmp / "earned_final.gate.json").write_text(json.dumps(
        {"verdict": "FAIL", "failed": ["hook_30s", "bar:66<70"],
         "video_sha256": upload_engine._file_sha256(_earned)}),
        encoding="utf-8")
    _yt = _FakeYT("public")
    with contextlib.redirect_stdout(io.StringIO()):
        _r2 = upload_engine.set_privacy("VID_EARNED", _earned, "public",
                                        youtube=_yt)
    check("a proven file can be promoted",
          _r2["ok"] is True and _r2["privacy"] == "public", _r2)
    check("it writes the status it was asked for",
          _yt.written and _yt.written[0][1]["status"]["privacyStatus"]
          == "public", _yt.written[:1])
    _yt2 = _FakeYT("private", stay=True)
    with contextlib.redirect_stdout(io.StringIO()):
        _r3 = upload_engine.set_privacy("VID_LIE", _earned, "public",
                                        youtube=_yt2)
    check("it reports what YouTube says, not what it wrote",
          _r3["ok"] is False and _r3["privacy"] == "private", _r3)
    with contextlib.redirect_stdout(io.StringIO()):
        _r4 = upload_engine.set_privacy("VID_ANY", _truthF, "private",
                                        youtube=_FakeYT("private"))
    check("hiding your own video never needs a receipt",
          _r4["ok"] is True, _r4)

    # 6. the law is written in the files, not just in the behaviour above.
    _qg = open(os.path.join(BASE, "quality_gate.py"), encoding="utf-8").read()
    check("planted: the verdict belongs to the truth teeth",
          '_verdict = "FAIL" if _fatal else "PASS"' in _qg, "verdict line")
    check("and the receipt reports what vetoed versus what was reported",
          '"fatal": _fatal, "shape": _shape' in _qg, "fatal/shape keys")
    _ue = open(os.path.join(BASE, "upload_engine.py"),
               encoding="utf-8").read()
    _reader = _ue.split("def _gate_passes_for_video")[1].split(
        "def _bind_identity")[0]
    check("planted: the public rule reads the split, not the bare word PASS",
          "_receipt_allows_public(proof)" in _reader, _reader[:80])
    check("planted: an unbound legacy receipt is bound, never guessed past",
          "_bind_identity(candidate, path, expected_run)" in _reader
          and "proof[\"video_sha256\"] = digest" in _ue, "binder")
    _mains = open(os.path.join(BASE, "main.py"), encoding="utf-8").read()
    check("planted: the merge door stamps the bytes it judged",
          '_gate["video_sha256"] = ' in _mains
          and '_gate["run_id"] = ' in _mains, "receipt stamp")
    # Pinned separately because the name it called was never bound in this
    # module (it lives in upload_engine), so the assignment raised NameError,
    # was swallowed by the step's own guard, and every receipt this machine
    # wrote carried a run id and no digest. An assignment that cannot run is
    # not a rule. Measured 2026-12-16.
    check("and the digest helper it stamps with is reachable from here",
          "from upload_engine import _file_sha256" in _mains, "dead name")
    check("planted: a park that ships starts its variety clock",
          "from director import mark_delivered as _mkDR" in _mains,
          "retry_parked delivery")
except Exception as _ePL:  # noqa: BLE001
    check("public law ran", False, _ePL)
finally:
    shutil.rmtree(_pubtmp, ignore_errors=True)

print("FAILURES:", fails if fails else "none — a park can find its video")
sys.exit(1 if fails else 0)
