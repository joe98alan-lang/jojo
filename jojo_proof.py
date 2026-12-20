#!/usr/bin/env python3
"""
jojo_proof.py - JOJO Studio safety net + proof system (stdlib only, Windows-friendly)

What it does (and deliberately does NOT do):
  * backup / restore : timestamped, compile-checked copies of your .py files.
                       Never deletes anything. Restore saves the current file first.
  * audit            : reads output/.forge/*.json and outcomes.jsonl, reports gates,
                       baseline retention, noisy rows, winners/losers, red flags.
  * preflight        : scans one video's meta/audit JSON for known failure signs
                       (low semantic score, voice 'too long', stage over budget).
  * exp new/list/eval: pre-registered experiments. A change only counts as a win if
                       retention on enough views beats the frozen baseline.
  * It NEVER creates override files and NEVER relaxes a gate. Gates are reported only.

Usage (run from anywhere):
  python jojo_proof.py backup   --root C:\\Users\\youssef\\yt_automation
  python jojo_proof.py restore  --root C:\\Users\\youssef\\yt_automation
  python jojo_proof.py audit    --root C:\\Users\\youssef\\yt_automation
  python jojo_proof.py preflight --root ... --file path\\to\\video_meta.json
  python jojo_proof.py exp new  --root ... --name hook_v2 --hypothesis "question hooks raise avg_pct" --window 14
  python jojo_proof.py exp list --root ...
  python jojo_proof.py exp eval --root ... --name hook_v2
"""
import argparse, datetime as dt, json, os, py_compile, random, shutil, statistics, sys
from pathlib import Path

# ---------- tolerant field lookup (your schema may differ; add aliases here) ----------
ALIASES = {
    "id":    ["video_id", "videoId", "id", "run_id"],
    "title": ["title", "name"],
    "views": ["views", "view_count", "viewCount"],
    "pct":   ["avg_pct", "averageViewPercentage", "avg_view_pct", "avg_view_percentage", "retention_pct"],
    "hook":  ["hook30", "hook_30", "retention_30s"],
    "subs":  ["subs", "subscribersGained", "subsGained"],
    "date":  ["publishedAt", "published_at", "uploaded_at", "date"],
}
BAD_WORDS = {"RED", "FAIL", "FAILED", "HOLD", "PARK", "PARKED", "BLOCKED"}
SHORTS_BAR = 70.0          # retention % you said you are aiming at
MIN_VIEWS_DEFAULT = 200    # below this, retention % is mostly noise
STAMP = lambda: dt.datetime.now().strftime("%Y%m%d_%H%M%S")


def pick(d, key):
    for a in ALIASES[key]:
        if a in d and d[a] is not None:
            return d[a]
    return None


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def parse_date(s):
    if not s:
        return None
    s = str(s).replace("Z", "+00:00")
    for f in (lambda v: dt.datetime.fromisoformat(v),
              lambda v: dt.datetime.strptime(v[:10], "%Y-%m-%d")):
        try:
            d = f(s)
            return d.replace(tzinfo=None)
        except Exception:
            pass
    return None


def forge(root):
    return Path(root) / "output" / ".forge"


def load_outcomes(root):
    p = forge(root) / "outcomes.jsonl"
    rows = []
    if not p.exists():
        return rows, p
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            r = json.loads(line)
        except Exception:
            print(f"  ! skipped unreadable line in {p.name}: {line[:60]}...", file=sys.stderr)
            continue
        rows.append({
            "id": pick(r, "id"), "title": pick(r, "title") or "?",
            "views": num(pick(r, "views")), "pct": num(pick(r, "pct")),
            "hook": num(pick(r, "hook")), "subs": num(pick(r, "subs")),
            "date": parse_date(pick(r, "date")), "raw": r,
        })
    return rows, p


# ------------------------------- backup / restore -------------------------------
def py_files(root):
    return sorted(p for p in Path(root).glob("*.py") if p.is_file())


def compiles(path):
    try:
        compile(Path(path).read_bytes(), str(path), "exec")
        return True
    except Exception:
        return False


