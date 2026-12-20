"""Focused fail-closed distribution tests using temporary fake payloads.

No real portable, installer, package, network service, renderer, build, or sync
is written to. One exception, added 2026-12-15 and read-only: the payload's own
import check runs against the real file list, because every earlier assertion
here mocked that check and the installer went unbuildable for weeks behind a
green suite. Run only this file: python test_distribution_guard.py
"""
import contextlib
import concurrent.futures
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "tesla"))

import ship_guard as SG  # noqa: E402
import sync_portable as S  # noqa: E402
import build_tesla as BT  # noqa: E402
import build_tesla_mac as BM  # noqa: E402
import build_tesla_mac_personal as BP  # noqa: E402
import stage_mac_zip as SZ  # noqa: E402

FAILS = []
VERDICT = SG.VERDICT_PREFIX


def check(name, condition, detail=""):
    if condition:
        print("  OK   " + name)
    else:
        print("  FAIL " + name + (" :: " + str(detail)[:240] if detail else ""))
        FAILS.append(name)


def snapshot(path):
    path = Path(path)
    return [(p.relative_to(path).as_posix(), "dir" if p.is_dir() else p.read_bytes())
            for p in sorted(path.rglob("*"))]


def summary(status, passed, failed, skipped=0):
    return {"schema": 1, "complete": True, "status": status,
            "scope": "full", "deferred": [],
            "discovered": passed + failed + skipped, "passed": passed,
            "failed": failed, "skipped": skipped,
            "manifest": ["test_fake.py"]}


@contextlib.contextmanager
def sandbox(exitcode=0):
    tmp = tempfile.TemporaryDirectory(prefix="distribution_guard_")
    root = Path(tmp.name)
    base, sale, owner = root / "master", root / "sale-copy", root / "owner-copy"
    for path in (base, sale, owner):
        path.mkdir()
    (base / "payload.py").write_text("PAYLOAD = 'new'\n", encoding="utf-8")
    (sale / ".env").write_text("sale secret sentinel\n", encoding="utf-8")
    (owner / ".env").write_text("owner secret sentinel\n", encoding="utf-8")
    runner = base / "run_tests.py"
    verdict = summary("green", 1, 0) if exitcode == 0 else summary("red", 0, 1)
    runner.write_text(
        "from pathlib import Path\nimport json, sys\n"
        "Path('output').mkdir(exist_ok=True)\n"
        f"_verdict = dict({verdict!r})\n"
        "if '--pre-deploy' in sys.argv:\n"
        "    _verdict['scope'] = 'source'; _verdict['deferred'] = []\n"
        "with Path('output/events.txt').open('a', encoding='utf-8') as event:\n"
        "    event.write('suite\\n')\n"
        f"for raw in {[str(sale), str(owner)]!r}:\n"
        "    dst = Path(raw)\n"
        f"    if (dst / 'payload.py').exists() or (dst / {SG.VERSION_STAMP_FILE!r}).exists():\n"
        "        print('destination mutated before suite'); sys.exit(97)\n"
        f"    if not (dst / '.env').exists():\n"
        "        print('destination quarantined before suite'); sys.exit(96)\n"
        f"print({VERDICT!r} + json.dumps(_verdict, sort_keys=True))\n"
        f"sys.exit({exitcode})\n", encoding="utf-8")
    yield SimpleNamespace(
        root=root, base=base, sale=sale, owner=owner, runner=runner,
        exitcode=exitcode, receipt=base / "output" / "receipts" / "expected.json",
        sync_log=base / "output" / ".sync_log.json")
    tmp.cleanup()


def latest_receipt(sandbox):
    paths = list((sandbox.base / "output" / "receipts").glob("*.json"))
    return max(paths, key=lambda p: p.stat().st_mtime_ns) if paths else sandbox.receipt


def invoke_sync(s, argv=(), env_override=None, packaged_docs=(), sync_files=None):
    stdout, stderr = io.StringIO(), io.StringIO()
    with patch.dict(os.environ, {}, clear=False), \
            patch.multiple(S, BASE=s.base, PORTABLES=[s.sale],
                           OWN_COPIES=[s.owner],
                           SYNC_FILES=sync_files or ["payload.py"],
                           TESLA_FILES=[], ICON_FILES=[], NEVER_SYNC=[".env"],
                           PACKAGED_DOCS=list(packaged_docs)), \
            contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        os.environ.pop(SG.OWNER_OVERRIDE_ENV, None)
        if env_override is not None:
            os.environ[SG.OWNER_OVERRIDE_ENV] = env_override
        rc = S.main(list(argv))
    s.receipt = latest_receipt(s)
    return rc, stdout.getvalue() + stderr.getvalue()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def guarded_suite(s):
    def run(operation, **kwargs):
        kwargs["base"] = s.base
        kwargs["receipt_path"] = s.receipt
        kwargs.pop("extra_paths", None)  # entry-point plumbing, tested separately
        return SG.require_green_suite(operation, **kwargs)
    return run


