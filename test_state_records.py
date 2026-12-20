"""State writes survive interruption; damaged history is never silent."""
import ast
import contextlib
import datetime
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
import error_budget
import safe_state

TREE = ast.parse((BASE / "main.py").read_text(encoding="utf-8"))
NAMES = {"park_upload", "park_script", "_park_line", "park_ship_with_paper",
         "park_repair", "_wallet_note", "print_wallet", "_load_ship_state",
         "_set_ship",
         # The state paths are production code, not fixture guesses: this suite
         # execs slices of main.py, so the helpers those functions call have to
         # ride along or the park simply never appears (measured 2026-12-15 --
         # park_upload swallowed its own NameError and returned "").
         "_state_root", "_park_dir", "_ship_state_path", "_dead_dir"}
fails = []


def check(name, condition, detail=""):
    print(("OK   " if condition else "FAIL ") + name + (f" {detail}" if detail else ""))
    if not condition:
        fails.append(name)


with tempfile.TemporaryDirectory(prefix="state_records_") as tmp:
    root = Path(tmp)
    forge = root / ".forge"
    forge.mkdir()
    ns = {"os": os, "json": json, "Path": Path, "BASE_DIR": root,
          "OUTPUT_DIR": root,
          "LAST_SHIP_VERSION": 1,
          # Read off the production file, not copied here: park_repair decides
          # "healed" by which teeth are left, and a stub list could buy a
          # heal the real gate would refuse.
          "SCRIPT_TRUTH_TEETH": next(
              ast.literal_eval(_n.value) for _n in TREE.body
              if isinstance(_n, ast.Assign)
              and getattr(_n.targets[0], "id", "") == "SCRIPT_TRUTH_TEETH"),
          "LAST_SHIP": {"v": 1, "status": "", "park": "", "video_id": ""},
          "_draft_teeth": lambda *a: (0, 0, []),
          "critic_pass": lambda lines, *a, **kw: lines}
    functions = [n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    exec(compile(ast.Module(body=functions, type_ignores=[]), "main.py", "exec"), ns)
    sheet = dict(calls=4, answered=3, refused=1, tok_in=10, tok_out=5,
                 tok_unknown=0, by_brain={}, by_purpose={}, wait_s=0)
    brain = SimpleNamespace(brain_sheet=lambda **kw: sheet, sheet_line=lambda row: "test wallet",
                            audit_script=lambda *a, **kw: {"scores": [2]},
                            reset_critic_calls=lambda *a: None)
    with patch.dict(os.environ, JOJO_TEST="1", JOJO_STATE_DIR=str(root)), \
            patch.object(safe_state, "_GUARD_LEDGER", forge / "guards.jsonl"), \
            patch.dict(sys.modules, {"script_ai": brain,
                                     "failreceipt": SimpleNamespace(emit=lambda *a, **kw: None)}):
        budget = error_budget._budget_file()
        good = error_budget._fresh(error_budget._period_start(error_budget._now()))
        error_budget._save_budget(good)
        original = budget.read_bytes()
        check("budget write includes its schema version", json.loads(original)["v"] == 1)
        with patch.object(safe_state.os, "replace", side_effect=OSError("planted interruption")):
            error_budget._save_budget(dict(good, requests_total=9))
        check("PLANTED: interrupted budget save preserves last complete file", budget.read_bytes() == original)
        for label, data in [("truncated", "{broken"), ("array", "[]"), ("missing fields", "{}"),
                            ("future version", json.dumps(dict(good, v=999))),
                            ("bad counter", json.dumps(dict(good, requests_total="zero"))),
                            ("bad period", json.dumps(dict(good, period_end="later")))]:
            budget.write_text(data, encoding="utf-8")
            result = error_budget._load_budget()
            check(label + " budget cannot reset the failure history", result["freeze"] and "unreadable" in result["freeze_reason"])
        budget.write_text(json.dumps(good), encoding="utf-8")
        check("existing unversioned budget remains readable", not error_budget._load_budget()["freeze"])

        ship = ns["_ship_state_path"]()
        ship.parent.mkdir(parents=True, exist_ok=True)
        ship.write_text(json.dumps({"status": "shipped", "video_id": "legacy"}),
                        encoding="utf-8")
        check("legacy ship state is readable and upgraded in memory",
              ns["_load_ship_state"](ship) == {"status": "shipped",
                                               "video_id": "legacy"})
        ship.write_text(json.dumps({"v": 999, "status": "future"}), encoding="utf-8")
        check("future ship state is not mistaken for a current decision",
              ns["_load_ship_state"](ship) == {})
        ship.write_text(json.dumps({"v": 1, "status": "", "park": "",
                                    "video_id": ""}), encoding="utf-8")
        ns["_set_ship"](status="shipped", park="", video_id="video-1")
        saved_ship = json.loads(ship.read_text(encoding="utf-8"))
        check("ship state is versioned and saved", saved_ship["v"] == 1
              and saved_ship["video_id"] == "video-1", saved_ship)
        before_ship = ship.read_bytes()
        with patch.object(safe_state.os, "replace", side_effect=OSError("planted interruption")):
            interrupted_save = ns["_set_ship"](status="parked", park="park.json", video_id="")
        check("PLANTED: interrupted ship save preserves the last complete decision",
              ship.read_bytes() == before_ship)
        check("interrupted ship save reports failure and rolls back memory",
              interrupted_save is False and ns["LAST_SHIP"]["status"] == "shipped")
        pipeline_source = (BASE / "main.py").read_text(encoding="utf-8")
        check("a failed per-run reset cannot leave stale shipped memory active",
              'if not _set_ship(status="", park="", video_id=""):' in pipeline_source
              and "SHIP STATE NOT RESET" in pipeline_source)
        ship.write_text("{broken", encoding="utf-8")
        damaged = ship.read_bytes()
        check("damaged ship history is preserved, never overwritten",
              ns["_set_ship"](status="shipped", park="", video_id="new") is False
              and ship.read_bytes() == damaged)
        ship.write_text(json.dumps({"v": 999, "status": "future"}),
                        encoding="utf-8")
        future = ship.read_bytes()
        check("future ship history cannot be overwritten by a current writer",
              ns["_set_ship"](status="shipped", park="", video_id="new") is False
              and ship.read_bytes() == future)
        ship.write_bytes(before_ship)

        args = ("run", "clip.mp4", "Title", "", [], "22", None, None, "test")
        parked = Path(ns["park_upload"](*args))
        check("upload park is versioned and persisted", parked.exists() and json.loads(parked.read_text())["v"] == 1)
        # The park record is now an EVIDENCE record: `park_repair` validates
        # every line against the topic's saved snapshot before it touches a
        # word, so this suite's repair fixture carries a quote and a shot like
        # a real draft does. The check below is about delivery accounting, and
        # it only measures that if the repair actually reaches the write.
        import research_engine as _reS
        _snapS = {"topic": "Topic", "engine": "web", "facts": [
            {"text": "A test sentence about 3 labelled crates.",
             "url": "https://example.org/test"}]}
        _sidS = _reS.evidence_sources(_snapS)[0]["id"]
        script = [_reS.draft_line({
            "section": "hook", "text": "Sort the boxes into 3 crates.",
            "claim_type": "factual",
            "support": [{"source_id": _sidS, "quote": "3 labelled crates"}],
            "support_note": "The count comes from the retrieved page.",
            "demonstration_required": {
                "starting_state": "Floor covered in loose boxes",
                "action": "Label 3 crates and sort every box into them",
                "observable_result": "3 closed crates lined up"}})]
        with patch.object(_reS, "load_cached", lambda *a, **k: _snapS):
            script_path = Path(ns["park_script"]("draft", "Topic", "Home", script, "Title", [], "test"))
            check("script park is versioned and persisted", script_path.exists() and json.loads(script_path.read_text())["v"] == 1)
            check("script park keeps the line's quote and shot",
                  (json.loads(script_path.read_text())["script"][0].get("support")
                   or [{}])[0].get("quote") == "3 labelled crates",
                  json.loads(script_path.read_text())["script"][0])
            before = script_path.read_bytes()
            with patch.object(safe_state.os, "replace", side_effect=OSError("planted interruption")):
                outcome = {}
                result = ns["park_repair"](str(script_path), outcome=outcome)
                check("unwritten repair never reports delivery",
                      outcome["delivered"] == 0 and "unwritten" in result,
                      result[:120])
            check("interrupted repair preserves the original draft", script_path.read_bytes() == before)
        with patch.object(safe_state, "write_json", return_value=False):
            check("PLANTED: no park file means no success", not ns["park_ship_with_paper"](*args))

        row = ns["_wallet_note"]("run", "Topic", "Home", "shipped")
        wallet = forge / "wallet.jsonl"
        check("wallet is versioned and uses the locked ledger writer", row["v"] == 1 and "_hash" in json.loads(wallet.read_text()))
        ns["_wallet_note"]("run", "Topic", "Home", "shipped")
        before = wallet.read_bytes()
        with wallet.open("a", encoding="utf-8") as f:
            f.write("{broken\n[]\n" + json.dumps(dict(row, v=999)) + "\n")
        report = ns["print_wallet"]()
        check("wallet reports damaged and unknown-version rows", "INCOMPLETE: 3" in report)
        check("resumed run remains counted once", "TOTAL 4 calls" in report)
        with patch.object(safe_state, "append_jsonl", return_value=False):
            check("failed wallet append returns no saved record", ns["_wallet_note"]("run", "Topic", "Home", "shipped") == {})
        wallet.write_text("{broken\n", encoding="utf-8")
        check("all-damaged wallet cannot masquerade as empty history", "INCOMPLETE: 1" in ns["print_wallet"]())
        wallet.write_bytes(before)

        # The cold-read ledger's record checks left with the lane they
        # policed (2026-12-08): nothing writes that file any more. The same
        # locked-writer discipline is still proven above by the wallet, and
        # below by the ship state.

print(f"STATE RECORDS: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