def cmd_backup(a):
    root = Path(a.root)
    dest = root / "backups" / dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    dest.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for f in py_files(root):
        shutil.copy2(f, dest / f.name)
        manifest[f.name] = compiles(f)
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2))
    bad = [k for k, v in manifest.items() if not v]
    print(f"Backed up {len(manifest)} files -> {dest}")
    if bad:
        print("WARNING - these do not compile right now (backup marked not-good):", ", ".join(bad))
    else:
        print("All files compile. This backup is marked GOOD.")


def cmd_restore(a):
    root = Path(a.root)
    base = root / "backups"
    if not base.exists():
        sys.exit("No backups folder. Run backup while the app still works.")
    for d in sorted((p for p in base.iterdir() if p.is_dir()), reverse=True):
        m = d / "manifest.json"
        if not m.exists():
            continue
        man = json.loads(m.read_text())
        if man and all(man.values()):
            stamp = STAMP()
            for f in d.glob("*.py"):
                tgt = root / f.name
                if tgt.exists():
                    shutil.copy2(tgt, root / f"{f.name}.saved_{stamp}")
                shutil.copy2(f, tgt)
            print(f"Restored last GOOD backup: {d.name}")
            print(f"Your previous files were kept as *.saved_{stamp}. Nothing was deleted.")
            return
    sys.exit("No fully-compiling backup found.")


# ------------------------------------ audit -------------------------------------
def walk(o, path=""):
    if isinstance(o, dict):
        for k, v in o.items():
            yield from walk(v, f"{path}.{k}" if path else str(k))
    elif isinstance(o, list):
        for i, v in enumerate(o[:200]):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, o


def red_flags(obj):
    out = []
    for p, v in walk(obj):
        if isinstance(v, str) and v.strip().upper() in BAD_WORDS:
            out.append((p, v))
        elif isinstance(v, bool) and v is False and any(
                w in p.lower() for w in ("pass", "ok", "ship", "approved")):
            out.append((p, v))
    return out


def cmd_audit(a):
    root = Path(a.root)
    f = forge(root)
    print("=" * 64, "\nJOJO AUDIT", dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "\n" + "=" * 64)
    # gates
    print("\n[GATES] (reported only - this tool never overrides them)")
    if f.exists():
        found = 0
        for jf in sorted(f.glob("*.json")):
            try:
                data = json.loads(jf.read_text(encoding="utf-8", errors="replace"))
            except Exception:
                print(f"  ! unreadable JSON: {jf.name}")
                continue
            for p, v in red_flags(data)[:8]:
                print(f"  RED  {jf.name}:{p} = {v}")
                found += 1
        if not found:
            print("  none red in .forge/*.json")
    else:
        print(f"  {f} not found - wrong --root, or the folder was reset.")
    # outcomes
    rows, p = load_outcomes(root)
    print(f"\n[OUTCOMES] {p.name}: {len(rows)} rows")
    if not rows:
        print("  No outcomes yet. Without these there is no proof of anything.")
        return
    good = [r for r in rows if r["pct"] is not None and (r["views"] or 0) >= a.min_views]
    noisy = [r for r in rows if r["pct"] is not None and (r["views"] or 0) < a.min_views]
    print(f"  with retention: {len(good) + len(noisy)} | >= {a.min_views:.0f} views (trustworthy): {len(good)} | noisy: {len(noisy)}")
    allp = [r["pct"] for r in rows if r["pct"] is not None]
    if allp:
        print(f"  mean retention (all, noisy): {statistics.mean(allp):.1f}%  vs Shorts bar {SHORTS_BAR:.0f}%")
    if good:
        gp = [r["pct"] for r in good]
        print(f"  mean retention (trustworthy): {statistics.mean(gp):.1f}%  median {statistics.median(gp):.1f}%")
    ranked = sorted([r for r in rows if r["pct"] is not None], key=lambda r: r["pct"])
    print("\n  WORST 5:")
    for r in ranked[:5]:
        print(f"    {r['pct']:6.1f}%  {int(r['views'] or 0):>6} views  {str(r['title'])[:50]}")
    print("  BEST 5 (>100% = replays/loops - study these):")
    for r in ranked[-5:][::-1]:
        print(f"    {r['pct']:6.1f}%  {int(r['views'] or 0):>6} views  {str(r['title'])[:50]}")
    tv = sum(r["views"] or 0 for r in rows)
    ts = sum(r["subs"] or 0 for r in rows)
    print(f"\n  total views {tv:.0f}, subs {ts:.0f}" + (f" ({100*ts/tv:.1f}% sub/view)" if tv else ""))
    low = sum(1 for r in rows if (r["views"] or 0) < 100)
    print(f"  {low}/{len(rows)} videos under 100 views -> the bottleneck is DISTRIBUTION (hook/title/thumb/niche), not edit polish.")
    print("\n[VERDICT]")
    print("  Don't raise volume until trustworthy retention rises. Run: exp new ...")