def red_blocks_every_destination_write():
    with sandbox(1) as s:
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s)
        check("red suite refuses sync", rc == 1, out[-300:])
        check("red suite leaves every destination byte/path unchanged",
              before == (snapshot(s.sale), snapshot(s.owner)))
        check("red suite writes no sync log or version stamps",
              not s.sync_log.exists() and not (s.sale / SG.VERSION_STAMP_FILE).exists()
              and not (s.owner / SG.VERSION_STAMP_FILE).exists())
        receipt = read_json(s.receipt)
        check("completed red is receipted with a validated runner manifest",
              receipt["verdict"] == "red" and receipt["returncode"] == 1
              and receipt["runner_summary"]["failed"] == 1
              and receipt["runner_summary"]["manifest"] == ["test_fake.py"]
              and bool(receipt["receipt_sha256"]))


def green_permits_writes_and_stamps_every_portable():
    with sandbox(0) as s:
        rc, out = invoke_sync(s)
        check("green suite permits sync", rc == 0, out[-300:])
        check("green payload reaches sale and owner copies",
              (s.sale / "payload.py").read_text() == "PAYLOAD = 'new'\n"
              and (s.owner / "payload.py").read_text() == "PAYLOAD = 'new'\n")
        check("sale quarantine runs only after green; owner keys stay",
              not (s.sale / ".env").exists() and (s.owner / ".env").exists())
        receipt = read_json(s.receipt)
        for dst in (s.sale, s.owner):
            stamp = read_json(dst / SG.VERSION_STAMP_FILE)
            copied = read_json(dst / SG.RECEIPT_FILE)
            check(f"stamp and traveling receipt match in {dst.name}",
                  stamp["version"] == S.VERSION and stamp["suite_verdict"] == "green"
                  and stamp["guard_receipt_sha256"] == receipt["receipt_sha256"]
                  and stamp["guard_receipt_file"] == SG.RECEIPT_FILE
                  and copied == receipt)
        check("sync log carries the same guard receipt",
              read_json(s.sync_log)["guard"]["receipt_sha256"] == receipt["receipt_sha256"])


def owner_override_is_explicit_and_receipted():
    token = SG.OWNER_OVERRIDE_VALUE
    with sandbox(1) as s:
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
        check("exact CLI owner override permits a completed red suite", rc == 0, out[-300:])
        check("override is printed with its named mechanism",
              "OWNER OVERRIDE SUPPLIED" in out and SG.OWNER_OVERRIDE_FLAG in out
              and token in out)
        receipt, stamp = read_json(s.receipt), read_json(s.sale / SG.VERSION_STAMP_FILE)
        check("override and stamp are receipted, never silent",
              receipt["verdict"] == "override" and receipt["owner_override"] is True
              and receipt["override_source"] == "cli:" + SG.OWNER_OVERRIDE_FLAG
              and stamp["suite_verdict"] == "override" and stamp["owner_override"] is True)
        check("override still ran the suite before writing",
              before != (snapshot(s.sale), snapshot(s.owner)))
    with sandbox(1) as s:
        rc, out = invoke_sync(s, env_override=token)
        receipt = read_json(s.receipt)
        check("exact named environment override is also receipted",
              rc == 0 and receipt["verdict"] == "override"
              and receipt["override_source"] == "environment:" + SG.OWNER_OVERRIDE_ENV
              and SG.OWNER_OVERRIDE_ENV in out)
    with sandbox(1) as s:
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, env_override="1")
        check("generic truthy override is not accepted",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error", out[-300:])


def missing_empty_and_unsummaryed_suites_fail_closed():
    token = SG.OWNER_OVERRIDE_VALUE
    with sandbox(0) as s:
        s.runner.unlink()
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
        check("missing canonical suite fails closed despite owner override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error"
              and "canonical suite is missing" in read_json(s.receipt)["error"], out[-300:])
    with sandbox(0) as s:
        before = snapshot(s.sale), snapshot(s.owner)
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(os.environ, {}, clear=False), \
                patch.object(SG.sys, "executable", str(s.root / "missing-python")), \
                patch.multiple(S, BASE=s.base, PORTABLES=[s.sale], OWN_COPIES=[s.owner],
                               SYNC_FILES=["payload.py"], TESLA_FILES=[], ICON_FILES=[],
                               NEVER_SYNC=[], PACKAGED_DOCS=[]), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            os.environ.pop(SG.OWNER_OVERRIDE_ENV, None)
            rc = S.main([SG.OWNER_OVERRIDE_FLAG, token])
        s.receipt = latest_receipt(s)
        check("missing Python runner fails closed despite owner override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error"
              and "Python runner is missing" in read_json(s.receipt)["error"],
              (stdout.getvalue() + stderr.getvalue())[-300:])
    with sandbox(0) as s:
        shutil.copy2(BASE / "run_tests.py", s.runner)
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
        check("empty canonical test manifest is error, never green or override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and "FAIL 0 tests discovered" in out
              and read_json(s.receipt)["verdict"] == "error", out[-300:])
    with sandbox(0) as s:
        s.runner.write_text("print('no summary'); raise SystemExit(0)\n", encoding="utf-8")
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
        check("exit 0 without machine summary cannot green or override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error"
              and "no final machine verdict" in read_json(s.receipt)["error"], out[-300:])


def skipped_crash_timeout_and_false_green_fail_closed():
    token = SG.OWNER_OVERRIDE_VALUE
    cases = [
        ("all-skipped exit 3", 3, summary("skipped", 0, 0, 1), "skipped"),
        ("runner crash", 97, None, "crash"),
        ("false PASS 0 green", 0, summary("green", 0, 0), "PASS 0"),
    ]
    for name, code, verdict, label in cases:
        with sandbox(0) as s:
            text = f"print({label!r})\n"
            if verdict is not None:
                text += f"print({VERDICT!r} + json.dumps({verdict!r}, sort_keys=True))\n"
            text += f"raise SystemExit({code})\n"
            s.runner.write_text("import json\n" + text, encoding="utf-8")
            before = snapshot(s.sale), snapshot(s.owner)
            rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
            check(name + " cannot green or override",
                  rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
                  and read_json(s.receipt)["verdict"] == "error", out[-300:])
    with sandbox(0) as s:
        s.runner.write_text("import time\ntime.sleep(5)\n", encoding="utf-8")
        before = snapshot(s.sale), snapshot(s.owner)
        with patch.object(SG, "SUITE_TIMEOUT", 0.1):
            rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, token])
        check("timeout cannot green or override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error"
              and "timed out" in read_json(s.receipt)["error"], out[-300:])


