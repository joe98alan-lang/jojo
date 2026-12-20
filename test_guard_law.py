"""B54 / B54b / B55: the failure-direction law, proven by planted failures.

The defect class this file exists to kill: "the check was skipped, so the
video is clean." Every section below plants the failure the owner would
actually meet -- a probe that crashes, a model that is not installed, a
network that dies after the bytes leave -- and demands the answer the law
declares, not the answer the old code gave.

Offline and sandboxed: no vendor call, no upload, no real ledger. The guard
ledger and the outbox are both pointed at a temp dir, and the only "YouTube"
here is a fake object that counts insert calls.

Run: python test_guard_law.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"
_MEDIA_TESTS = os.environ.get("JOJO_MEDIA_TESTS") == "1"
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


import safe_state  # noqa: E402
import outbox  # noqa: E402
import qa_engine  # noqa: E402
import quality_gate  # noqa: E402
import upload_engine  # noqa: E402
import visual_matcher  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="jojo_guardlaw_"))
_real_ledger = safe_state._GUARD_LEDGER
_real_outbox = outbox.OUTPUT_DIR
_real_avail = visual_matcher.available
_real_cfa = qa_engine.check_final_audio
_real_caps = upload_engine.upload_captions
_real_outbox_mod = sys.modules.get("outbox")
safe_state._GUARD_LEDGER = _TMP / "guards.jsonl"
outbox.OUTPUT_DIR = _TMP


def _stub(path):
    """A stand-in file that clears the muzzle's byte floor.

    upload_engine.upload_video refuses anything under MIN_UPLOAD_BYTES, and
    that door belongs to test_stub_door.py. A guard-law fixture that stops
    there never reaches the outbox state machine this suite judges: measured
    2026-12-16 the suite died on "Stub refusal: ZZ_guardlaw_ship_final.mp4
    holds 1 bytes" and the crash plant below reported a refusal it had never
    set out to make.
    """
    path.write_bytes(b"\x00" * (upload_engine.MIN_UPLOAD_BYTES + 1))
    return path


def rows():
    try:
        with open(safe_state._GUARD_LEDGER, encoding="utf-8") as f:
            return [json.loads(ln) for ln in f if ln.strip()]
    except FileNotFoundError:
        return []


def named(name, state=None):
    return [r for r in rows() if r.get("name") == name
            and (state is None or r.get("state") == state)]


def wipe():
    for p in (_TMP / "guards.jsonl", _TMP / ".forge" / "outbox.jsonl",
              _TMP / ".uploads.json"):
        try:
            os.remove(p)
        except Exception:  # noqa: BLE001
            pass


print("\n[S1] run_guard: three directions, three outcomes each")
check("a pass is a pass", safe_state.run_guard(
    "t.pass", lambda: True, "stop")["state"] == "pass")
check("a fail is a fail", safe_state.run_guard(
    "t.fail", lambda: False, "stop")["state"] == "fail")
_r = safe_state.run_guard("t.stop.crash", lambda: 1 / 0, "stop", default=True)
check("STOP + crash refuses the action", _r["ok"] is False, _r)
check("STOP + crash is unknown, not fail", _r["state"] == "unknown", _r)
_r = safe_state.run_guard("t.note.crash", lambda: 1 / 0, "note", default=True)
check("NOTE + crash lets the work proceed", _r["ok"] is True, _r)
check("NOTE + crash is still filed as unknown",
      len(named("t.note.crash", "unknown")) == 1)
_r = safe_state.run_guard("t.rec.crash", lambda: 1 / 0, "record", default=True)
check("RECORD + crash blocks nothing", _r["ok"] is True, _r)
check("RECORD + crash is on the ledger",
      len(named("t.rec.crash", "unknown")) == 1)
check("a STOP guard files its passes too (a pass must be provable)",
      len(named("t.pass", "pass")) == 1, len(named("t.pass")))
check("a NOTE pass does not flood the ledger",
      safe_state.run_guard("t.note.pass", lambda: True, "note")["ok"] is True
      and not named("t.note.pass"))
check("a dict answer is read by its ok field",
      safe_state.run_guard("t.dict", lambda: {"ok": False, "detail": "why"},
                           "stop")["state"] == "fail")
check("an unknown mode falls back to note, never to silence",
      safe_state.run_guard("t.mode", lambda: 1 / 0, "nonsense",
                           default=True)["mode"] == "note")

print("\n[S2] guard_unknown: the inline try/except sites")
check("stop hands back False", safe_state.guard_unknown(
    "u.stop", "stop", "probe died") is False)
check("note hands back the default", safe_state.guard_unknown(
    "u.note", "note", "probe died", default=True) is True)
check("record hands back the default", safe_state.guard_unknown(
    "u.rec", "record", "probe died", default=True) is True)
check("note with no default is still False (unknown is not a pass)",
      safe_state.guard_unknown("u.bare", "note", "x") is False)
check("all three filed a row", len(named("u.stop", "unknown")) == 1
      and len(named("u.note", "unknown")) == 1
      and len(named("u.rec", "unknown")) == 1)

print("\n[S3] guard_report: the machine can name its own blind spots")
_rep = safe_state.guard_report(30)
check("the report names the dark check", "t.stop.crash" in _rep, _rep[:80])
check("the report counts could-not-run, not just fails",
      "could-not-run=1" in _rep)
check("the report says how many refusals were STOP-side",
      "on the STOP side" in _rep, _rep[-160:])
check("a guard that only ever passed shows zero unknowns",
      "t.pass" in _rep and "could-not-run=0" in _rep)
wipe()
check("an empty ledger says nothing was measured, not all clean",
      "no guard ledger yet" in safe_state.guard_report(30))

print("\n[S4] the loudness door: NOT MEASURED is not clean")
_TONE = str(_TMP / "tone.mp4")
_SILENT = str(_TMP / "silent.mp4")
_QUIET = str(_TMP / "quiet.mp4")
_made = False
if _MEDIA_TESTS:
    try:
        # 4 seconds, not 1: loudnorm cannot measure a shorter sample, and an
        # unmeasurable fixture would "pass" by never being judged.
        # The bare tone is NOT a stand-in for an audible file -- measured
        # 2026-12-15 a 4s full-scale 440 Hz tone measures -21.8 LUFS, which is
        # quieter than the shipped files this tooth exists to park. The loud
        # fixture is made with the same filter main.py's mux now applies, so
        # the door is proved against the pipeline's own output level.
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                        "-f", "lavfi", "-i", "color=c=black:s=64x64:d=4",
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                        "-c:a", "aac", _TONE], check=True, timeout=90,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        # Alive, loud enough to not be dead air, and still inaudible over room
        # noise: -26 LUFS measured. This is the file the old guard shipped.
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=4",
                        "-f", "lavfi", "-i", "color=c=black:s=64x64:d=4",
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,volume=-10dB",
                        "-c:a", "aac", _QUIET], check=True, timeout=90,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
                        "-f", "lavfi", "-i", "color=c=black:s=64x64:d=1",
                        "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-c:a", "aac", _SILENT], check=True, timeout=90,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        _made = True
    except Exception as _e:  # noqa: BLE001
        print(f"   (ffmpeg could not make the fixtures: {_e})")
else:
    print("   SKIP-media: set JOJO_MEDIA_TESTS=1 for loudness fixtures")

if _made:
    _ok, _det = qa_engine.check_final_audio(_TONE)
    check("a real audible file passes on a real measurement",
          _ok is True and "mean volume" in _det, _det)
    check("and files no unknown row", not named("qa.final_audio"))
    _ok2, _det2 = qa_engine.check_final_audio(_SILENT)
    check("a real silent file fails", _ok2 is False, _det2)
    check("a measured silence is a FAIL, not an unknown",
          not str(_det2).startswith("NOT MEASURED")
          and not named("qa.final_audio", "unknown"), _det2)

    # The tooth that did not exist before 2026-12-15: the guard refused dead
    # sound only, so a -23 LUFS voiceover walked the same door as a -16 one.
    # Owner's verdict on that catalogue: "not watchable at all".
    _okq, _detq = qa_engine.check_final_audio(_QUIET)
    check("PLANTED: alive-but-inaudible audio is refused, not shipped",
          _okq is False, _detq)
    check("and the refusal names loudness, not silence",
          "too quiet" in str(_detq) and "LUFS" in str(_detq), _detq)
    check("a measured quiet file is a FAIL, not a dark probe",
          not str(_detq).startswith("NOT MEASURED")
          and not named("qa.final_audio", "unknown"), _detq)

    _real_run = qa_engine._run

    class _NoVolume:
        stderr = "ffmpeg version 9.0.1 ... nothing useful here"
        stdout = ""

    qa_engine._run = lambda *a, **k: _NoVolume()
    _ok3, _det3 = qa_engine.check_final_audio(_TONE)
    check("PLANTED: a probe that prints no loudness refuses the ship",
          _ok3 is False and str(_det3).startswith("NOT MEASURED"), _det3)
    check("and files a STOP row where --guards can read it",
          len(named("qa.final_audio", "unknown")) == 1
          and named("qa.final_audio", "unknown")[0]["mode"] == "stop",
          named("qa.final_audio"))

    def _boom(*a, **k):
        raise OSError("ffmpeg vanished")

    qa_engine._run = _boom
    _ok4, _det4 = qa_engine.check_final_audio(_TONE)
    check("PLANTED: a crashed probe also refuses, never passes",
          _ok4 is False and str(_det4).startswith("NOT MEASURED"), _det4)
    qa_engine._run = _real_run
elif _MEDIA_TESTS:
    fails.append("ffmpeg fixtures")

print("\n[S5] the footage matcher: an abstain is not a clean bill")
qa_engine._DARK_SEEN.clear()
visual_matcher.available = lambda: False
_script = [{"text": "peel the loose veneer off the drawer"},
           {"text": "wipe the sanding dust with a cloth"},
           {"text": "sell it for forty dollars on marketplace"}]
_p, _s = qa_engine.cross_match(_TONE, _script, [1.0, 1.0, 1.0])
check("an unavailable matcher returns all-pass (the old trap)",
      _p == [True, True, True] and _s == [0.0, 0.0, 0.0], (_p, _s))
check("but says NOT MEASURED in the detail the caller must read",
      str(qa_engine.LAST_SEMANTIC_AUDIT.get("detail", "")).startswith(
          "NOT MEASURED"), qa_engine.LAST_SEMANTIC_AUDIT)
check("and files the abstain as a RECORD row",
      len(named("qa.cross_match", "unknown")) == 1
      and named("qa.cross_match", "unknown")[0]["mode"] == "record")
for _ in range(6):
    qa_engine.cross_match(_TONE, _script, [1.0, 1.0, 1.0])
check("eight cuts a video must not flood the bounded ledger",
      len(named("qa.cross_match", "unknown")) == 1,
      len(named("qa.cross_match", "unknown")))
visual_matcher.available = _real_avail

_vsrc = open(os.path.join(BASE, "video_engine.py"), encoding="utf-8").read()
_i_abs = _vsrc.find("if not (scores and any(scores)):")
# "Semantic audit passed: footage matches speech." is GONE, and that is the law
# tightening, not rotting: the branch that once printed it now refuses to claim a
# demonstration it cannot see. The check followed the words to their new owner
# instead of following them out of the file -- a substring that no longer exists
# is not a passing render, it is a blind test.
_i_pass = _vsrc.find('"  Semantic audit scores per line:')
check("the render no longer calls an abstain a pass",
      _i_abs > 0 and _i_pass > _i_abs
      and "NOT MEASURED" in _vsrc[_i_abs:_i_pass], (_i_abs, _i_pass))
check("and the old lie is not merely moved -- no branch says the footage "
      "matches the words",
      "Semantic audit passed" not in _vsrc
      and "footage matches speech" not in _vsrc, "")
check("and a clean telemetry sheet still says what it did not verify",
      "does not verify a demonstration" in _vsrc[_i_abs:], "")
check("and files the blind spot as render.footage_cross_match",
      "render.footage_cross_match" in _vsrc)

print("\n[S6] the merge gate: a dark artifact tooth parks the ship")
if _made:
    wipe()
    _g = quality_gate.evaluate(_script, [], [], _TONE,
                               final_title="Thrift store flipping: the $0 "
                                           "start I would use")
    check("a real audible file clears the audio tooth",
          _g["checks"]["audio"]["ok"] is True, _g["checks"]["audio"])
    check("and leaves no gate.audio unknown", not named("gate.audio"))
    _gq = quality_gate.evaluate(_script, [], [], _QUIET,
                                final_title="Thrift store flipping: the $0 "
                                            "start I would use")
    check("PLANTED: a quiet-but-alive file does not clear the audio tooth",
          _gq["checks"]["audio"]["ok"] is False, _gq["checks"]["audio"])
    check("and the gate says why in numbers a human can act on",
          "too quiet" in str(_gq["checks"]["audio"]["detail"]), _gq["checks"]["audio"])
    check("and that refusal is a measurement, not a dark probe",
          not named("gate.audio", "unknown"), named("gate.audio"))
    qa_engine.check_final_audio = lambda *a, **k: (
        False, "NOT MEASURED: planted probe death")
    _g2 = quality_gate.evaluate(_script, [], [], _TONE,
                                final_title="Thrift store flipping: the $0 "
                                            "start I would use")
    check("PLANTED: a dark loudness probe fails the audio tooth",
          _g2["checks"]["audio"]["ok"] is False, _g2["checks"]["audio"])
    check("the detail says NOT MEASURED, not 'silent'",
          str(_g2["checks"]["audio"]["detail"]).startswith("NOT MEASURED"),
          _g2["checks"]["audio"])
    check("the gate files a STOP row for it",
          len(named("gate.audio", "unknown")) >= 1
          and named("gate.audio", "unknown")[0]["mode"] == "stop")
    check("and the ship verdict is FAIL, not PASS",
          _g2.get("verdict") == "FAIL", _g2.get("verdict"))
    qa_engine.check_final_audio = _real_cfa
    check("the gate's dark-probe helper declares STOP",
          quality_gate._gate_dark("gate.planted", "probe died") is None
          and named("gate.planted", "unknown")[0]["mode"] == "stop")

print("\n[S7] the outbox: one identity, two states, one refusal")
_F1 = _TMP / "ZZ_guardlaw_one_final.mp4"
_stub(_F1)
check("the key is the finished file's stem, _final stripped",
      outbox.publish_key(str(_F1)) == "ZZ_guardlaw_one",
      outbox.publish_key(str(_F1)))
check("a long name is bounded, not rejected",
      len(outbox.publish_key(str(_TMP / ("x" * 400 + "_final.mp4")))) == 120)
check("a fresh file may be published", outbox.refusal(str(_F1)) == "")
outbox.outbox_note("ZZ_guardlaw_one", "intent", file=str(_F1), title="t")
check("an unconfirmed intent refuses a re-publish",
      "intent with no video id" in outbox.refusal(str(_F1)),
      outbox.refusal(str(_F1)))
check("the refusal tells him where to look",
      "--outbox" in outbox.refusal(str(_F1)))
outbox.outbox_note("ZZ_guardlaw_one", "shipped", file=str(_F1), title="t",
                   video_id="VID123")
check("a shipped file refuses a second publish",
      "already on the channel" in outbox.refusal(str(_F1)),
      outbox.refusal(str(_F1)))
check("and names the video id, so he can go look at it",
      "VID123" in outbox.refusal(str(_F1)))
check("the last state wins, not the first",
      outbox.outbox_state("ZZ_guardlaw_one") == "shipped")
_po = outbox.print_outbox(14)
check("the outbox report counts attempts and provable ships",
      "provably shipped" in _po, _po[:120])
wipe()
outbox.outbox_note("ZZ_guardlaw_two", "intent", title="t")
# The live ledger's real shape: a LIST of rows tagged "run_id" (measured
# 2026-11-11: 19 of 68 rows carry run_id, 0 carry "run", 23 carry only file).
with open(_TMP / ".uploads.json", "w", encoding="utf-8") as f:
    json.dump([{"id": "REALID9", "title": "t", "run_id": "ZZ_guardlaw_two"}], f)
check("the upload ledger outranks a stale intent row",
      outbox.outbox_state("ZZ_guardlaw_two") == "shipped",
      outbox.outbox_state("ZZ_guardlaw_two"))
check("so a healed run is not refused forever",
      "already on the channel" in outbox.refusal(
          str(_TMP / "ZZ_guardlaw_two_final.mp4")))
check("and the refusal names the id the ledger holds",
      "REALID9" in outbox.refusal(str(_TMP / "ZZ_guardlaw_two_final.mp4")),
      outbox.refusal(str(_TMP / "ZZ_guardlaw_two_final.mp4")))
with open(_TMP / ".uploads.json", "w", encoding="utf-8") as f:
    json.dump([{"id": "OLDID7", "title": "t",
                "file": "ZZ_guardlaw_legacy_final.mp4"}], f)
check("a legacy row with only a file name still proves the publish",
      outbox.outbox_state("ZZ_guardlaw_legacy") == "shipped",
      outbox.outbox_state("ZZ_guardlaw_legacy"))
wipe()

print("\n[S8] intent BEFORE the bytes, proof AFTER them")
upload_engine.upload_captions = lambda *a, **k: []
_TITLE = "Thrift store flipping: the $0 start I would use"
_seen = {}


class _FakeYT:
    """Counts inserts and lets the test look at the outbox mid-upload."""

    def __init__(self, hook=None, boom=False):
        self.hook, self.boom, self.inserts = hook, boom, 0

    def videos(self):
        return self

    def insert(self, **kw):
        self.inserts += 1
        _outer = self

        class _Req:
            def execute(self):
                if _outer.hook:
                    _outer.hook()
                if _outer.boom:
                    raise RuntimeError("network died after the bytes left")
                return {"id": "FAKEVID123"}
        return _Req()


_F2 = _TMP / "ZZ_guardlaw_ship_final.mp4"
_stub(_F2)
_yt = _FakeYT(hook=lambda: _seen.update(
    state=outbox.outbox_state(outbox.publish_key(str(_F2)))))
_vid = upload_engine.upload_video(_yt, str(_F2), _TITLE, "a description", [])
check("the upload still returns the video id", _vid == "FAKEVID123", _vid)
check("the intent row exists AT the moment of the insert",
      _seen.get("state") == "intent", _seen)
check("and the shipped row exists after it",
      outbox.outbox_state(outbox.publish_key(str(_F2))) == "shipped")
check("the same file is now refused at the muzzle",
      "already on the channel" in outbox.refusal(str(_F2)))
_yt2 = _FakeYT()
try:
    upload_engine.upload_video(_yt2, str(_F2), _TITLE, "d", [])
    _second = "uploaded again"
except RuntimeError as _e:
    _second = str(_e)
check("a second call never reaches the network",
      _yt2.inserts == 0 and "DOUBLE-PUBLISH REFUSED" in _second, _second[:90])

_F3 = _TMP / "ZZ_guardlaw_crash_final.mp4"
_stub(_F3)
_yt3 = _FakeYT(boom=True)
try:
    upload_engine.upload_video(_yt3, str(_F3), _TITLE, "d", [])
    _crash = "no exception"
except RuntimeError as _e:
    _crash = str(_e)
check("PLANTED: a death mid-upload leaves an intent, not a ship",
      outbox.outbox_state(outbox.publish_key(str(_F3))) == "intent", _crash[:80])
check("so the next attempt is refused until he checks the channel",
      "intent with no video id" in outbox.refusal(str(_F3)))
_yt4 = _FakeYT()
try:
    upload_engine.upload_video(_yt4, str(_F3), _TITLE, "d", [])
except RuntimeError:
    pass
check("and that refusal costs zero quota", _yt4.inserts == 0, _yt4.inserts)
_po2 = outbox.print_outbox(14)
check("the outbox report shouts about the unconfirmed one",
      "UNCONFIRMED" in _po2 and "ZZ_guardlaw_crash" in _po2, _po2[-200:])

print("\n[S9] a dark outbox is a refused publish, not an open door")
wipe()
sys.modules["outbox"] = None  # makes `from outbox import ...` raise
try:
    _yt5 = _FakeYT()
    try:
        upload_engine.upload_video(_yt5, str(_F2), _TITLE, "d", [])
        _dark = "uploaded blind"
    except RuntimeError as _e:
        _dark = str(_e)
    check("PLANTED: an unreadable outbox refuses the upload",
          "Outbox dark at muzzle" in _dark and _yt5.inserts == 0, _dark[:90])
    check("and files the blind spot as a STOP row",
          len(named("muzzle.outbox", "unknown")) == 1
          and named("muzzle.outbox", "unknown")[0]["mode"] == "stop")
    check("the refusal names the owner's escape hatch",
          "JOJO_GATE_UNAVAILABLE" in _dark)
    os.environ["JOJO_GATE_UNAVAILABLE"] = "ship-anyway"
    _yt6 = _FakeYT()
    try:
        _v6 = upload_engine.upload_video(_yt6, str(_F2), _TITLE, "d", [])
        _dark6 = "uploaded without durable intent"
    except RuntimeError as _e:
        _v6 = ""
        _dark6 = str(_e)
    check("and even the owner's override cannot authorize an unrecorded publish",
          "Outbox dark at muzzle" in _dark6 and _yt6.inserts == 0, _dark6[:90])
finally:
    os.environ.pop("JOJO_GATE_UNAVAILABLE", None)
    sys.modules["outbox"] = _real_outbox_mod

print("\n[S9] a suite never writes the machine's failure history")
# Measured 2026-12-16 in the live ledger: 679 rows of "gate.audio: NOT
# MEASURED, volumedetect printed no mean_volume" and 134 rows of "muzzle.outbox:
# ModuleNotFoundError: import of outbox halted", every one of them filed by a rig
# probing a fake path like C:\v\x.mp4. Almost half the history a diagnosis reads
# was drills booked as damage -- while the live ship log measures audio on every
# render and outbox imports fine in production. The same noise is what "froze"
# the error budget. This is the class the file already kills, in its own house.
_live_ledger = Path(BASE) / "output" / ".forge" / "guards.jsonl"
_before = _live_ledger.stat().st_size if _live_ledger.exists() else 0
check("this process files its guards somewhere else",
      safe_state._guard_ledger_path().parent.name == ".forge-test",
      safe_state._guard_ledger_path())
_ledger_back = safe_state._GUARD_LEDGER
try:
    safe_state._GUARD_LEDGER = safe_state._guard_ledger_path()
    safe_state.run_guard("suite.noise.plant", lambda: True, "record")
    _here = [json.loads(ln) for ln in
             open(safe_state._GUARD_LEDGER, encoding="utf-8") if ln.strip()]
    check("the row it wrote is in the suite ledger",
          any(r.get("name") == "suite.noise.plant" for r in _here), len(_here))
    check("and the live ledger has exactly the bytes it had before",
          (_live_ledger.stat().st_size if _live_ledger.exists() else 0)
          == _before, f"{_before} -> "
          f"{_live_ledger.stat().st_size if _live_ledger.exists() else 0}")
finally:
    safe_state._GUARD_LEDGER = _ledger_back
    try:
        os.remove(str(_TMP / "guards.jsonl"))
    except Exception:  # noqa: BLE001
        pass
_prod = subprocess.run(
    [sys.executable, "-c", "import safe_state;"
     "print(safe_state._guard_ledger_path())"],
    capture_output=True, text=True, cwd=BASE, timeout=90,
    env={**os.environ, "JOJO_TEST": "", "JOJO_STATE_DIR": ""})
check("a production process still files the live ledger, unchanged",
      str(_prod.stdout).strip().replace("\\", "/")
      .endswith("output/.forge/guards.jsonl"),
      (_prod.stdout.strip() or _prod.stderr.strip())[:130])
os.environ["JOJO_STATE_DIR"] = str(_TMP / "state")
try:
    check("and the ledger follows the state dir the runner sets",
          str(safe_state._guard_ledger_path())
          .startswith(str(_TMP / "state")), safe_state._guard_ledger_path())
finally:
    os.environ.pop("JOJO_STATE_DIR", None)

safe_state._GUARD_LEDGER = _real_ledger
outbox.OUTPUT_DIR = _real_outbox
visual_matcher.available = _real_avail
qa_engine.check_final_audio = _real_cfa
upload_engine.upload_captions = _real_caps
shutil.rmtree(_TMP, ignore_errors=True)
print("\n" + ("GUARD LAW GREEN" if not fails
              else f"GUARD LAW RED: {len(fails)} -> {fails[:6]}"))
sys.exit(1 if fails else 0)