# ---------------------------------- preflight -----------------------------------
def cmd_preflight(a):
    data = json.loads(Path(a.file).read_text(encoding="utf-8", errors="replace"))
    issues = []
    for p, v in walk(data):
        lp = p.lower()
        n = num(v)
        if "semantic" in lp and n is not None and n < a.semantic_min:
            issues.append(("BLOCK", f"{p}={n} (< {a.semantic_min}) B-roll does not match the words"))
        if isinstance(v, str) and "too long" in v.lower():
            issues.append(("BLOCK", f"{p}: '{v[:60]}' - voice line overruns; must be re-written, not shipped"))
        if n is not None and any(w in lp for w in ("seconds", "elapsed", "_s", "duration_s")) \
                and any(w in lp for w in ("source", "render", "sound", "merge", "voice")) and n > a.cap:
            issues.append(("WARN", f"{p}={n}s over {a.cap}s stage cap"))
    for p, v in red_flags(data)[:10]:
        issues.append(("RED", f"{p}={v}"))
    if not issues:
        print("PREFLIGHT: no known failure signs in this file.")
        return
    for lvl, msg in issues:
        print(f"{lvl:5} {msg}")
    blocks = sum(1 for l, _ in issues if l in ("BLOCK", "RED"))
    print(f"\nPREFLIGHT: {'DO NOT SHIP' if blocks else 'ship with warnings'} ({blocks} blocking).")
    sys.exit(1 if blocks else 0)


# -------------------------------- experiments -----------------------------------
def exp_path(root):
    return forge(root) / "experiments.json"


def load_exp(root):
    p = exp_path(root)
    return json.loads(p.read_text()) if p.exists() else {}


def save_exp(root, d):
    p = exp_path(root)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2, default=str))
    os.replace(tmp, p)


def cmd_exp_new(a):
    rows, _ = load_outcomes(a.root)
    base = [r["pct"] for r in rows if r["pct"] is not None and (r["views"] or 0) >= a.min_views]
    exps = load_exp(a.root)
    if a.name in exps:
        sys.exit("Experiment name exists. Pick a new name - never edit a registered one.")
    exps[a.name] = {
        "hypothesis": a.hypothesis, "started": dt.datetime.now().isoformat(timespec="seconds"),
        "window_days": a.window, "min_views": a.min_views, "metric": "avg_pct",
        "baseline": base, "baseline_n": len(base),
        "baseline_mean": round(statistics.mean(base), 2) if base else None,
    }
    save_exp(a.root, exps)
    print(f"Registered '{a.name}'. Baseline frozen: n={len(base)}, mean={exps[a.name]['baseline_mean']}%")
    if len(base) < 8:
        print("WARNING: baseline has fewer than 8 trustworthy videos - verdicts will be weak.")
    print("Ship videos WITH this change from now on, then run: exp eval --name", a.name)


def bootstrap_diff(t, b, n=5000, seed=7):
    rnd = random.Random(seed)
    ds = []
    for _ in range(n):
        ds.append(statistics.mean(rnd.choices(t, k=len(t))) - statistics.mean(rnd.choices(b, k=len(b))))
    ds.sort()
    return ds[int(0.05 * n)], ds[int(0.95 * n)]


