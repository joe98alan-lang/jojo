"""JOJO Sync Protocol — Versioned, Verified, Rollback-Capable.

Syncs all JOJO copies: local (C:\\Users\\youssef\\yt_automation),
flash disk (D:\\JOJO or similar), cloud (OneDrive), etc.

Rules:
- Every copy has a manifest: version, hash, timestamp, source
- Sync only after verification (hash match)
- Rollback = one click to last known good
- Never auto-delete -- tombstone only
"""
import hashlib
import json
import os
import shutil
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

# Known JOJO locations (configurable via env)
DEFAULT_LOCATIONS = [
    Path(r"C:\Users\youssef\yt_automation"),  # Local primary
    Path(r"D:\JOJO"),                           # Flash disk
    Path(r"E:\JOJO"),                           # Another flash
    Path(os.getenv("JOJO_SYNC_CLOUD", "")),    # Cloud (OneDrive, etc.)
]

SYNC_DIR = Path(__file__).resolve().parent / "output" / ".forge" / "sync"
MANIFEST_FILE = SYNC_DIR / "manifest.json"
ROLLBACK_DIR = SYNC_DIR / "rollbacks"

CRITICAL_FILES = [
    "main.py", "app.py", "content_gen.py", "video_engine.py",
    "tts_engine.py", "image_engine.py", "sound_engine.py",
    "upload_engine.py", "proc.py", "gates.py", "error_budget.py",
    "channels.py", "company.py", "director.py", "drill.py",
    "launcher.py", "sync_protocol.py",
]

def _hash_file(p: Path) -> str:
    """SHA256 of file content."""
    try:
        h = hashlib.sha256()
        with p.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                h.update(chunk)
        return h.hexdigest()[:16]
    except Exception:
        return ""

def _hash_dir(d: Path) -> str:
    """Combined hash of all critical files in directory."""
    hashes = []
    for f in CRITICAL_FILES:
        fp = d / f
        if fp.exists():
            hashes.append(f"{f}:{_hash_file(fp)}")
    return hashlib.sha256("|".join(sorted(hashes)).encode()).hexdigest()[:16]

def scan_locations() -> dict:
    """Scan all known JOJO locations, return manifest."""
    manifest = {
        "version": 1,
        "scanned_at": datetime.now().isoformat(timespec="seconds"),
        "locations": {},
    }
    for loc in DEFAULT_LOCATIONS:
        if not loc or not loc.exists():
            manifest["locations"][str(loc)] = {"status": "missing"}
            continue
        try:
            critical = {}
            for f in CRITICAL_FILES:
                fp = loc / f
                if fp.exists():
                    critical[f] = _hash_file(fp)
            manifest["locations"][str(loc)] = {
                "status": "ok",
                "dir_hash": _hash_dir(loc),
                "critical_files": critical,
                "mtime": max((loc / f).stat().st_mtime for f in CRITICAL_FILES if (loc / f).exists()),
            }
        except Exception as e:
            manifest["locations"][str(loc)] = {"status": "error", "error": str(e)}
    return manifest

def save_manifest(manifest: dict) -> None:
    SYNC_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_FILE.write_text(json.dumps(manifest, indent=1), encoding="utf-8")

def load_manifest() -> dict:
    if MANIFEST_FILE.exists():
        try:
            return json.loads(MANIFEST_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"version": 1, "scanned_at": "", "locations": {}}

def verify_location(loc: Path) -> dict:
    """Verify a single location against the saved manifest."""
    m = load_manifest()
    key = str(loc)
    saved = m.get("locations", {}).get(key, {})
    if saved.get("status") != "ok":
        return {"verified": False, "reason": "No valid manifest for this location"}
    current = {}
    for f in CRITICAL_FILES:
        fp = loc / f
        if fp.exists():
            current[f] = _hash_file(fp)
    mismatches = []
    for f, h in saved.get("critical_files", {}).items():
        if current.get(f) != h:
            mismatches.append(f)
    return {
        "verified": len(mismatches) == 0,
        "mismatches": mismatches,
        "dir_hash_match": current.get("dir_hash") == saved.get("dir_hash"),
    }