def source_edit_after_suite_revokes_authorization():
    with sandbox(0) as s:
        original = s.runner.read_text(encoding="utf-8")
        s.runner.write_text(original.replace(
            "sys.exit(0)",
            "Path('payload.py').write_text(\"EDITED = True\\n\")\nsys.exit(0)"),
            encoding="utf-8")
        before = snapshot(s.sale), snapshot(s.owner)
        rc, out = invoke_sync(s, [SG.OWNER_OVERRIDE_FLAG, SG.OWNER_OVERRIDE_VALUE])
        check("source edit after runner summary invalidates even override",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and read_json(s.receipt)["verdict"] == "error"
              and "changed during" in read_json(s.receipt)["error"], out[-300:])
    with sandbox(0) as s:
        real_guard = S.require_green_suite
        def guard_then_edit(*args, **kwargs):
            receipt = real_guard(*args, **kwargs)
            (s.base / "payload.py").write_text("EDITED = True\n", encoding="utf-8")
            return receipt
        before = snapshot(s.sale), snapshot(s.owner)
        with patch.object(S, "require_green_suite", side_effect=guard_then_edit):
            rc, out = invoke_sync(s)
        check("edit between guard return and first destination write is refused",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and "changed after the canonical suite" in out, out[-300:])


def receipt_interruption_and_concurrency():
    with sandbox(0) as s:
        before = snapshot(s.sale), snapshot(s.owner)
        with patch.object(SG.os, "link", side_effect=OSError("interrupted publish")):
            rc, out = invoke_sync(s)
        check("interrupted atomic receipt publish permits no writes",
              rc == 1 and before == (snapshot(s.sale), snapshot(s.owner))
              and "cannot write receipt" in out
              and not list((s.base / "output" / "receipts").glob("*.json")), out[-300:])
    with sandbox(0) as s:
        def operation(index):
            return SG.require_green_suite("concurrent-" + str(index), base=s.base)
        stdout = io.StringIO()
        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool, \
                contextlib.redirect_stdout(stdout):
            receipts = list(pool.map(operation, range(4)))
        paths = [receipt["receipt_path"] for receipt in receipts]
        valid = (len(set(paths)) == 4 and len(set(r["operation_id"] for r in receipts)) == 4
                 and all(SG.load_receipt(path) == receipt
                         for path, receipt in zip(paths, receipts)))
        check("concurrent operations retain four unique durable receipts", valid,
              stdout.getvalue()[-300:])


def red_blocks_all_installer_build_entry_points():
    with sandbox(1) as s:
        with patch.object(BT, "require_green_suite", side_effect=guarded_suite(s)) as guard, \
                patch.object(BT, "refresh_notices") as notices, \
                patch.object(BT, "collect") as collect, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = BT.main(["--no-verify"])
        check("Windows red refuses payload/exe; notices are derived before suite",
              rc == 1 and guard.call_args.args[0] == "tesla/build_tesla.py"
              and notices.called and not collect.called)
    with sandbox(1) as s:
        with patch.object(BT, "require_green_suite", side_effect=guarded_suite(s)) as guard, \
                patch.object(BT, "collect") as collect, patch.object(BM, "stage") as stage, \
                patch.object(BM, "write_scripts") as scripts, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = BM.main([])
        check("Mac staging red refuses before any payload/script write",
              rc == 1 and guard.call_args.args[0] == "tesla/build_tesla_mac.py"
              and not collect.called and not stage.called and not scripts.called)
    with sandbox(1) as s:
        with patch.object(BT, "require_green_suite", side_effect=guarded_suite(s)) as guard, \
                patch.object(BP, "guard_destination") as destination, \
                patch.object(BP, "stage") as stage, patch.object(BP, "_make_zip") as zipper, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = BP.main([])
        check("personal Mac red refuses before keyed staging or zip",
              rc == 1 and guard.call_args.args[0] == "tesla/build_tesla_mac_personal.py"
              and not destination.called and not stage.called and not zipper.called)
    with sandbox(1) as s:
        target = s.root / "out" / "mac.zip"
        # Planted, not assumed: SRC is "JOJO-Studio-mac-" + version, a folder only
        # the Mac builder creates. _main refuses a missing one before it consults the
        # suite, so this guard used to pass solely on machines that had already run
        # that build -- and a version bump turned "the red suite blocks the zipper"
        # red with no zipper involved. Measured 2026-12-18 on v1.1.3.
        stage_dir = s.root / "mac-stage"
        stage_dir.mkdir(parents=True)
        with patch.object(BT, "require_green_suite", side_effect=guarded_suite(s)) as guard, \
                patch.object(SZ, "SRC", str(stage_dir)), \
                patch.object(SZ, "resolve_locations",
                             lambda *a: (SZ.BASE, stage_dir)), \
                patch.object(SZ, "TARGETS", [str(target)]), \
                patch.object(SZ, "build") as build, \
                patch.object(SZ.os, "makedirs") as makedirs, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = SZ.main([])
        check("Mac zip red refuses before mkdir/archive and guards its own base",
              rc == 1 and guard.call_args.args[0] == "tesla/stage_mac_zip.py"
              and Path(guard.call_args.kwargs["base"]) == SZ.BASE.resolve()
              and not makedirs.called and not build.called and not target.exists())


