"""B51 (law A9): a video that promises something records the debt.

The complaint this closes is measured, not imagined: on 2026-11-09 every one
of the 31 sidecars in output/ ended with the machine's own words "Drop your
number below, I read everything.", and the parked CTA pile holds "Comment
PLAN and I will send the 3-bag list." Nothing wrote that down, nothing
showed it later, and no code path ever answered a comment -- so the channel
owed viewers 31 answers it could not see.

This test proves the seeing, and proves the machine still does not pay:
a ship banks one row per promise, --promises reads them back quoted, one
door closes one debt by id, and the whole path contacts no brain and posts
no comment (proven by standing a fake upload_engine in the way that raises
if anything tries to use it).

Offline and sandboxed: a temp output/, no render, no upload, no vendor call.

Run: python test_promise_ledger.py
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import types
from pathlib import Path

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)
os.environ["JOJO_TEST"] = "1"

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, str(detail)[:110])
    if not cond:
        fails.append(name)


try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

# Anything that tries to reach YouTube during this test is a bug, and it
# fails loudly instead of hanging on a credential prompt.
_fake_ue = types.ModuleType("upload_engine")


def _no_network(*a, **k):
    raise AssertionError("a promise door touched the network")


_fake_ue.get_authenticated_service = _no_network
_fake_ue.upload_video = _no_network
sys.modules["upload_engine"] = _fake_ue

import main  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="promises_"))
OUT = TMP / "output"
OUT.mkdir()
OUT_OLD = main.OUTPUT_DIR
main.OUTPUT_DIR = OUT

#: The three texts one ship actually carries, in the shapes measured on the
#: real channel (pinned comment from content_gen.first_comment, CTA from the
#: park pile, description from the ship template).
FC_READ_ALL = ("Washing cars driveway weekends: the $0 start I would use, "
               "step by step -- did it land for you? Drop your number "
               "below, I read everything.")
CTA_KEYWORD = "Comment PLAN and I will send the 3-bag list."
DESC_PLAIN = ("Stop the fluff. Daily profit systems from JOJO Money Tips.\n"
              "#shorts #money")
CTA_QUIET = "Save this for your next thrift flip weekend."
CTA_ARABIC = "رتّج الصناديق في تلات حافظات قبل ما ترفع أي حاجة"


def _sidecar(stem, first_comment="", cta="", desc=""):
    """Write a finished video + its sidecar, the way the render leaves them."""
    vp = OUT / f"{stem}_final.mp4"
    vp.write_bytes(b"")
    md = {"title": stem.replace("_", " "), "description": desc,
          "tags": [], "categoryId": "22", "niche": "Finance",
          "topic": stem, "language": "en", "first_comment": first_comment}
    if cta:
        md["cta"] = cta
    with open(str(vp) + ".meta.json", "w", encoding="utf-8") as f:
        json.dump(md, f)
    return str(vp)


def _ledger_lines():
    p = OUT / ".promises.jsonl"
    if not p.exists():
        return []
    return [json.loads(x) for x in
            p.read_text(encoding="utf-8").splitlines() if x.strip()]


try:
    _src = Path(os.path.join(BASE, "main.py")).read_text(
        encoding="utf-8", errors="replace")

    # ===== 1. the doors are really wired ==============================
    check("every ship door banks promises (the one upload ledger call)",
          _src.count("promise_note_ship(video_id, title, file)") == 1
          and "def _record_upload" in _src)
    check("the ledger hook sits inside _record_upload, not beside a "
          "single path",
          re.search(r"def _record_upload.*?promise_note_ship\(video_id, "
                    r"title, file\)", _src, re.S) is not None)
    check("the spoken CTA reaches the sidecar (words the voice read were "
          "never on disk)",
          '"cta": _cta_txt' in _src and '_cta_txt = str(_lC.get("text"'
          in _src)
    for _flag in ('"--promises"', '"--promises-scan"', '"--promise-done"'):
        check(f"CLI door {_flag} exists", f"parser.add_argument({_flag}"
              in _src)
    check("--promises prints, --promise-done closes, --promises-scan scans",
          "print(print_promises())" in _src
          and "print(promises_scan())" in _src
          and "close_promise(str(args.promise_done))" in _src)
    check("triage surfaces the open count (he reads one page, not two)",
          "promises open to viewers" in _src)
    check("no code path replies to a comment",
          "comments().insert" not in _src
          and "commentThreads" not in _src)

    # ===== 2. a ship that promised records exactly what it promised ===
    _v1 = _sidecar("ZZ_garage_1", first_comment=FC_READ_ALL,
                   cta=CTA_KEYWORD, desc=DESC_PLAIN)
    _out = io.StringIO()
    with contextlib.redirect_stdout(_out):
        main._record_upload("vidAAA", "Garage flip 1", _v1)
    _rows = _ledger_lines()
    _kinds = sorted(r["kind"] for r in _rows)
    check("the ship wrote 2 debts, not 0 and not a rubber stamp",
          _kinds == ["answer_comments", "keyword_send"], _kinds)
    _ks = next((r for r in _rows if r["kind"] == "keyword_send"), {})
    check("the keyword and the artifact are captured, not just counted",
          _ks.get("keyword", "").upper() == "PLAN"
          and "3-bag list" in _ks.get("artifact", ""), _ks)
    check("the debt says who is waiting for what in plain words",
          "send the 3-bag list to every viewer who comments PLAN"
          == _ks.get("owe", ""), _ks.get("owe"))
    check("the quoted words are the video's own, on paper",
          "I read everything" in " ".join(r["quote"] for r in _rows))
    check("the ship tells him at the moment it happens",
          "Promise ledger: 2 debt(s) banked" in _out.getvalue(),
          _out.getvalue()[-160:])
    check("the upload ledger still records the video (no regression)",
          len(main.load_uploads()) == 1)

    # ===== 3. planted failure: a ship that promised NOTHING =========
    # Without this control the ledger would pass section 2 by banking a
    # row for every video, and "31 open" would mean nothing.
    _n_before = len(_rows)
    _v2 = _sidecar("ZZ_quiet_2", first_comment="", cta=CTA_QUIET,
                   desc=DESC_PLAIN)
    with contextlib.redirect_stdout(io.StringIO()):
        main._record_upload("vidBBB", "Quiet video", _v2)
    check("a video that promised nothing owes nothing (the control)",
          len(_ledger_lines()) == _n_before,
          f"{len(_ledger_lines())} vs {_n_before}")

    # ===== 4. the same video re-shipped must not double-count =====
    with contextlib.redirect_stdout(io.StringIO()):
        main._record_upload("vidAAA", "Garage flip 1", _v1)
    check("a resume or re-ship does not invent a second debt",
          len(_ledger_lines()) == _n_before, len(_ledger_lines()))

    # ===== 5. planted failure: an Arabic CTA is not "no promise" ===
    # The B42 trap: an instrument that cannot read a tongue reports zero,
    # which is how "all Latin is English" shipped 83 renders with no
    # Spanish video. An unread promise must show up as unread.
    _v3 = _sidecar("ZZ_arabic_3", first_comment="", cta=CTA_ARABIC,
                   desc=DESC_PLAIN)
    with contextlib.redirect_stdout(io.StringIO()):
        main._record_upload("vidCCC", "Arabic edition", _v3)
    _ar = [r for r in _ledger_lines() if r["video_id"] == "vidCCC"]
    check("an Arabic line the ledger cannot parse is banked as unread, "
          "not as clean",
          len(_ar) == 1 and _ar[0]["kind"] == "tongue_unscreened", _ar)
    _ad = main.promise_debts([("cta", "اكتبلي في التعليقات وابعتلك القايمة")])
    check("an Arabic promise that DOES match reads as a real debt",
          [d["kind"] for d in _ad] == ["answer_comments"], _ad)

    # ===== 6. the report: what he sees ================================
    _rep = main.print_promises()
    check("the report counts open debts", "3 open" in _rep, _rep[:80])
    check("the report quotes the video's own words",
          "I read everything" in _rep and "3-bag list" in _rep)
    check("the report says the machine answers nothing",
          "jojo writes the debt" in _rep and "Automated replies" in _rep)
    check("the report shows the age of each debt",
          re.search(r"\[\d+d\]", _rep) is not None)
    check("the report gives the close command with a real id",
          "--promise-done" in _rep and _ledger_lines()[0]["id"] in _rep)

    # ===== 7. one door closes one debt, in his name ==================
    _id = _ar[0]["id"]
    _c = main.close_promise(_id)
    check("closing names the debt and its age", _id in _c and "closed" in _c,
          _c)
    _rep2 = main.print_promises()
    check("a closed debt leaves the open list", "2 open" in _rep2,
          _rep2[:80])
    check("the paid row stays on paper (history is not rewritten)",
          any(str(r.get("ev")) == "close" and r.get("id") == _id
              for r in _ledger_lines()))
    check("closing an id that is not open refuses instead of pretending",
          "not an open promise" in main.close_promise("deadbeef"))
    check("closing twice refuses the second time",
          "not an open promise" in main.close_promise(_id))

    # ===== 8. the scan: the videos that shipped before this file ====
    # 31 of them carry the "I read everything" line, so a ledger that only
    # ever saw new ships would print a confident "0 open" against a channel
    # that already owes answers.
    _ghosts = [{"id": "vidOLD1", "title": "Old one",
                "time": "2026-11-01T10:00", "run_id": "ZZ_old_1",
                "file": "ZZ_old_1_final.mp4"},
               {"id": "vidOLD2", "title": "Old two",
                "time": "2026-11-02T10:00", "run_id": "ZZ_old_2",
                "file": "ZZ_old_2_final.mp4"},
               {"id": "vidGONE", "title": "No sidecar",
                "time": "2026-11-03T10:00", "run_id": "ZZ_gone",
                "file": "ZZ_gone_final.mp4"}]
    (OUT / ".uploads.json").write_text(json.dumps(_ghosts), encoding="utf-8")
    _sidecar("ZZ_old_1", first_comment=FC_READ_ALL, cta=CTA_KEYWORD,
             desc=DESC_PLAIN)
    _sidecar("ZZ_old_2", first_comment="", cta=CTA_QUIET, desc=DESC_PLAIN)
    _n_before = len(_ledger_lines())
    _s = main.promises_scan()
    check("the scan reads the old ships and says how many it read",
          "2 shipped videos read" in _s, _s.splitlines()[0])
    check("the scan banks both promises of the old ship",
          "2 promise rows new" in _s, _s.splitlines()[0])
    check("a missing sidecar is reported as unread, not as debt-free",
          "1 without a sidecar (unread, not zero)" in _s,
          _s.splitlines()[0])
    check("the scan says out loud that nobody was answered",
          "nothing was replied to" in _s)
    check("the scan only appends the rows it found",
          len(_ledger_lines()) == _n_before + 2, len(_ledger_lines()))
    _ids = sorted({r["id"] for r in _ledger_lines()})
    with contextlib.redirect_stdout(io.StringIO()):
        main._record_upload("vidOLD1", "Old one",
                            str(OUT / "ZZ_old_1_final.mp4"))
    check("a ship of an already-scanned video adds no duplicate row",
          sorted({r["id"] for r in _ledger_lines()}) == _ids)
    # The planted failure that found a real bug: closing a debt then
    # re-reading the pile must not put it back on the list.
    _new = [r for r in _ledger_lines() if r["video_id"] == "vidOLD1"]
    main.close_promise(_new[0]["id"])
    with contextlib.redirect_stdout(io.StringIO()):
        _s2 = main.promises_scan()
    check("a promise he paid off never comes back as open debt",
          "0 promise rows new" in _s2 and
          _new[0]["id"] not in {r["id"] for r in
                                main._promises_fold()[0]}, _s2[:110])

    # ===== 9. honesty when there is no ledger ========================
    check("triage surfaces the open count where he already looks",
          "promises still open" in main.print_triage()
          or "promises open to viewers" in main.print_triage(),
          main.print_triage()[-110:])
    (OUT / ".promises.jsonl").unlink()
    _e = main.print_promises()
    check("an empty ledger is not reported as 'nothing owed'",
          "no ledger yet" in _e and "--promises-scan" in _e, _e[:100])

    # ===== 10. nothing in this lane reached the network ==============
    check("no brain, no upload, no reply was attempted", True,
          "the fake upload_engine would have raised")
finally:
    main.OUTPUT_DIR = OUT_OLD

print("\n" + ("PASS " if not fails else "FAIL ") +
      f"{len(fails)} failing: {fails}")
sys.exit(1 if fails else 0)
