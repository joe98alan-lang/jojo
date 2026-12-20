"""Fail-closed authorization for every sync and installer build.

The canonical runner owns discovery and emits a validated machine verdict.
Each operation gets a unique, durable receipt binding that verdict to the exact
source/test payload. Callers must revalidate the receipt immediately before
destination writes; a source edit during or after the suite revokes it.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
# 1.1.4: the buyer payload stopped carrying a dead link. Measured 2026-12-18:
# v1.1.3's staged content_gen still fell back to
# "https://jojo-tools.joe98alan.workers.dev", a Cloudflare dev tunnel that now
# answers 404 on every path, so every video a buyer published stamped a dead
# "Free creator tools:" line, and the orders bridge dialed the same dead host on
# a five-minute schedule. The canonical repo refuses both; a buyer build has to
# ship that refusal, not the old fallback.
# 1.1.3: the front-door launcher stopped refusing Python 3.14, so the program a
# buyer installs changed underneath the number. Same number, two installers.
PORTABLE_VERSION = "1.1.4"
VERSION_STAMP_FILE = "PORTABLE-VERSION.json"
RECEIPT_FILE = "SHIP-GUARD-RECEIPT.json"
RECEIPT_DIR = "receipts"
OWNER_OVERRIDE_ENV = "JOJO_OWNER_ALLOW_RED"
OWNER_OVERRIDE_VALUE = "I_ACCEPT_RED_SUITE"
OWNER_OVERRIDE_FLAG = "--owner-red-override"

# The four names below describe the manifest run_tests.py writes, and this module
# compares its expectation against that file. They used to be typed in both places,
# so renaming a deferred check in one file made every build refuse with a receipt
# mismatch and nothing said why. The runner owns them now, in this direction:
# run_tests.py must stay runnable alone in an empty folder, which is what
# test_distribution_guard proves.
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))
from run_tests import (  # noqa: E402
    POST_SYNC_CHECK, POST_SYNC_TEST, PRE_DEPLOY_ENV, VERDICT_PREFIX)

SUITE_TIMEOUT = 900
RECEIPT_SCHEMA = 3

# The owner's silence window, and the only place its hours are written down.
QUIET_FROM, QUIET_TO = 0, 5
QUIET_OVERRIDE_ENV = "JOJO_SHIP_OVERRIDE"


def ship_window(now=None, env=None):
    """Why both ship doors are closed right now, or "" when they are open.

    00:00 to 05:00 local is his chosen silence: the night ships at 09:00, and a
    rested owner outlasts a heroic one. Measured 2026-12-18, the YouTube door
    honored that window and the Instagram door never heard of it, so a film that
    the ship queue had refused for being 00:11 went out on Reels at 00:11 anyway
    -- at the hour his channel earns nothing, and hours before his own judge
    called it broken. One law, both doors, read from here.

    JOJO_SHIP_OVERRIDE is his to set, with a reason; no code in this repo sets it.
    JOJO_TEST=1 lifts it, because a battery that reads the wall clock passes at
    09:00 and fails at 03:00 on identical code, and a test that flakes gets deleted.
    """
    import os as _os
    _src = env if env is not None else _os.environ
    if str(_src.get("JOJO_TEST", "") or "").strip() == "1":
        return ""
    _h = int(getattr(now or datetime.now(), "hour", 0))
    if not QUIET_FROM <= _h < QUIET_TO:
        return ""
    if str(_src.get(QUIET_OVERRIDE_ENV, "") or "").strip().lower() in (
            "1", "true", "yes", "override"):
        return ""
    return "quiet hours (%02d:xx, the window is %02d:00 to %02d:00)" % (
        _h, QUIET_FROM, QUIET_TO)


# Generated/runtime data is not source. In particular, receipts and stamps must
# not change the fingerprint when a portable re-runs its own suite.
_EXCLUDED_DIRS = {
    ".git", "__pycache__", ".pytest_cache", "output", "build", "dist",
    "venv", ".venv", "backups", "scratch", "temp_frames", "archive",
    "ai_clips", "audio", "voice_ref", "videos", "node_modules",
}
_GENERATED_NAMES = {VERSION_STAMP_FILE, RECEIPT_FILE, ".sync_log.json"}
_SECRET_NAMES = {
    ".env", "token.json", "client_secrets.json",
    "client_secrets.desktop-backup.json", "client_secrets.json.backup",
}
_ROOT_PAYLOAD_NAMES = {
    "requirements.txt", "THIRD-PARTY-NOTICES", "TRIAL_README.txt",
    "README_MAC.txt", "README.md", "README_MAP.md", "LICENSE",
    "LICENSE-BUYER.txt", ".env.example", "0 - Setup (run me first).sh",
    "1 - Start Studio.command", "0 - START JOJO Studio.bat",
    "1 - First Time Setup.bat",
}


class ShipGuardError(RuntimeError):
    """Shipping is not authorized; no destination write may start."""


def add_owner_override_argument(parser):
    """Give every build entry point the same explicit owner escape hatch."""
    parser.add_argument(
        OWNER_OVERRIDE_FLAG, metavar=OWNER_OVERRIDE_VALUE,
        choices=[OWNER_OVERRIDE_VALUE],
        help="owner-only: permit a completed red suite; never bypasses an "
             "empty/missing suite, interruption, or receipt failure")


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _digest(receipt):
    clean = {key: value for key, value in receipt.items()
             if key != "receipt_sha256"}
    raw = json.dumps(clean, sort_keys=True, ensure_ascii=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _fsync_directory(path):
    """Persist the directory entry where the platform supports directory fsync."""
    if os.name == "nt":
        return
    try:
        fd = os.open(str(path), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        pass


def _atomic_replace_bytes(path, data):
    """Durable temp+fsync+replace for generated stamps/receipt copies."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        _fsync_directory(path.parent)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _write_receipt(path, receipt):
    """Publish one complete receipt without ever overwriting another operation.

    A hard-link publication is atomic and exclusive on the supported local
    filesystems. A crash can leave an unpublished temp file, never a partial
    final receipt; a concurrent operation cannot replace this operation's file.
    """
    path = Path(path)
    if path.exists():
        raise ShipGuardError("receipt already exists: " + str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    saved = dict(receipt)
    saved["receipt_path"] = str(path.resolve())
    saved["receipt_sha256"] = _digest(saved)
    data = (json.dumps(saved, indent=2, sort_keys=True) + "\n").encode("utf-8")
    fd, temporary = tempfile.mkstemp(dir=str(path.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.link(temporary, path)
        _fsync_directory(path.parent)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
    return saved


def _new_receipt_path(base, operation):
    slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", operation).strip("-.") or "operation"
    token = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return Path(base) / "output" / RECEIPT_DIR / f"{slug}-{token}-{uuid.uuid4().hex}.json"


def _override_source(cli_value):
    """Resolve the exact override, never a generic truthy environment value."""
    if cli_value is not None:
        if cli_value != OWNER_OVERRIDE_VALUE:
            raise ShipGuardError(
                f"{OWNER_OVERRIDE_FLAG} must be exactly {OWNER_OVERRIDE_VALUE}")
        return "cli:" + OWNER_OVERRIDE_FLAG
    if OWNER_OVERRIDE_ENV in os.environ:
        if os.environ[OWNER_OVERRIDE_ENV] != OWNER_OVERRIDE_VALUE:
            raise ShipGuardError(
                f"{OWNER_OVERRIDE_ENV} must be exactly {OWNER_OVERRIDE_VALUE}")
        return "environment:" + OWNER_OVERRIDE_ENV
    return None


def _tree_files(base):
    base = Path(base)
    for root, dirs, files in os.walk(base):
        root_path = Path(root)
        dirs[:] = sorted(directory for directory in dirs
                         if directory not in _EXCLUDED_DIRS)
        for name in sorted(files):
            path = root_path / name
            rel = path.relative_to(base)
            if name in _GENERATED_NAMES or name in _SECRET_NAMES:
                continue
            if len(rel.parts) == 1:
                if path.suffix != ".py" and name not in _ROOT_PAYLOAD_NAMES:
                    continue
            yield rel.as_posix(), path


def _fingerprint_files(base, files):
    rows = {}
    for rel, path in files:
        rows[rel] = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    encoded = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest(), rows


def fingerprint_payload(base):
    """Hash source, canonical tests, builder modules, and shipped static data."""
    return _fingerprint_files(base, _tree_files(base))


def _extra_files(label, target):
    target = Path(target)
    if target.is_file():
        return [(label + "/" + target.name, target)]
    if not target.is_dir():
        raise ShipGuardError(f"fingerprint payload is missing: {target}")
    rows = []
    for root, dirs, files in os.walk(target):
        dirs[:] = sorted(d for d in dirs if d not in _EXCLUDED_DIRS)
        for name in sorted(files):
            path = Path(root) / name
            if name in _GENERATED_NAMES:
                continue
            rows.append((label + "/" + path.relative_to(target).as_posix(), path))
    return rows


def fingerprint_extras(extra_paths=None):
    result = {}
    for label, target in (extra_paths or {}).items():
        digest, _rows = _fingerprint_files(label, _extra_files(label, target))
        result[label] = digest
    return result


def _validate_runner_summary(output, returncode, pre_deploy=False, base=None):
    lines = output.splitlines()
    payload = None
    for index in range(len(lines) - 1, -1, -1):
        if lines[index].startswith(VERDICT_PREFIX):
            if any(line.strip() for line in lines[index + 1:]):
                break
            payload = lines[index][len(VERDICT_PREFIX):]
            break
    if payload is None:
        raise ShipGuardError("canonical runner emitted no final machine verdict")
    try:
        summary = json.loads(payload)
    except (TypeError, ValueError) as exc:
        raise ShipGuardError("canonical runner verdict is not valid JSON") from exc
    if not isinstance(summary, dict) or summary.get("schema") != 1:
        raise ShipGuardError("canonical runner verdict has an unsupported schema")
    counts = {}
    for key in ("discovered", "passed", "failed", "skipped"):
        value = summary.get(key)
        if type(value) is not int or value < 0:
            raise ShipGuardError(f"canonical runner verdict has invalid {key} count")
        counts[key] = value
    manifest = summary.get("manifest")
    if (not isinstance(manifest, list) or not manifest
            or not all(isinstance(name, str) and name.startswith("test_")
                       and name.endswith(".py") for name in manifest)
            or len(manifest) != counts["discovered"]
            or counts["passed"] + counts["failed"] + counts["skipped"]
            != counts["discovered"]):
        raise ShipGuardError("canonical runner verdict has no valid test manifest/counts")
    if summary.get("complete") is not True:
        raise ShipGuardError("canonical runner did not complete a real suite")
    scope = summary.get("scope", "full")
    deferred = summary.get("deferred", [])
    base_path = Path(base) if base else None
    has_post_sync_test = bool(base_path and (base_path / POST_SYNC_TEST).is_file())
    has_buyer_check = bool(base_path and (base_path / "test_buyer_copy.py").is_file())
    if pre_deploy:
        expected = [POST_SYNC_TEST] if has_post_sync_test else []
        if has_buyer_check:
            expected.append(POST_SYNC_CHECK)
        if scope != "source" or deferred != expected or POST_SYNC_TEST in manifest:
            raise ShipGuardError("pre-deploy verdict does not name its exact deferred scope")
    elif (scope != "full" or deferred != []
          or (has_post_sync_test and POST_SYNC_TEST not in manifest)):
        raise ShipGuardError("full-suite verdict is missing the post-sync checks")
    status = summary.get("status")
    if status == "green":
        valid = (returncode == 0 and counts["passed"] > 0
                 and counts["failed"] == 0)
    elif status == "red":
        valid = returncode == 1 and counts["failed"] > 0
    elif status == "skipped":
        valid = (returncode == 3 and counts["passed"] == 0
                 and counts["failed"] == 0 and counts["skipped"] > 0)
    else:
        valid = False
    if not valid:
        raise ShipGuardError(
            f"canonical runner verdict {status!r} contradicts exit {returncode}/counts")
    return summary


def _validate_receipt_dict(receipt):
    if not isinstance(receipt, dict) or receipt.get("schema") != RECEIPT_SCHEMA:
        raise ShipGuardError("guard receipt has an unsupported schema")
    if receipt.get("verdict") not in ("green", "override", "red", "error"):
        raise ShipGuardError("guard receipt has an invalid verdict")
    expected = receipt.get("receipt_sha256")
    if not isinstance(expected, str) or expected != _digest(receipt):
        raise ShipGuardError("guard receipt digest does not match its contents")
    if (receipt["verdict"] in ("green", "override")
            and (not receipt.get("source_fingerprint") or not receipt.get("source_files"))):
        raise ShipGuardError("guard receipt has no source/test fingerprint")
    if receipt.get("suite_scope") not in ("full", "source"):
        raise ShipGuardError("guard receipt has no valid suite scope")
    summary = receipt.get("runner_summary")
    if isinstance(summary, dict) and summary.get("scope", "full") != receipt["suite_scope"]:
        raise ShipGuardError("guard receipt scope contradicts its runner verdict")
    return receipt


def load_receipt(path):
    try:
        receipt = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ShipGuardError(f"guard receipt is unavailable: {path}: {exc}") from exc
    return _validate_receipt_dict(receipt)


def assert_receipt_current(receipt):
    """Revalidate durable evidence and source immediately before a write."""
    _validate_receipt_dict(receipt)
    if receipt.get("verdict") not in ("green", "override"):
        raise ShipGuardError("guard receipt is not a green/override authorization")
    receipt_path = receipt.get("receipt_path")
    if not receipt_path:
        raise ShipGuardError("guard receipt has no durable path")
    durable = load_receipt(receipt_path)
    if durable != receipt:
        raise ShipGuardError("durable guard receipt changed after the suite")
    try:
        fingerprint, files = fingerprint_payload(receipt["base"])
        extras = fingerprint_extras(receipt.get("extra_fingerprints_targets"))
    except Exception as exc:  # noqa: BLE001
        raise ShipGuardError(f"source payload can no longer be fingerprinted: {exc}") from exc
    if fingerprint != receipt["source_fingerprint"] or files != receipt["source_files"]:
        raise ShipGuardError("source/test payload changed after the canonical suite")
    if extras != receipt.get("extra_fingerprints"):
        raise ShipGuardError("operation payload changed after the canonical suite")
    return receipt


def require_green_suite(operation, *, base=None, runner=None,
                        owner_override=None, receipt_path=None,
                        version=PORTABLE_VERSION, extra_paths=None,
                        pre_deploy=False):
    """Run the canonical suite and return a current, durable authorization."""
    base = Path(base).resolve() if base is not None else BASE
    runner = Path(runner).resolve() if runner is not None else base / "run_tests.py"
    receipt_path = (Path(receipt_path).resolve() if receipt_path is not None
                    else _new_receipt_path(base, operation))
    receipt = {
        "schema": RECEIPT_SCHEMA, "time": _now(), "operation": operation,
        "operation_id": uuid.uuid4().hex, "product": "JOJO Studio",
        "version": version, "base": str(base), "suite": str(runner),
        "suite_scope": "source" if pre_deploy else "full",
        "runner": str(Path(sys.executable).resolve()), "returncode": None,
        "verdict": "error", "owner_override": False, "override_source": None,
        "runner_summary": None, "extra_fingerprints_targets": {
            key: str(Path(value).resolve()) for key, value in (extra_paths or {}).items()},
        "output_tail": "",
    }

    def record():
        nonlocal receipt
        try:
            receipt = _write_receipt(receipt_path, receipt)
            return True
        except Exception as exc:  # noqa: BLE001
            receipt["receipt_error"] = str(exc)
            print(f"SHIP GUARD ERROR: cannot write receipt {receipt_path}: {exc}",
                  file=sys.stderr)
            return False

    def refuse(message, recorded=True):
        raise ShipGuardError(message + "; no destination was touched"
                             + ("" if recorded else "; refusal was not receipted"))

    try:
        source = _override_source(owner_override)
    except ShipGuardError as exc:
        receipt["error"] = str(exc)
        record()
        refuse(str(exc))

    receipt["owner_override"] = source is not None
    receipt["override_source"] = source
    if source:
        print(f"OWNER OVERRIDE SUPPLIED: {source} = {OWNER_OVERRIDE_VALUE}")
        print("OWNER OVERRIDE: only a completed red suite may proceed; empty, "
              "missing, interrupted and unreceipted suites still refuse")

    python = Path(sys.executable)
    if not base.is_dir():
        receipt["error"] = f"suite directory is missing: {base}"
        record()
        refuse(receipt["error"])
    if not runner.is_file():
        receipt["error"] = f"canonical suite is missing: {runner}"
        record()
        refuse(receipt["error"])
    if not python.is_file():
        receipt["error"] = f"Python runner is missing: {python}"
        record()
        refuse(receipt["error"])

    try:
        receipt["source_fingerprint"], receipt["source_files"] = fingerprint_payload(base)
        receipt["extra_fingerprints"] = fingerprint_extras(extra_paths)
    except Exception as exc:  # noqa: BLE001
        receipt["error"] = f"source/test payload cannot be fingerprinted: {exc}"
        record()
        refuse(receipt["error"])

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.setdefault("JOJO_TEST", "1")
    # The override authorizes this operation only, never nested calls in tests.
    env.pop(OWNER_OVERRIDE_ENV, None)
    if pre_deploy:
        env[PRE_DEPLOY_ENV] = "1"
    else:
        env.pop(PRE_DEPLOY_ENV, None)
    command = [str(python), str(runner)]
    if pre_deploy:
        command.append("--pre-deploy")
    result = None
    output = ""
    try:
        result = subprocess.run(
            command, cwd=str(base), env=env,
            capture_output=True, timeout=SUITE_TIMEOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        output = ((result.stdout or b"") + (result.stderr or b"")).decode(
            "utf-8", "replace")
        receipt["returncode"] = result.returncode
        if output.strip():
            print(output.rstrip())
    except subprocess.TimeoutExpired as exc:
        output = ((exc.stdout or b"") + (exc.stderr or b"")).decode(
            "utf-8", "replace")
        receipt["error"] = f"canonical suite timed out after {SUITE_TIMEOUT}s"
        if output.strip():
            print(output.rstrip())
    except Exception as exc:  # noqa: BLE001
        receipt["error"] = f"canonical suite could not run: {exc}"
    receipt["output_tail"] = output[-4000:]

    try:
        current, files = fingerprint_payload(base)
        extras = fingerprint_extras(extra_paths)
        if current != receipt["source_fingerprint"] or files != receipt["source_files"]:
            raise ShipGuardError("source/test payload changed during the canonical suite")
        if extras != receipt["extra_fingerprints"]:
            raise ShipGuardError("operation payload changed during the canonical suite")
        receipt["revalidated_utc"] = _now()
        if not receipt.get("error"):
            receipt["runner_summary"] = _validate_runner_summary(
                output, result.returncode, pre_deploy=pre_deploy, base=base)
    except ShipGuardError as exc:
        receipt["error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        receipt["error"] = f"source/test payload changed during the canonical suite: {exc}"

    if receipt.get("error"):
        receipt["verdict"] = "error"
    elif receipt["runner_summary"]["status"] == "green":
        receipt["verdict"] = "green"
    elif receipt["runner_summary"]["status"] == "red" and source:
        receipt["verdict"] = "override"
    elif receipt["runner_summary"]["status"] == "red":
        receipt["verdict"] = "red"
    else:
        receipt["error"] = "owner override requires a genuinely completed red suite"
        receipt["verdict"] = "error"

    recorded = record()
    if not recorded:
        refuse("suite verdict could not be receipted", recorded=False)
    if receipt["verdict"] not in ("green", "override"):
        if receipt.get("error"):
            refuse(receipt["error"])
        refuse(f"canonical suite is red (exit {receipt['returncode']}); receipt {receipt_path}. "
               f"Owner override requires {OWNER_OVERRIDE_FLAG} {OWNER_OVERRIDE_VALUE} "
               f"or {OWNER_OVERRIDE_ENV}={OWNER_OVERRIDE_VALUE}")
    try:
        assert_receipt_current(receipt)
    except ShipGuardError as exc:
        # The historical receipt stays immutable; the changed source simply has
        # no current authorization. Never touch a destination.
        refuse(str(exc))
    print(f"SHIP GUARD {receipt['verdict'].upper()}: {operation}; "
          f"receipt {receipt_path}")
    return receipt


def stamp_portable(destination, receipt, version=PORTABLE_VERSION):
    """Copy the durable receipt, then atomically stamp this exact payload."""
    assert_receipt_current(receipt)
    if receipt.get("version") != version:
        raise ShipGuardError("guard receipt version does not match the portable")
    destination = Path(destination)
    receipt_name = RECEIPT_FILE
    receipt_copy = destination / receipt_name
    _atomic_replace_bytes(receipt_copy, Path(receipt["receipt_path"]).read_bytes())
    stamp = {
        "product": "JOJO Studio", "version": version,
        "suite_verdict": receipt["verdict"],
        "suite_scope": receipt.get("suite_scope"),
        "suite_returncode": receipt.get("returncode"),
        "suite": receipt.get("suite"), "operation": receipt.get("operation"),
        "owner_override": bool(receipt.get("owner_override")),
        "override_source": receipt.get("override_source"),
        "guard_receipt_sha256": receipt["receipt_sha256"],
        "guard_receipt_file": receipt_name,
        "source_fingerprint": receipt["source_fingerprint"],
        "stamped_utc": _now(),
    }
    path = destination / VERSION_STAMP_FILE
    _atomic_replace_bytes(path, (json.dumps(stamp, indent=2, sort_keys=True) + "\n").encode())
    return path
