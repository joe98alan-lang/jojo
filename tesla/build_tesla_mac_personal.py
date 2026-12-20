"""Build the OWNER'S personal macOS copy: the same studio, carrying his real keys.

Why this is a separate program and not a flag on the buyer build
----------------------------------------------------------------
The buyer pipeline spends its whole existence making sure no secret travels:
build_tesla.screen() aborts the moment a key SHAPE appears anywhere in a
payload. This build has the opposite contract -- if his .env, his YouTube
authorisation token and his Google OAuth client file are NOT inside, it has
failed. One flag shared between the two would eventually be flipped by someone
in a hurry and a keyed copy would go out to a stranger. Two programs, two
assertions, one file list between them.

What stays identical to the buyer copy: the code. The same allowlist
(sync_portable.SYNC_FILES + ICON_FILES) and the same Mac launchers are staged
here, so the Mac he runs at home and the Mac a buyer installs cannot drift
apart. What differs is his private data, and his private data only.

Three guards this program enforces on itself:
  * the destination may not be inside tesla/ and may not be (or sit inside)
    any folder sync_portable mirrors onto -- a keyed copy in a sync target is
    a leak waiting for one careless sale;
  * after staging, the folder is scanned a second time: his keys may appear in
    exactly the files he owns. A key that had leaked into a .py would be
    carried onto whoever's Mac this folder lands on next, and this build would
    be the thing that did it;
  * no key VALUE is ever printed. Names, byte counts, and alive/dead only.

Layout: the folder IS the studio (app.py at the top, next to .env), because he
double-clicks "1 - Start Studio.command" rather than installing from a .dmg.

Run:  python tesla/build_tesla_mac_personal.py
Then carry the .zip to the Mac (AirDrop/USB), unzip, double-click the starter.
Setup keeps an existing .env, so his keys are already in place when the studio
opens and no wizard asks him to paste anything.
"""
import argparse
import json
import shutil
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
sys.path.insert(0, str(BASE / "tesla"))

import build_tesla as BT  # noqa: E402  (same allowlist, same import checks)
import build_tesla_mac as BM  # noqa: E402  (same launchers, same Mac checks)
from sync_portable import NEVER_SYNC, PORTABLES  # noqa: E402
from ship_guard import assert_receipt_current, stamp_portable  # noqa: E402

OUT_DIR = Path.home() / "OneDrive" / "Desktop" / "JOJO-Studio-mac-PERSONAL"
MARKER = ".KEYED_COPY_DO_NOT_SELL"
#: The private files this copy exists to carry. A buyer build aborts if it
#: finds them; this one aborts if it does not.
KEYED_FILES = [".env", "token.json", "client_secrets.json"]
#: His own voiceprint: not a key, but biometric, and the local voice clone
#: stops working without it. Travels here, never to a buyer.
KEYED_ASSETS = ["assets/voice_ref"]
#: Proof of life per file -- a shape that must be present for the key to be
#: usable at all. Evaluated as a boolean; the values are never read out.
KEYED_PROOF = {
    ".env": lambda t: any("=" in ln and not ln.strip().startswith("#")
                          and ln.split("=", 1)[1].strip()
                          for ln in t.splitlines()),
    "token.json": lambda t: "refresh_token" in json.loads(t),
    "client_secrets.json": lambda t: bool(json.loads(t)),
}


def fail(msg):
    print("BUILD ABORTED: " + msg)
    sys.exit(1)


def guard_destination(out):
    """Refuse every path that could turn his keys into a product."""
    tesla = (BASE / "tesla").resolve()
    if str(out).startswith(str(tesla) + "\\") or \
            str(out).startswith(str(tesla) + "/"):
        fail("the keyed copy must not live inside tesla/ -- that tree is the "
             "buyer payload, and one careless re-stage would ship his keys")
    for p in PORTABLES:
        try:
            pr = Path(p).resolve()
        except Exception:  # noqa: BLE001
            continue
        if str(out) == str(pr) or str(out).startswith(str(pr) + "\\") or \
                str(out).startswith(str(pr) + "/"):
            fail(f"{out} sits on the sync target {pr}. sync_portable mirrors "
                 f"onto that folder, and its first act is to delete every "
                 f"NEVER_SYNC file it finds there -- it would eat his keys, "
                 f"or a later copy would carry them into a sale folder.")
    return out


