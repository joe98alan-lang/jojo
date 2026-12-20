"""House test runner: pass / fail / SKIP counted separately.

Exit 0 = at least one pass and no failures, 1 = completed red, 3 = all skipped.
The final machine-readable verdict is mandatory for ship_guard: an empty
manifest, interrupted runner, or missing summary can never authorize a build.
--pre-deploy runs source checks only and names the post-sync checks it deferred.
Run: python run_tests.py
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE = os.path.dirname(os.path.abspath(__file__))
# These four names are shared with ship_guard, which compares its own copy against
# the manifest written below -- and the copy that matters is the file itself,
# because test_distribution_guard runs run_tests.py alone in an empty folder. The
# direction is therefore runner-first: this file defines them, the guard imports
# them. (Measured 2026-12-18: importing ship_guard from here made that sandbox die
# on a missing module, and the guard reported it as "seen.json not found".)
VERDICT_PREFIX = "SHIP-GUARD-VERDICT "
SUMMARY_SCHEMA = 1
POST_SYNC_TEST = "test_installed_copy.py"
POST_SYNC_CHECK = ("test_buyer_copy.py:packaged SOP drift + the sale build's age")
PRE_DEPLOY_ENV = "JOJO_PRE_DEPLOY"


def silent_pytest_suite(path):
    """A reason string when this file cannot run its own tests, else "".

    Measured 2026-12-15: `test_connection_checks.py` imported pytest, decorated
    fixtures with it, had no entry point, and every one of its 74 checks went
    unexecuted while this runner reported the file PASS -- because `python f.py`
    on a pytest file imports it and exits 0 without collecting anything. That is
    the one thing a runner must never hand out: a green line for a check that did
    not happen. A pytest-native file now has to invoke pytest itself; the import
    alone is not enough.
    """
    try:
        import ast
        with open(path, "rb") as fh:
            tree = ast.parse(fh.read(), filename=path)
    except (OSError, SyntaxError, ValueError):
        return ""
    uses = False
    invokes = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            uses |= any(a.name.split(".")[0] == "pytest" for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            uses |= (node.level == 0 and (node.module or "").split(".")[0]
                     == "pytest")
        elif isinstance(node, ast.Attribute):
            invokes |= (node.attr == "main"
                        and isinstance(node.value, ast.Name)
                        and node.value.id == "pytest")
    return ("imports pytest but never calls pytest.main, so no test in it runs"
            if uses and not invokes else "")


def emit(summary):
    print(VERDICT_PREFIX + json.dumps(summary, sort_keys=True))


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--pre-deploy", action="store_true",
                        help="run source checks and explicitly defer post-sync drift checks")
    parser.add_argument("--media-tests", action="store_true",
                        help="explicitly opt in to synthetic media fixtures; never used by ship guards")
    args = parser.parse_args(argv)
    # main() is importable, and test_test_isolation runs it in-process against a
    # sandbox directory. os.chdir(BASE) moved the CALLER's working directory into
    # that sandbox, and on Windows a directory some process is standing in cannot
    # be removed -- which is why "the sandbox directory is gone afterwards" was
    # red for a runner that had in fact cleaned every file it made. Children still
    # run from BASE; the caller gets its own directory back.
    _caller_cwd = os.getcwd()
    os.chdir(BASE)
    discovered = sorted(glob.glob(os.path.join(BASE, "test_*.py")))
    files = [path for path in discovered
             if not (args.pre_deploy and os.path.basename(path) == POST_SYNC_TEST)]
    deferred = []
    if args.pre_deploy:
        if any(os.path.basename(path) == POST_SYNC_TEST for path in discovered):
            deferred.append(POST_SYNC_TEST)
        if any(os.path.basename(path) == "test_buyer_copy.py" for path in discovered):
            deferred.append(POST_SYNC_CHECK)
        print("PRE-DEPLOY SOURCE SCOPE: post-sync checks deferred: "
              + (", ".join(deferred) or "none present"))
    passed, failed, skipped = [], [], []
    if not files:
        summary = {
            "schema": SUMMARY_SCHEMA, "complete": False, "status": "error",
            "scope": "source" if args.pre_deploy else "full", "deferred": deferred,
            "discovered": 0, "passed": 0, "failed": 0, "skipped": 0,
            "manifest": [], "error": "no test_*.py suite in " + BASE,
        }
        print("FAIL 0 tests discovered: no test_*.py suite in " + BASE)
        emit(summary)
        os.chdir(_caller_cwd)
        return 1

    # Child apps print box-drawing and accent characters. Without an explicit
    # UTF-8 pipe the reader thread died on a byte cp1252 cannot decode, and the
    # runner lost the output of the very test that failed.
    child_env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for key in list(child_env):
        upper = key.upper()
        if (upper.endswith(("_API_KEY", "_ACCESS_TOKEN", "_TOKEN", "_SECRET",
                            "_PASSWORD", "_CLIENT_SECRET"))
                or upper in {"GEMINI_API_KEY", "GROQ_API_KEY", "PEXELS_API_KEY",
                             "PIXABAY_API_KEY", "JOJO_WEB_PASS"}):
            child_env.pop(key, None)
    # A suite run is not the crew doing its job. Tests must not journal scratch
    # topics into the owner's real lesson ledger.
    child_env["JOJO_TEST"] = "1"
    child_env.pop("JOJO_LIVE_TESTS", None)
    if args.media_tests:
        child_env["JOJO_MEDIA_TESTS"] = "1"
    else:
        child_env.pop("JOJO_MEDIA_TESTS", None)
    if args.pre_deploy:
        child_env[PRE_DEPLOY_ENV] = "1"
    else:
        child_env.pop(PRE_DEPLOY_ENV, None)
    for fn in files:
        name = os.path.basename(fn)
        _silent = silent_pytest_suite(fn)
        if _silent:
            failed.append((name, _silent, ""))
            continue
        state_root = tempfile.mkdtemp(prefix="jojo_test_state_")
        child_env["JOJO_STATE_DIR"] = state_root
        try:
            result = subprocess.run(
                [sys.executable, fn], capture_output=True, timeout=900,
                env=child_env,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            output = ((result.stdout or b"") + (result.stderr or b"")).decode(
                "utf-8", "replace")
            if result.returncode == 0:
                passed.append(name)
            elif result.returncode == 3:
                skipped.append(name)
            else:
                failed.append((name, "exit " + str(result.returncode), output))
        except subprocess.TimeoutExpired:
            failed.append((name, "timeout", ""))
        except Exception as exc:  # noqa: BLE001
            failed.append((name, str(exc), ""))
        finally:
            shutil.rmtree(state_root, ignore_errors=True)

    os.chdir(_caller_cwd)
    print(f"PASS {len(passed)} | SKIP {len(skipped)} | FAIL {len(failed)}")
    for name in skipped:
        print(f"  SKIP-live: {name}")
    for name, why, output in failed:
        print(f"  FAIL: {name} ({why})")
        tail = [line for line in output.splitlines() if line.strip()][-6:]
        for line in tail:
            print("      | " + line[:200])

    if failed:
        status, code = "red", 1
    elif not passed:
        status, code = "skipped", 3
    else:
        status, code = "green", 0
    emit({
        "schema": SUMMARY_SCHEMA, "complete": True, "status": status,
        "scope": "source" if args.pre_deploy else "full", "deferred": deferred,
        "discovered": len(files), "passed": len(passed),
        "failed": len(failed), "skipped": len(skipped),
        "manifest": [os.path.basename(path) for path in files],
    })
    return code


if __name__ == "__main__":
    sys.exit(main())