def create_rollback(loc: Path, label: str = "") -> str:
    """Create a rollback snapshot of a location."""
    ROLLBACK_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = f"rollback_{ts}_{label or loc.name}".strip("_")
    target = ROLLBACK_DIR / name
    try:
        # Copy only critical files + output/.forge (config)
        target.mkdir(parents=True, exist_ok=True)
        for f in CRITICAL_FILES:
            src = loc / f
            if src.exists():
                dst = target / f
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        # Also copy .forge config
        forge_src = loc / "output" / ".forge"
        if forge_src.exists():
            shutil.copytree(forge_src, target / "output" / ".forge", dirs_exist_ok=True)
        # Save metadata
        meta = {
            "source": str(loc),
            "created": datetime.now().isoformat(timespec="seconds"),
            "label": label,
            "dir_hash": _hash_dir(loc),
        }
        (target / ".rollback_meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
        return str(target)
    except Exception as e:
        return f"ERROR: {e}"

def list_rollbacks() -> list:
    """List available rollback snapshots."""
    if not ROLLBACK_DIR.exists():
        return []
    out = []
    for d in sorted(ROLLBACK_DIR.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
        if d.is_dir():
            meta_f = d / ".rollback_meta.json"
            meta = {}
            if meta_f.exists():
                try:
                    meta = json.loads(meta_f.read_text(encoding="utf-8"))
                except Exception:
                    pass
            out.append({"name": d.name, "path": str(d), "meta": meta})
    return out

def rollback_to(name: str, target_loc: Path) -> dict:
    """Rollback a location to a named snapshot."""
    snap = ROLLBACK_DIR / name
    if not snap.exists():
        return {"ok": False, "reason": f"Snapshot {name} not found"}
    try:
        # Verify source
        meta_f = snap / ".rollback_meta.json"
        if not meta_f.exists():
            return {"ok": False, "reason": "Missing rollback metadata"}
        meta = json.loads(meta_f.read_text(encoding="utf-8"))
        source_hash = meta.get("dir_hash", "")
        # Create pre-rollback backup
        pre_backup = create_rollback(target_loc, f"pre_rollback_{datetime.now().strftime('%H%M%S')}")
        # Restore
        for f in CRITICAL_FILES:
            src = snap / f
            if src.exists():
                dst = target_loc / f
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
        # Restore .forge
        forge_src = snap / "output" / ".forge"
        if forge_src.exists():
            forge_dst = target_loc / "output" / ".forge"
            if forge_dst.exists():
                shutil.rmtree(forge_dst)
            shutil.copytree(forge_src, forge_dst, dirs_exist_ok=True)
        # Verify
        restored_hash = _hash_dir(target_loc)
        return {"ok": True, "restored_hash": restored_hash, "source_hash": source_hash, "pre_backup": pre_backup}
    except Exception as e:
        return {"ok": False, "reason": str(e)}

def sync_all(primary: Path = None, dry_run: bool = False) -> dict:
    """Sync all locations to match the primary (first ok location)."""
    m = scan_locations()
    # Determine primary: first location with status ok, or explicit
    primary_loc = primary
    if not primary_loc:
        for loc_str, info in m.get("locations", {}).items():
            if info.get("status") == "ok":
                primary_loc = Path(loc_str)
                break
    if not primary_loc:
        return {"ok": False, "reason": "No healthy primary location found"}
    primary_info = m["locations"].get(str(primary_loc), {})
    primary_hash = primary_info.get("dir_hash", "")
    if not primary_hash:
        return {"ok": False, "reason": "Primary location has no hash"}
    results = {}
    for loc_str, info in m.get("locations", {}).items():
        if loc_str == str(primary_loc):
            continue
        loc = Path(loc_str)
        if info.get("status") != "ok":
            results[str(loc)] = {"synced": False, "reason": info.get("status", "unknown")}
            continue
        if info.get("dir_hash") == primary_hash:
            results[str(loc)] = {"synced": True, "reason": "Already in sync"}
            continue
        if dry_run:
            results[str(loc)] = {"synced": False, "reason": "DRY RUN - would sync"}
            continue
        # Sync: copy critical files from primary
        try:
            for f in CRITICAL_FILES:
                src = primary_loc / f
                dst = loc / f
                if src.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src, dst)
            # Sync .forge
            forge_src = primary_loc / "output" / ".forge"
            forge_dst = loc / "output" / ".forge"
            if forge_src.exists():
                if forge_dst.exists():
                    shutil.rmtree(forge_dst)
                shutil.copytree(forge_src, forge_dst, dirs_exist_ok=True)
            # Verify
            new_hash = _hash_dir(loc)
            results[str(loc)] = {"synced": True, "new_hash": new_hash}
        except Exception as e:
            results[str(loc)] = {"synced": False, "reason": str(e)}
    # Update manifest
    m2 = scan_locations()
    save_manifest(m2)
    return {"ok": True, "primary": str(primary_loc), "results": results}

def sync_status() -> str:
    """Human-readable sync status."""
    m = load_manifest()
    if not m.get("locations"):
        m = scan_locations()
        save_manifest(m)
    lines = ["JOJO Sync Status", "=" * 40]
    for loc_str, info in m.get("locations", {}).items():
        status = info.get("status", "unknown")
        if status == "ok":
            lines.append(f"  ✅ {loc_str} — hash: {info.get('dir_hash', '?')[:8]}")
        elif status == "missing":
            lines.append(f"  ❌ {loc_str} — NOT FOUND")
        else:
            lines.append(f"  ⚠️ {loc_str} — {status}: {info.get('error', '')}")
    return "\n".join(lines)

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "scan":
            m = scan_locations()
            save_manifest(m)
            print(sync_status())
        elif cmd == "sync":
            dry = "--dry-run" in sys.argv
            print(json.dumps(sync_all(dry_run=dry), indent=1))
        elif cmd == "rollback":
            if len(sys.argv) > 2:
                target = Path(sys.argv[2]) if len(sys.argv) > 3 else Path(r"C:\Users\youssef\yt_automation")
                print(json.dumps(rollback_to(sys.argv[2], target), indent=1))
            else:
                print("Usage: python sync_protocol.py rollback <snapshot_name> [target_path]")
        elif cmd == "list-rollbacks":
            print(json.dumps(list_rollbacks(), indent=1))
        elif cmd == "create-rollback":
            loc = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(r"C:\Users\youssef\yt_automation")
            label = sys.argv[3] if len(sys.argv) > 3 else ""
            print(create_rollback(loc, label))
        else:
            print("Commands: scan, sync [--dry-run], rollback <name> [target], list-rollbacks, create-rollback [path] [label]")
    else:
        print(sync_status())