def check_keyed_files():
    """Each private file: present, readable, and shaped like a live key."""
    rows = []
    for name in KEYED_FILES:
        src = BASE / name
        if not src.exists():
            fail(f"{name} is not in the master copy. This is the one build "
                 f"that file is ALLOWED in, and it is missing -- the copy it "
                 f"produces would be a buyer copy wearing his name.")
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            fail(f"cannot read {name}: {e}")
        try:
            alive = bool(KEYED_PROOF[name](text))
        except Exception as e:  # noqa: BLE001
            fail(f"{name} does not parse as its own format ({e}) -- the Mac "
                 f"studio would open and say the same thing on its Settings "
                 f"page.")
        if not alive:
            fail(f"{name} is there but holds nothing: every key in this copy "
                 f"would read as missing on the Mac.")
        rows.append((name, src.stat().st_size))
    return rows


def stage(pairs, keyed, receipt):
    """The studio folder itself, keys and all."""
    assert_receipt_current(receipt)
    if OUT_DIR.exists():
        shutil.rmtree(str(OUT_DIR))
    OUT_DIR.mkdir(parents=True)
    n = 0
    for src, rel in pairs:
        if rel.split("/")[0] in BM.WIN_ONLY:
            continue
        dst = OUT_DIR / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(str(src), str(dst))
        n += 1
    for rel in BM.MAC_ONLY:
        src = BASE / rel
        if not src.exists():
            fail("Mac launcher missing from master: " + rel)
        shutil.copy2(str(src), str(OUT_DIR / rel))
        n += 1
    for name, _size in keyed:
        shutil.copy2(str(BASE / name), str(OUT_DIR / name))
        n += 1
    wavs = 0
    for rel in KEYED_ASSETS:
        src = BASE / rel
        if not src.is_dir():
            continue
        dst = OUT_DIR / rel
        dst.mkdir(parents=True, exist_ok=True)
        for wav in sorted(src.glob("*.wav")):
            shutil.copy2(str(wav), str(dst / wav.name))
            n += 1
            wavs += 1
    (OUT_DIR / MARKER).write_text(
        "This folder is JOJO's OWN Mac copy.\n"
        "\n"
        "Inside it: his live API keys (.env), his YouTube authorisation "
        "(token.json), his Google OAuth client file (client_secrets.json) and "
        "his voice sample (assets/voice_ref).\n"
        "\n"
        "It is NOT a product. Do not sell it, do not email it, do not put it "
        "in a Tesla build, a portable, or a sync target.\n"
        "Built by tesla/build_tesla_mac_personal.py -- which refuses to build "
        "it anywhere else.\n"
        "\n"
        "To move it: the .zip next to this folder keeps the executable bits, "
        "so unzip on the Mac and double-click '1 - Start Studio.command'.\n",
        encoding="utf-8")
    return n, wavs


