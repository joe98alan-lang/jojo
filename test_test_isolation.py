"""Tests cannot read owner credentials or journal into live JOJO state."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent
fails = []


def check(name, condition, detail=""):
    print(("OK   " if condition else "FAIL ") + name + (f" {detail}" if detail else ""))
    if not condition:
        fails.append(name)


with tempfile.TemporaryDirectory(prefix="jojo_isolation_") as tmp:
    root = Path(tmp)
    # first_run.py imports theme.py at module scope (first_run.py:24), and the
    # probe had been dying on "No module named 'theme'" for as long as that import
    # existed: this list was typed by hand, so the guard that is supposed to catch
    # credentials leaking into tests had stopped observing anything at all. The
    # files to copy are therefore followed out of the source, not remembered here.
    import ast as _ast
    _need = ["script_ai.py", "image_engine.py", "first_run.py",
             "reels_engine.py", "health.py"]
    _seen, _queue = set(), list(_need)
    while _queue:
        _nm = _queue.pop()
        if _nm in _seen:
            continue
        _seen.add(_nm)
        if not (BASE / _nm).is_file():
            continue
        try:
            _tree = _ast.parse((BASE / _nm).read_text(encoding="utf-8",
                                                      errors="ignore"))
        except (SyntaxError, ValueError):
            continue
        for _m in _tree.body:
            if isinstance(_m, _ast.ImportFrom) and _m.level == 0 and _m.module:
                _queue.append(_m.module.split(".")[0] + ".py")
            elif isinstance(_m, _ast.Import):
                for _a in _m.names:
                    _queue.append(_a.name.split(".")[0] + ".py")
    for name in sorted(_seen):
        if (BASE / name).is_file():
            (root / name).write_bytes((BASE / name).read_bytes())
    check("the probe folder carries every module it has to import",
          all((root / n).is_file() for n in _need)
          and (root / "theme.py").is_file(),
          ", ".join(n for n in _need if not (root / n).is_file()))
    # The stub has to cover every name production imports from the real package
    # (reels_engine.py:30 imports dotenv_values alongside load_dotenv), or the
    # probe dies on an ImportError and reports a credentials leak that it never
    # looked for. All three of these read or write .env, so all three trip it.
    (root / "dotenv.py").write_text(
        "from pathlib import Path\n"
        "_MARK = Path(__file__).with_name('DOTENV_CALLED')\n"
        "def _trip(_who):\n"
        "    _MARK.write_text(_who)\n"
        "    raise AssertionError('test read dotenv via ' + _who)\n"
        "def load_dotenv(*a, **k):\n    _trip('load_dotenv')\n"
        "def dotenv_values(*a, **k):\n    _trip('dotenv_values')\n"
        "def set_key(*a, **k):\n    _trip('set_key')\n",
        encoding="utf-8")
    (root / ".env").write_text(
        "JOJO_ISOLATION_SECRET=must-not-enter-tests\n"
        "PEXELS_API_KEY=must-not-enter-tests\n", encoding="utf-8")
    probe = r'''
import ast, os, sys
from pathlib import Path
root = Path(sys.argv[1])
os.chdir(root)
sys.path.insert(0, str(root))
import script_ai, image_engine, first_run, reels_engine, health
first_run._load_env()
reels_engine.creds()
health.check_pexels()
source = (root / "app.py").read_text(encoding="utf-8") if (root / "app.py").exists() else ''
tree = ast.parse(Path(sys.argv[2]).read_text(encoding="utf-8"))
method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)
              and n.name == "_load_ai_key")
ns = {"os": os, "BASE_DIR": root}
exec(compile(ast.Module(body=[method], type_ignores=[]), "app.py", "exec"), ns)
class View:
    ai_status = type("Status", (), {"set": lambda self, value: None})()
    ai_badge = None
ns["_load_ai_key"](View())
assert "JOJO_ISOLATION_SECRET" not in os.environ
assert not (root / "DOTENV_CALLED").exists()
if os.environ.get("JOJO_PROBE_TRIP") == "1":
    import dotenv
    dotenv.load_dotenv(root / ".env")
print("ISOLATED IMPORTS OK")
'''
    (root / "app.py").write_bytes((BASE / "app.py").read_bytes())
    env = dict(os.environ, JOJO_TEST="1", PYTHONIOENCODING="utf-8")
    env.pop("JOJO_ISOLATION_SECRET", None)
    env.pop("PEXELS_API_KEY", None)
    result = subprocess.run([sys.executable, "-B", "-c", probe, str(root),
                             str(root / "app.py")], env=env,
                            capture_output=True, timeout=60)
    check("production imports do not load .env under JOJO_TEST",
          result.returncode == 0 and b"ISOLATED IMPORTS OK" in result.stdout,
          result.stderr.decode("utf-8", "replace")[-300:])
    # Planted: the same probe, told out loud to read .env, must go red and leave
    # the marker behind. Without this, the green above could mean the stub was
    # never reachable -- which is exactly how it stayed green while first_run.py
    # was dying on a missing import.
    _trip = subprocess.run(
        [sys.executable, "-B", "-c", probe, str(root), str(root / "app.py")],
        env=dict(env, JOJO_PROBE_TRIP="1"), capture_output=True, timeout=60)
    check("planted: the trap fires when something does read .env",
          _trip.returncode != 0 and (root / "DOTENV_CALLED").exists()
          and b"load_dotenv" in (_trip.stderr or b""),
          f"rc={_trip.returncode}, "
          f"marker={(root / 'DOTENV_CALLED').exists()}")
    (root / "DOTENV_CALLED").unlink(missing_ok=True)

# tempfile.TemporaryDirectory gives Windows exactly one shot at rmtree, and a
# child of run_tests can still hold a handle on the directory it just wrote. That
# raised PermissionError during teardown, so the file reported a FAIL even though
# every isolation check inside it passed -- the test was measuring the OS, not the
# product. So the teardown retries on its own and a directory that STILL will not
# go away becomes a named failure instead of a traceback.
_tmp = Path(tempfile.mkdtemp(prefix="jojo_runner_"))
try:
    root = _tmp
    (root / "test_probe.py").write_text(
        "import os\n"
        "from pathlib import Path\n"
        "assert os.environ.get('JOJO_TEST') == '1'\n"
        "assert 'OWNER_API_KEY' not in os.environ\n"
        "assert Path(os.environ['JOJO_STATE_DIR']).is_dir()\n",
        encoding="utf-8")
    import run_tests
    run_tests.BASE = str(root)
    env_key = os.environ.get("OWNER_API_KEY")
    os.environ["OWNER_API_KEY"] = "must-not-reach-child"
    try:
        code = run_tests.main([])
    finally:
        if env_key is None:
            os.environ.pop("OWNER_API_KEY", None)
        else:
            os.environ["OWNER_API_KEY"] = env_key
    check("runner strips credentials and gives each test isolated state", code == 0)
finally:
    import shutil
    import time

    def _drop(d, tries=8, pause=0.25):
        for n in range(tries):
            try:
                shutil.rmtree(str(d))
                return True
            except OSError:
                if n == tries - 1:
                    return False
                time.sleep(pause)
        return False

    check("the sandbox directory is gone afterwards", _drop(_tmp), str(_tmp))

# The runner counts a PASS from a child's exit code, and a pytest file with no
# entry point exits 0 without running a single test. Measured 2026-12-15:
# test_connection_checks.py had been counted green that way since it landed --
# 74 checks, none executed. So the runner now refuses the shape, and this proves
# the refusal both fires and does not fire, in sandboxes of its own.
import run_tests as _RT

_SILENT = ('"""A pytest file that never runs pytest."""\n'
           'import pytest\n'
           'def test_never_reached():\n'
           '    raise AssertionError("this test cannot run without pytest")\n')
_SELF = ('"""A pytest file that runs itself."""\n'
         'import sys\n'
         'try:\n'
         '    import pytest\n'
         'except ImportError:\n'
         '    print("SKIP-live: no pytest here")\n'
         '    sys.exit(3)\n'
         'def test_really_runs():\n'
         '    assert True\n'
         'if __name__ == "__main__":\n'
         '    sys.exit(pytest.main([__file__, "-q", "-p", "no:cacheprovider"]))\n')
_keep_base = _RT.BASE
try:
    with tempfile.TemporaryDirectory(prefix="jojo_law_silent_") as _bad:
        (Path(_bad) / "test_silent.py").write_text(_SILENT, encoding="utf-8")
        _RT.BASE = _bad
        _rc_bad = _RT.main([])
        check("planted: a pytest file that never invokes pytest is red, not green",
              _rc_bad == 1, f"exit={_rc_bad}")
        check("and it names the file that ran nothing",
              _RT.silent_pytest_suite(str(Path(_bad) / "test_silent.py")).startswith(
                  "imports pytest"),
              _RT.silent_pytest_suite(str(Path(_bad) / "test_silent.py")))
    with tempfile.TemporaryDirectory(prefix="jojo_law_self_") as _good:
        (Path(_good) / "test_self.py").write_text(_SELF, encoding="utf-8")
        _RT.BASE = _good
        check("a pytest file that runs itself is not accused",
              _RT.main([]) == 0
              and _RT.silent_pytest_suite(str(Path(_good) / "test_self.py")) == "",
              _RT.silent_pytest_suite(str(Path(_good) / "test_self.py")))
    check("and the suite's own pytest file runs itself",
          _RT.silent_pytest_suite(str(BASE / "test_connection_checks.py")) == "",
          _RT.silent_pytest_suite(str(BASE / "test_connection_checks.py")))
finally:
    _RT.BASE = _keep_base

print(f"TEST ISOLATION: {len(fails)} failure(s)")
sys.exit(1 if fails else 0)
