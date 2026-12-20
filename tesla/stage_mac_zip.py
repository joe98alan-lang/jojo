"""Zip the macOS build folder produced by THIS portable's own builder.

The guard, staged payload, and archive source are all resolved from this
script's location. A stamp from another tree, a missing source receipt, or any
post-suite edit refuses before an archive or destination directory is written.
"""
import argparse
import hashlib
import json
import os
import stat
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(HERE))
import build_tesla as BT  # noqa: E402
from ship_guard import (RECEIPT_FILE, VERSION_STAMP_FILE, ShipGuardError,
                        assert_receipt_current, load_receipt)  # noqa: E402

MAC_NAME = "JOJO-Studio-mac-" + BT.VERSION
SRC = HERE / "dist" / MAC_NAME
DESKTOP = Path.home() / "OneDrive" / "Desktop"
TARGETS = [
    DESKTOP / (MAC_NAME + ".zip"),
    DESKTOP / "JOJO Studio - macOS" / (MAC_NAME + ".zip"),
]
ZIP_RECEIPT_FILE = "MAC-ZIP-GUARD-RECEIPT.json"
EXEC_SUFFIX = (".command", ".sh")


def resolve_locations(script_file=None):
    """Resolve both trees from the entry script, never an imported builder."""
    here = Path(script_file or __file__).resolve().parent
    return here.parent, here / "dist" / MAC_NAME


def mode_for(rel):
    if rel.endswith("/"):
        return stat.S_IFDIR | 0o755
    if os.path.basename(rel).endswith(EXEC_SUFFIX):
        return stat.S_IFREG | 0o755
    return stat.S_IFREG | 0o644


def verify_staged_payload(src, receipt):
    """Prove the stamp, embedded receipt, and every staged byte match this tree."""
    assert_receipt_current(receipt)
    payload = Path(src) / "payload"
    try:
        meta = json.loads((payload / VERSION_STAMP_FILE).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ShipGuardError(f"staged payload has no readable version stamp: {exc}") from exc
    if (meta.get("version") != BT.VERSION
            or meta.get("suite_verdict") not in ("green", "override")
            or not meta.get("guard_receipt_sha256")):
        raise ShipGuardError("staged payload stamp is not a receipted green/override build")
    receipt_name = meta.get("guard_receipt_file", RECEIPT_FILE)
    if Path(receipt_name).name != receipt_name:
        raise ShipGuardError("stamped guard receipt path escapes the payload")
    staged_receipt = load_receipt(payload / receipt_name)
    if staged_receipt["verdict"] not in ("green", "override"):
        raise ShipGuardError("staged source receipt is not a shipping authorization")
    if staged_receipt["receipt_sha256"] != meta["guard_receipt_sha256"]:
        raise ShipGuardError("staged stamp does not match its source receipt")
    if (staged_receipt["base"] != receipt["base"]
            or staged_receipt["source_fingerprint"] != receipt["source_fingerprint"]
            or staged_receipt["source_files"] != receipt["source_files"]
            or staged_receipt["operation"] != "tesla/build_tesla_mac.py"):
        raise ShipGuardError("staged receipt belongs to a different source tree/operation")
    if meta.get("source_fingerprint") != receipt["source_fingerprint"]:
        raise ShipGuardError("staged stamp belongs to a different source tree")
    # Scripts are destination artifacts too: they must be the ones this exact
    # builder/version generates, not a stale or foreign folder's launcher.
    import build_tesla_mac as BM  # noqa: E402
    if Path(BM.BASE).resolve() != Path(receipt["base"]).resolve():
        raise ShipGuardError("staged script checker belongs to a different source tree")
    expected_script = BM.DMG_SCRIPT.replace("__VERSION__", BT.VERSION)
    expected_readme = BM.README.replace("{version}", BT.VERSION)
    try:
        actual_script = (Path(src) / "Make DMG.command").read_text(encoding="utf-8")
        actual_readme = (Path(src) / "READ ME - build the DMG.txt").read_text(encoding="utf-8")
    except OSError as exc:
        raise ShipGuardError(f"staged Mac scripts are missing: {exc}") from exc
    if actual_script != expected_script or actual_readme != expected_readme:
        raise ShipGuardError("staged Mac scripts do not match this builder/tree")

    generated = {VERSION_STAMP_FILE, receipt_name}
    seen = set()
    for path in sorted(payload.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(payload).as_posix()
        if rel in generated:
            continue
        expected = receipt["source_files"].get(rel)
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if expected is None or actual != expected:
            raise ShipGuardError("staged payload differs from the tested source: " + rel)
        seen.add(rel)
    for required in ("app.py", "run_tests.py", "ship_guard.py"):
        if required not in seen:
            raise ShipGuardError("staged payload is missing " + required)
    return payload


def build(dst, receipt):
    """Write one archive only after a final source/stage revalidation."""
    assert_receipt_current(receipt)
    verify_staged_payload(SRC, receipt)
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    # Revalidate after mkdir, immediately before the archive file is opened.
    assert_receipt_current(receipt)
    n = 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
        for root, dirs, files in os.walk(SRC):
            dirs.sort()
            for name in sorted(files):
                full = Path(root) / name
                rel = full.relative_to(SRC.parent).as_posix()
                info = zipfile.ZipInfo(rel, date_time=(2026, 11, 2, 0, 0, 0))
                info.external_attr = mode_for(rel) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, full.read_bytes())
                n += 1
        # The payload keeps its staging receipt. This additional immutable
        # receipt proves the zip operation and its pre-write stage fingerprint.
        archive.writestr(ZIP_RECEIPT_FILE, Path(receipt["receipt_path"]).read_bytes())
    return n, dst.stat().st_size


def _main(argv=None):
    parser = argparse.ArgumentParser()
    BT.add_owner_override_argument(parser)
    args = parser.parse_args(argv)
    expected_base, expected_src = resolve_locations()
    if BASE.resolve() != expected_base.resolve() or Path(SRC).resolve() != expected_src.resolve():
        print("MAC ZIP REFUSED: source/guard paths do not resolve from this script",
              file=sys.stderr)
        return 1
    if not Path(SRC).is_dir():
        print(f"MAC ZIP REFUSED: staged Mac build is missing: {SRC}", file=sys.stderr)
        return 1
    try:
        receipt = BT.require_green_suite(
            "tesla/stage_mac_zip.py", base=BASE, pre_deploy=True,
            owner_override=args.owner_red_override, version=BT.VERSION,
            extra_paths={"mac_stage": SRC})
        verify_staged_payload(SRC, receipt)
    except ShipGuardError as exc:
        print("MAC ZIP REFUSED: " + str(exc), file=sys.stderr)
        return 1
    for target in TARGETS:
        try:
            count, size = build(target, receipt)
        except ShipGuardError as exc:
            print("MAC ZIP REFUSED: " + str(exc), file=sys.stderr)
            return 1
        print(f"{target}\n  {count} files, {size / 1024:.0f} KB")
    if TARGETS:
        with zipfile.ZipFile(TARGETS[0]) as archive:
            for info in archive.infolist():
                if info.filename.endswith(EXEC_SUFFIX):
                    print(f"  mode {oct((info.external_attr >> 16) & 0o777)}  {info.filename}")
    return 0


def main(argv=None):
    try:
        return _main(argv)
    except ShipGuardError as exc:
        print("MAC ZIP REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