def green_build_runs_in_order_with_fake_artifacts():
    with sandbox(0) as s:
        build_dir, dist_dir = s.root / "fake-build", s.root / "fake-dist"
        seen = {}
        def event(name):
            (s.base / "output").mkdir(exist_ok=True)
            with (s.base / "output" / "events.txt").open("a", encoding="utf-8") as handle:
                handle.write(name + "\n")
        def notices():
            event("notices")
            (s.base / "THIRD-PARTY-NOTICES").write_text("derived before suite\n", encoding="utf-8")
        def fake_payload(pairs, receipt):
            event("payload"); seen["receipt"] = receipt
            build_dir.mkdir(parents=True, exist_ok=True)
            path = build_dir / "payload.placeholder"
            path.write_text("fake, not a package\n", encoding="utf-8")
            return path
        def fake_exe(_payload):
            event("exe"); dist_dir.mkdir(parents=True, exist_ok=True)
            path = dist_dir / "setup.placeholder"
            path.write_bytes(b"fake, not an installer")
            return path
        with patch.object(BT, "require_green_suite", side_effect=guarded_suite(s)), \
                patch.object(BT, "BUILD", build_dir), patch.object(BT, "DIST", dist_dir), \
                patch.object(BT, "refresh_notices", side_effect=notices), \
                patch.object(BT, "collect", return_value=[]), \
                patch.object(BT, "screen", return_value=0), \
                patch.object(BT, "check_imports"), patch.object(BT, "check_docs"), \
                patch.object(BT, "make_payload", side_effect=fake_payload), \
                patch.object(BT, "compile_exe", side_effect=fake_exe), \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = BT.main(["--no-verify"])
        events = (s.base / "output" / "events.txt").read_text().splitlines()
        receipt = seen.get("receipt", {})
        notice_hash = hashlib.sha256(
            (s.base / "THIRD-PARTY-NOTICES").read_bytes()).hexdigest()
        check("notices mutation is tested before fake payload/exe writes",
              rc == 0 and events == ["notices", "suite", "payload", "exe"], events)
        check("green receipt fingerprints the derived notices",
              receipt.get("source_files", {}).get("THIRD-PARTY-NOTICES") == notice_hash
              and (dist_dir / "setup.placeholder").exists())