def keyed_shape_check():
    """His keys live in exactly the files he owns -- and nowhere else.

    The buyer screen asks the opposite question and would abort here by
    design. Asking it ourselves is what makes the difference between "a folder
    with his keys" and "a folder whose code has his keys baked into it".
    """
    allowed = set(KEYED_FILES)
    stray = []
    for p in sorted(OUT_DIR.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(OUT_DIR).as_posix()
        if rel in allowed:
            continue
        if p.name in NEVER_SYNC or "client_secret" in p.name.lower():
            stray.append(rel)
            continue
        if rel.startswith("assets/voice_ref/"):
            continue
        if p.suffix.lower() in (".py", ".txt", ".md", ".json", ".html",
                                ".example", ".ass"):
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")
            except Exception:  # noqa: BLE001
                continue
            for label, pat in BT.SECRET_PATTERNS:
                if pat.search(text):
                    stray.append(f"{rel} ({label})")
                    break
    if stray:
        for s in stray:
            print("  UNEXPECTED secret-shaped content: " + s)
        fail("the keyed copy must carry his private files and nothing else. "
             "A key inside the CODE would travel to any machine this folder "
             "lands on -- and to any Tesla build made from this copy")
    print(f"keyed shape: his keys sit in {len(allowed)} files he owns; the "
          f"code itself is clean of every key shape")


def _make_zip(out, receipt):
    """One file he can actually move, with the Unix modes that make the
    launchers runnable after unzip."""
    assert_receipt_current(receipt)
    import os
    import stat
    import zipfile
    dst = out.parent / (out.name + ".zip")
    if dst.exists():
        dst.unlink()
    n = 0
    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for root, dirs, files in os.walk(str(out)):
            dirs.sort()
            for f in sorted(files):
                full = Path(root) / f
                rel = full.relative_to(out.parent).as_posix()
                zi = zipfile.ZipInfo(rel, date_time=(2026, 11, 3, 0, 0, 0))
                if rel.endswith((".command", ".sh")):
                    zi.external_attr = (stat.S_IFREG | 0o755) << 16
                else:
                    zi.external_attr = (stat.S_IFREG | 0o644) << 16
                zi.compress_type = zipfile.ZIP_DEFLATED
                with open(str(full), "rb") as fh:
                    z.writestr(zi, fh.read())
                n += 1
    print(f"zip: {dst} ({n} entries, {dst.stat().st_size / 1024:.0f} KB)")
    with zipfile.ZipFile(str(dst)) as z:
        scripts = [i for i in z.infolist()
                   if i.filename.endswith((".command", ".sh"))]
        for i in scripts:
            mode = (i.external_attr >> 16) & 0o777
            if mode != 0o755:
                fail(f"{i.filename} zipped mode {oct(mode)} -- a Mac would "
                     f"not be able to run it")
    print(f"zip: {len(scripts)} Mac launcher(s) kept their executable bits")
    return dst


def _main(argv=None):
    ap = argparse.ArgumentParser()
    BT.add_owner_override_argument(ap)
    a = ap.parse_args(argv)
    print("JOJO Studio - the owner's own Mac copy (carries his keys) "
          + BT.VERSION)
    try:
        extra_paths = {"keyed/" + name: BASE / name for name in KEYED_FILES}
        for rel in KEYED_ASSETS:
            if (BASE / rel).is_dir():
                extra_paths["keyed/" + rel] = BASE / rel
        receipt = BT.require_green_suite(
            "tesla/build_tesla_mac_personal.py", base=BASE,
            owner_override=a.owner_red_override, version=BT.VERSION,
            extra_paths=extra_paths)
    except BT.ShipGuardError as exc:
        print("PERSONAL BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1
    if Path(BT.BASE).resolve() != BASE.resolve():
        raise BT.ShipGuardError("personal Mac guard and payload builder are different trees")
    out = guard_destination(OUT_DIR.resolve())
    print("destination: " + str(out))
    pairs = BT.collect()
    print("code list: " + str(len(pairs)) + " files -- the same allowlist the "
          "buyer builds ship")
    # The import and doc checks run on the master files, as the buyer build
    # does: every copy below is byte-identical, so one proves the other.
    BT.check_imports(pairs)
    BT.check_docs(pairs)
    keyed = check_keyed_files()
    for name, size in keyed:
        print(f"  carrying {name} ({size} bytes) -- present and shaped live")
    n, wavs = stage(pairs, keyed, receipt)
    if wavs:
        print(f"  carrying his voice sample ({wavs} wav) -- buyer builds never "
              f"see this file")
    print("staged: " + str(n) + " files (Windows .bat launchers left out)")
    keyed_shape_check()
    BM.payload_check(out)
    stamp_portable(out, receipt, version=BT.VERSION)
    # payload_check above already proved the two scripts are shebanged, LF and
    # BOM-free. What is specific to THIS build is that they exist at all: the
    # buyer path wraps them in a .dmg, his path is the folder, so a launcher
    # that did not stage leaves him a folder he cannot open.
    for rel in BM.MAC_ONLY:
        if not (out / rel).exists():
            fail(rel + " did not stage -- nothing to double-click on the Mac")
    print("Mac launchers present: setup, starter, and the one-shot guide")
    for t in ("test_mac_readiness.py", "test_mac_archive_location.py"):
        if not (out / t).exists():
            fail(f"{t} did not travel -- the Mac copy cannot re-check itself")
    print("guard tests travel: the Mac can prove its own locks, launchers and "
          "archive folder")
    dst = _make_zip(out, receipt)
    print()
    print("READY: " + str(out))
    print("  " + MARKER)
    print("  app.py + .env + token.json + client_secrets.json + launchers")
    print("  " + dst.name)
    print()
    print("TO THE MAC: AirDrop or USB the .zip, unzip it anywhere, double-click")
    print('"1 - Start Studio.command". Setup keeps the .env that is already')
    print("there, so nothing is asked of him but the one-time install.")
    print()
    print("This folder holds his keys. It is not a sale copy, it is not a")
    print("sync target, and it is not inside tesla/.")
    return 0


def main(argv=None):
    try:
        return _main(argv)
    except BT.ShipGuardError as exc:
        print("PERSONAL BUILD REFUSED: " + str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