def cmd_exp_eval(a):
    exps = load_exp(a.root)
    e = exps.get(a.name)
    if not e:
        sys.exit("No such experiment.")
    start = parse_date(e["started"])
    end = start + dt.timedelta(days=e["window_days"])
    rows, _ = load_outcomes(a.root)
    treat = [r["pct"] for r in rows if r["pct"] is not None and r["date"] and r["date"] >= start
             and (r["views"] or 0) >= e["min_views"]]
    base = e["baseline"]
    print(f"Experiment: {a.name}\n  hypothesis: {e['hypothesis']}")
    print(f"  baseline n={len(base)} mean={statistics.mean(base):.1f}% | treated n={len(treat)}" if base and treat
          else f"  baseline n={len(base)} | treated n={len(treat)}")
    expired = dt.datetime.now() > end
    if len(treat) < 5 or len(base) < 5:
        print("\nVERDICT: INSUFFICIENT DATA" + (" (window over - extend or kill it)" if expired else " (keep shipping)"))
        return
    lo, hi = bootstrap_diff(treat, base)
    diff = statistics.mean(treat) - statistics.mean(base)
    print(f"  difference {diff:+.1f} pts, 90% CI [{lo:+.1f}, {hi:+.1f}]")
    if lo > 0:
        print("\nVERDICT: KEEP - lift is real at 90% confidence.")
    elif hi < 0:
        print("\nVERDICT: REVERT - it made retention worse. Roll back (restore a backup).")
    elif expired:
        print("\nVERDICT: REVERT/NO PROOF - window ended without proven lift. By your own rule, it did not help.")
    else:
        print("\nVERDICT: CONTINUE - no proof yet, window still open.")


def cmd_exp_list(a):
    for k, e in load_exp(a.root).items():
        print(f"{k}: started {e['started']}, window {e['window_days']}d, baseline {e['baseline_mean']}% (n={e['baseline_n']}) - {e['hypothesis']}")


def main():
    ap = argparse.ArgumentParser(description="JOJO proof/audit/backup tool")
    ap.add_argument("--root", default=r"C:\Users\youssef\yt_automation")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for n in ("backup", "restore"):
        sub.add_parser(n).add_argument("--root", default=argparse.SUPPRESS)
    au = sub.add_parser("audit")
    au.add_argument("--root", default=argparse.SUPPRESS)
    au.add_argument("--min-views", type=float, default=MIN_VIEWS_DEFAULT)
    pf = sub.add_parser("preflight")
    pf.add_argument("--root", default=argparse.SUPPRESS)
    pf.add_argument("--file", required=True)
    pf.add_argument("--semantic-min", type=float, default=0.70)
    pf.add_argument("--cap", type=float, default=240)
    ex = sub.add_parser("exp")
    es = ex.add_subparsers(dest="sub", required=True)
    en = es.add_parser("new")
    en.add_argument("--root", default=argparse.SUPPRESS)
    en.add_argument("--name", required=True)
    en.add_argument("--hypothesis", required=True)
    en.add_argument("--window", type=int, default=14)
    en.add_argument("--min-views", type=float, default=MIN_VIEWS_DEFAULT)
    ee = es.add_parser("eval")
    ee.add_argument("--root", default=argparse.SUPPRESS)
    ee.add_argument("--name", required=True)
    el = es.add_parser("list")
    el.add_argument("--root", default=argparse.SUPPRESS)
    a = ap.parse_args()
    if a.cmd == "backup": cmd_backup(a)
    elif a.cmd == "restore": cmd_restore(a)
    elif a.cmd == "audit": cmd_audit(a)
    elif a.cmd == "preflight": cmd_preflight(a)
    elif a.cmd == "exp":
        {"new": cmd_exp_new, "eval": cmd_exp_eval, "list": cmd_exp_list}[a.sub](a)


if __name__ == "__main__":
    main()