def generated_dmg_guard_precedes_mutations_and_parses():
    script = BM.DMG_SCRIPT.replace("__VERSION__", BT.VERSION)
    check("generated DMG entry uses shared guard before its first rm",
          script.index('say "0/6  canonical suite guard"') < script.index('rm -rf "$WORK"')
          and "require_green_suite" in script and "run_tests.py" not in script)
    bash = shutil.which("bash")
    if bash:
        with tempfile.TemporaryDirectory(prefix="dmg_syntax_") as tmp:
            path = Path(tmp) / "Make DMG.command"
            path.write_text(script, encoding="utf-8", newline="\n")
            result = subprocess.run([bash, "-n", str(path)], capture_output=True,
                                    text=True, timeout=30,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        check("generated guarded DMG script passes bash -n", result.returncode == 0, result.stderr)
    else:
        print("  SKIP bash -n (bash unavailable)")


def manifest_contains_personal_builder_and_local_modules():
    required = {"tesla/TeslaSetup.cs", "tesla/build_tesla.py", "tesla/build_tesla_mac.py",
                "tesla/build_tesla_mac_personal.py", "tesla/stage_mac_zip.py",
                "ship_guard.py", "run_tests.py", "test_distribution_guard.py",
                "tools/notices.py"}
    check("shipped suite includes personal builder and every local build module",
          required <= set(S.SYNC_FILES) | set(S.TESLA_FILES),
          sorted(required - (set(S.SYNC_FILES) | set(S.TESLA_FILES))))
    with patch.object(BT, "SYNC_FILES", []), patch.object(BT, "ICON_FILES", []), \
            patch.object(BT, "BUYER_EXCLUDE", []):
        packaged = {rel for _src, rel in BT.collect()}
    check("Tesla payload itself carries every local build module",
          {name for name in required if name.startswith("tesla/")} <= packaged,
          sorted({name for name in required if name.startswith("tesla/")} - packaged))
    check("sync and Tesla use one version constant", S.VERSION == BT.VERSION)
    source = (BASE / "tesla" / "build_tesla.py").read_text(encoding="utf-8")
    check("Windows payload embeds its authorizing guard receipt",
          "SHIP-GUARD-RECEIPT.json" in source and "def make_payload(pairs, receipt)" in source)
    # The three dev tools under output/ travel to his copies and stop at the
    # payload door. That door only holds if the list behind it is honest: an
    # exclusion that names nothing is drift, an exclusion that names a shippable
    # file is a way to lose a file from the buyer's app without an abort, and a
    # fourth output/ file nobody thought about must still abort the build.
    _ex = list(S.BUYER_EXCLUDE)
    check("every payload exclusion is a file the owner's copies actually carry",
          set(_ex) <= set(S.SYNC_FILES), sorted(set(_ex) - set(S.SYNC_FILES)))
    check("and every exclusion is a name the blacklist really blocks",
          all(BT._blocked(n) for n in _ex),
          [n for n in _ex if not BT._blocked(n)])
    with patch.object(BT, "SYNC_FILES", ["output/_forge_shelf.json"]), \
            patch.object(BT, "ICON_FILES", []), patch.object(BT, "TESLA_FILES", []), \
            patch.object(BT, "BUYER_EXCLUDE", []):
        try:
            BT.collect()
            _unlisted = "shipped it"
        except SystemExit as exc:
            _unlisted = f"refused exit {exc.code}"
    check("planted: an output/ file nobody excluded still stops the build",
          _unlisted.startswith("refused"), _unlisted)
    with patch.object(BT, "SYNC_FILES", ["main.py"]), \
            patch.object(BT, "ICON_FILES", []), patch.object(BT, "TESLA_FILES", []):
        try:
            BT.collect()
            _stale = "no complaint"
        except SystemExit as exc:
            _stale = f"refused exit {exc.code}"
    check("planted: an exclusion the allowlist does not carry is a fault, not a no-op",
          _stale.startswith("refused"), _stale)


def payload_import_check_runs_on_the_real_payload():
    # Measured 2026-12-15: `python tesla/build_tesla.py --install-test` aborted on
    # "REQUIREMENTS INCOMPLETE -- imported with no try and no entry" over four
    # dev-only imports, and the newest installer in tesla/dist was 41 days old --
    # while this file's own assertions about check_imports all replaced it with a
    # Mock (search patch.object(BT, "check_imports")). A suite that mocks the gate
    # it is meant to watch is the reason the gate exists. So the real check runs
    # here on the real payload, read-only, and the two planted files below prove
    # it can still say no.
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        try:
            BT.check_imports(BT.collect())
            refused = ""
        except SystemExit as exc:
            refused = str(exc.code)
    check("the payload this build ships passes its own import check",
          refused == "", refused + " :: " + out.getvalue()[-240:])
    with tempfile.TemporaryDirectory(prefix="jojo_import_") as td:
        bare = Path(td) / "app_bare.py"
        bare.write_text("import definitely_not_a_real_pkg_xyz\n",
                        encoding="utf-8")
        guarded = Path(td) / "app_guarded.py"
        guarded.write_text("try:\n    import definitely_not_a_real_pkg_xyz\n"
                           "except ImportError:\n    pass\n", encoding="utf-8")
        for name, src, want_refusal in (("bare", bare, True),
                                        ("guarded", guarded, False)):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                try:
                    BT.check_imports([(src, "app_x.py")])
                    refused = ""
                except SystemExit as exc:
                    refused = str(exc.code)
            if want_refusal:
                check(f"planted: a {name} unknown import stops the build",
                      refused == "1" and "REQUIREMENTS INCOMPLETE"
                      in buf.getvalue(), buf.getvalue()[-160:])
            else:
                check("planted: the same import inside a try is only reported",
                      refused == "" and "optional (guarded)"
                      in buf.getvalue(), buf.getvalue()[-160:])


def wrong_tree_mac_source_and_stale_stamp_refuse():
    with sandbox(0) as s:
        for name in ("app.py", "ship_guard.py"):
            (s.base / name).write_text("# fake local module\n", encoding="utf-8")
        receipt = SG.require_green_suite("tesla/build_tesla_mac.py", base=s.base,
                                         receipt_path=s.receipt)
        good = s.root / "good" / "dist" / SZ.MAC_NAME / "payload"
        good.mkdir(parents=True)
        (good.parent / "Make DMG.command").write_text(
            BM.DMG_SCRIPT.replace("__VERSION__", BT.VERSION), encoding="utf-8", newline="\n")
        (good.parent / "READ ME - build the DMG.txt").write_text(
            BM.README.replace("{version}", BT.VERSION), encoding="utf-8")
        for rel in receipt["source_files"]:
            target = good / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(s.base / rel, target)
        SG.stamp_portable(good, receipt, version=BT.VERSION)
        with patch.object(BM, "BASE", s.base):
            check("matching staged stamp/source receipt is accepted",
                  SZ.verify_staged_payload(good.parent, receipt) == good)
        (good / "payload.py").write_text("WRONG TREE\n", encoding="utf-8")
        with patch.object(BM, "BASE", s.base):
            try:
                SZ.verify_staged_payload(good.parent, receipt)
                refused = False
            except SG.ShipGuardError:
                refused = True
        check("wrong-tree staged bytes refuse before zip", refused)
        foreign_script = s.root / "foreign" / "tesla" / "stage_mac_zip.py"
        foreign_base, foreign_src = SZ.resolve_locations(foreign_script)
        check("Mac SRC and guard base resolve from the script's own location",
              foreign_base == foreign_script.parent.parent
              and foreign_src == foreign_script.parent / "dist" / SZ.MAC_NAME)
        target = s.root / "never" / "mac.zip"
        with patch.object(SZ, "SRC", good.parent), patch.object(SZ, "TARGETS", [target]), \
                patch.object(SZ, "build") as build, \
                patch.object(SZ.os, "makedirs") as makedirs, \
                contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            rc = SZ.main([])
        check("script/source location mismatch refuses before mkdir or zip",
              rc == 1 and not build.called and not makedirs.called and not target.exists())


def sync_is_atomic_and_uses_one_source_snapshot():
    with tempfile.TemporaryDirectory(prefix="sync_atomic_") as tmp:
        target = Path(tmp) / "payload.py"
        target.write_bytes(b"old complete payload")
        with patch.object(SG.os, "replace", side_effect=OSError("interrupted")):
            try:
                S._sync_bytes(target, b"new complete payload")
                refused = False
            except OSError:
                refused = True
        check("PLANTED: interrupted copy preserves the complete destination",
              refused and target.read_bytes() == b"old complete payload")
    with sandbox(0) as s:
        (s.base / "second.py").write_text("SECOND = 'certified'\n", encoding="utf-8")
        original = S._sync_bytes

        def edit_after_first_copy(target, data):
            original(target, data)
            if target.name == "payload.py":
                (s.base / "second.py").write_text("SECOND = 'edited later'\n",
                                                  encoding="utf-8")

        rc, out = 1, ""
        try:
            with patch.object(S, "_sync_bytes", side_effect=edit_after_first_copy):
                rc, out = invoke_sync(s, sync_files=["payload.py", "second.py"])
            refused = rc != 0
        except SG.ShipGuardError:
            refused = True
        check("source edit during sync refuses the stamp",
              refused and not (s.sale / SG.VERSION_STAMP_FILE).exists(),
              (refused, rc, (s.sale / SG.VERSION_STAMP_FILE).exists(), out[-500:]))
        check("all copied files come from the one certified snapshot",
              (s.sale / "second.py").read_text(encoding="utf-8")
              == "SECOND = 'certified'\n")


def canonical_suite_cannot_download_or_mutate_shared_footage():
    with tempfile.TemporaryDirectory(prefix="live_media_guard_") as tmp:
        base = Path(tmp)
        shutil.copy2(BASE / "test_video.py", base / "test_video.py")
        (base / "image_engine.py").write_text(
            "from pathlib import Path\nPath('downloader_imported').write_text('bad')\n",
            encoding="utf-8")
        (base / "video_engine.py").write_text(
            "from pathlib import Path\nPath('renderer_imported').write_text('bad')\n",
            encoding="utf-8")
        env = dict(os.environ, JOJO_TEST="1", PEXELS_API_KEY="must-not-dial")
        env.pop("JOJO_LIVE_TESTS", None)
        result = subprocess.run([sys.executable, str(base / "test_video.py")],
                                cwd=base, env=env, capture_output=True, text=True,
                                timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        check("PLANTED: stock key cannot make the canonical suite download",
              result.returncode == 3 and not (base / "downloader_imported").exists(),
              (result.returncode, result.stdout[-200:]))
        check("PLANTED: canonical suite cannot import the renderer",
              not (base / "renderer_imported").exists())
        source = (base / "test_video.py").read_text(encoding="utf-8")
        check("explicit live runs use temporary footage, not the shared cache",
              "assets_folder=str(_ASSETS)" in source
              and "videos_folder=str(_ASSETS)" in source
              and 'JOJO_LIVE_TESTS=1' in source)


def canonical_media_rendering_requires_explicit_opt_in():
    with tempfile.TemporaryDirectory(prefix="media_test_guard_") as tmp:
        base = Path(tmp)
        shutil.copy2(BASE / "run_tests.py", base / "run_tests.py")
        for name in ("test_clip_engine.py", "test_clip_page.py"):
            shutil.copy2(BASE / name, base / name)
        (base / "test_media_env.py").write_text(
            "import json, os\n"
            "open('seen.json', 'w').write(json.dumps({k: os.environ.get(k) "
            "for k in ('JOJO_MEDIA_TESTS', 'JOJO_LIVE_TESTS')}))\n",
            encoding="utf-8")
        env = dict(os.environ, JOJO_MEDIA_TESTS="1", JOJO_LIVE_TESTS="1")
        result = subprocess.run([sys.executable, str(base / "run_tests.py")],
                                cwd=base, env=env, capture_output=True, text=True,
                                timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        seen = json.loads((base / "seen.json").read_text(encoding="utf-8"))
        check("PLANTED: ambient media/live flags cannot make canonical tests render or download",
              result.returncode == 0 and seen == {"JOJO_MEDIA_TESTS": None,
                                                  "JOJO_LIVE_TESTS": None},
              (result.returncode, seen, result.stdout[-300:]))
        check("canonical run skips both video-producing Clips suites",
              "SKIP-live: test_clip_engine.py" in result.stdout
              and "SKIP-live: test_clip_page.py" in result.stdout,
              result.stdout[-300:])
        (base / "test_clip_engine.py").unlink()
        (base / "test_clip_page.py").unlink()
        result = subprocess.run([sys.executable, str(base / "run_tests.py"), "--media-tests"],
                                cwd=base, env=env, capture_output=True, text=True,
                                timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        seen = json.loads((base / "seen.json").read_text(encoding="utf-8"))
        check("explicit media opt-in enables fixtures but never live downloads",
              result.returncode == 0 and seen == {"JOJO_MEDIA_TESTS": "1",
                                                  "JOJO_LIVE_TESTS": None},
              (result.returncode, seen, result.stdout[-300:]))


def size_stamp_stays_in_the_named_tree():
    """A sandboxed sync may rewrite paperwork only inside the sandbox.

    Measured 2026-12-16: the sync regenerates the buyer-facing size sentence,
    and that function took its tree from a default argument -- a value frozen
    at import time, invisible to the sandbox that moves BASE into a temp folder.
    The test suite therefore wrote "1 files - 0.0 MB of Python" into the real
    repo's own install document, then died on the summary because the note it
    logged was a sentence rather than a record. Both halves are planted here.
    """
    live_doc = BASE / "docs" / "INSTALL-WINDOWS.txt"
    live_before = live_doc.read_bytes() if live_doc.is_file() else None
    with sandbox(0) as s:
        (s.base / "docs").mkdir()
        (s.base / "docs" / "INSTALL-WINDOWS.txt").write_text(
            "It is the app's own 220 files - 7.5 MB of Python and text\n",
            encoding="utf-8")
        rc, out = invoke_sync(s)
        check("a sandboxed sync never rewrites the live repo's install document",
              (live_doc.read_bytes() if live_doc.is_file() else None)
              == live_before, out[-300:])
        stamped = (s.base / "docs" / "INSTALL-WINDOWS.txt").read_text(
            encoding="utf-8")
        check("the sandbox's own size promise is regenerated from its payload",
              "1 files - 0.0 MB of Python" in stamped, stamped[:120])
        check("a regenerated document is reported as a rewritten row",
              rc == 0 and any(e.get("status") == "rewritten"
                              for e in read_json(s.sync_log)["entries"]),
              out[-300:])
        rows = read_json(s.sync_log)["entries"]
        check("every sync log row is a record with a status",
              bool(rows) and all(isinstance(e, dict) and "status" in e
                                 for e in rows), str(rows)[:200])
    # The summary that used to crash is now a named refusal, so a malformed row
    # cannot produce a finished sync that reports nothing.
    try:
        S._tally([{"status": "synced"}, "docs: size promise rewritten"])
        check("a malformed sync log row is refused", False,
              "_tally counted a sentence without complaint")
    except SG.ShipGuardError as exc:
        check("a malformed sync log row is refused",
              "are not records with a status" in str(exc), str(exc))
    check("a well formed log still counts",
          S._tally([{"status": "synced"}, {"status": "stamped"},
                    {"status": "rewritten"}, {"status": "identical"}])
          == (1, 1, 1))


def pre_deploy_scope_and_packaged_docs_are_explicit():
    with sandbox(0) as s:
        rc, out = invoke_sync(s)
        receipt = read_json(s.receipt)
        stamp = read_json(s.sale / SG.VERSION_STAMP_FILE)
        check("sync receipt says source-only, never full-suite green",
              rc == 0 and receipt["suite_scope"] == "source"
              and receipt["runner_summary"]["scope"] == "source"
              and stamp["suite_scope"] == "source", out[-300:])
    with sandbox(0) as s:
        (s.base / "SOP.txt").write_text("current instructions\n", encoding="utf-8")
        target = s.root / "package" / "SOP.txt"
        target.parent.mkdir()
        target.write_text("stale instructions\n", encoding="utf-8")
        rc, out = invoke_sync(s, packaged_docs=[(target, "SOP.txt")])
        check("guarded sync refreshes packaged SOP without rebuilding installer",
              rc == 0 and target.read_text(encoding="utf-8") == "current instructions\n",
              out[-300:])
        check("packaged SOP is recorded in the same guard log",
              any(e["file"] == "SOP.txt" and e["status"] == "synced"
                  for e in read_json(s.sync_log)["entries"]))
    with tempfile.TemporaryDirectory(prefix="pre_deploy_scope_") as tmp:
        base = Path(tmp)
        shutil.copy2(BASE / "run_tests.py", base / "run_tests.py")
        (base / "test_source.py").write_text("print('source pass')\n", encoding="utf-8")
        (base / SG.POST_SYNC_TEST).write_text("raise SystemExit(1)\n", encoding="utf-8")
        (base / "test_buyer_copy.py").write_text(
            "import os, sys\n"
            "print('buyer env', os.environ.get('JOJO_PRE_DEPLOY'))\n"
            "sys.exit(0 if os.environ.get('JOJO_PRE_DEPLOY') == '1' else 1)\n",
            encoding="utf-8")
        def run(*args):
            result = subprocess.run([sys.executable, str(base / "run_tests.py"), *args],
                                    capture_output=True, text=True, timeout=30,
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            line = next(raw for raw in result.stdout.splitlines()
                        if raw.startswith(SG.VERDICT_PREFIX))
            return result.returncode, json.loads(line[len(SG.VERDICT_PREFIX):])
        full_code, full = run()
        source_code, source = run("--pre-deploy")
        check("real runner separates red post-sync drift from green source checks",
              full_code == 1 and full["status"] == "red" and full["scope"] == "full"
              and SG.POST_SYNC_TEST in full["manifest"]
              and source_code == 0 and source["status"] == "green"
              and source["scope"] == "source" and SG.POST_SYNC_TEST not in source["manifest"],
              (full, source))
        check("pre-deploy verdict names every deferred check",
              source["deferred"] == [SG.POST_SYNC_TEST, SG.POST_SYNC_CHECK], source)
        receipt = SG.require_green_suite("sync-source-proof", base=base,
                                         receipt_path=base / "source-receipt.json",
                                         pre_deploy=True)
        check("source-only receipt is durable and scoped",
              receipt["verdict"] == "green" and receipt["suite_scope"] == "source")
        try:
            SG.require_green_suite("package-needs-full", base=base,
                                   receipt_path=base / "full-receipt.json")
            refused = False
        except SG.ShipGuardError:
            refused = True
        check("source-only green cannot authorize a full-suite package operation", refused)


def runtime_footage_is_not_source_payload():
    with tempfile.TemporaryDirectory(prefix="guard_footage_") as tmp:
        root = Path(tmp)
        source = root / "payload.py"
        footage = root / "assets" / "videos" / "runtime.mp4"
        footage.parent.mkdir(parents=True)
        source.write_text("PAYLOAD = 'source'\n", encoding="utf-8")
        footage.write_bytes(b"runtime footage")
        digest, files = SG.fingerprint_payload(root)
        check("runtime footage is excluded from the source fingerprint",
              "assets/videos/runtime.mp4" not in files
              and "payload.py" in files, sorted(files))
        footage.write_bytes(b"changed runtime footage")
        changed_digest, _files = SG.fingerprint_payload(root)
        check("editing runtime footage does not revoke a source receipt",
              changed_digest == digest)
        source.write_text("PAYLOAD = 'edited'\n", encoding="utf-8")
        edited_digest, _files = SG.fingerprint_payload(root)
        check("editing source still revokes a source receipt",
              edited_digest != digest)


def runner_is_standalone_and_the_guard_has_no_second_copy():
    """The runner must import nothing from this repo, and the guard must not
    re-type the runner's names.

    Measured 2026-12-18 twice over. First: POST_SYNC_CHECK was written out in
    run_tests.py and in ship_guard.py, and the guard compares its copy against the
    manifest the runner writes -- so editing one string made every sync and every
    installer build refuse with a receipt mismatch that named no cause. Second: the
    fix pointed the wrong way for an hour, run_tests.py importing ship_guard, and
    the sandbox test above -- which copies run_tests.py alone into an empty folder
    -- died on the missing module and reported it as "seen.json not found".
    """
    import ast as _ast_r
    src = (BASE / "run_tests.py").read_text(encoding="utf-8")
    tree = _ast_r.parse(src)
    asked = {n.module or "" for n in _ast_r.walk(tree)
             if isinstance(n, _ast_r.ImportFrom)}
    asked |= {a.name.split(".")[0] for n in _ast_r.walk(tree)
              if isinstance(n, _ast_r.Import) for a in n.names}
    local = {p.stem for p in BASE.glob("*.py")}
    check("the canonical runner imports no sibling module",
          not (asked & local), sorted(asked & local))
    import run_tests as _rt
    check("and the guard imports the runner's four names instead of retyping them",
          all(getattr(SG, _n, None) == getattr(_rt, _n, None) for _n in
              ("POST_SYNC_CHECK", "POST_SYNC_TEST", "PRE_DEPLOY_ENV",
               "VERDICT_PREFIX"))
          and getattr(SG, "POST_SYNC_CHECK", "") != ""
          and "sale build" in SG.POST_SYNC_CHECK,
          SG.POST_SYNC_CHECK)


for test in (
        runtime_footage_is_not_source_payload,
        red_blocks_every_destination_write,
        green_permits_writes_and_stamps_every_portable,
        sync_is_atomic_and_uses_one_source_snapshot,
        canonical_suite_cannot_download_or_mutate_shared_footage,
        canonical_media_rendering_requires_explicit_opt_in,
        size_stamp_stays_in_the_named_tree,
        pre_deploy_scope_and_packaged_docs_are_explicit,
        owner_override_is_explicit_and_receipted,
        missing_empty_and_unsummaryed_suites_fail_closed,
        skipped_crash_timeout_and_false_green_fail_closed,
        source_edit_after_suite_revokes_authorization,
        receipt_interruption_and_concurrency,
        red_blocks_all_installer_build_entry_points,
        green_build_runs_in_order_with_fake_artifacts,
        generated_dmg_guard_precedes_mutations_and_parses,
        manifest_contains_personal_builder_and_local_modules,
        payload_import_check_runs_on_the_real_payload,
        wrong_tree_mac_source_and_stale_stamp_refuse,
        runner_is_standalone_and_the_guard_has_no_second_copy):
    print("\n" + test.__name__)
    test()

print("\nFAILURES:", FAILS if FAILS else "none — distribution guard holds")
sys.exit(1 if FAILS else 0)
