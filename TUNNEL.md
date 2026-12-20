# Tunnel — two ways to reach the portal from outside the WiFi

## Lane A (B34, default for a buyer): Away Link, no account, nothing installed
Module: `portal_link.py` · page: `/link` in the console · CLI:
`python launcher.py --away-link on [hours]` / `off` / `status`.

The client is the `ssh` your OS already ships (Windows:
`C:\Windows\System32\OpenSSH\ssh.exe` — chosen over Git's copy deliberately),
against the free anonymous relay:

```
ssh -T nokey@localhost.run -R 80:127.0.0.1:8787
```

- No signup, no key, no subscription, no admin. The relay answers with a
  random `https://<name>.lhr.life` (sometimes `*.localhost.run`) on stdout;
  one regex latches it for the life of that connection.
- A supervisor thread keeps it honest: 30 s tick, rebuild on a dead child,
  120 s deadman if the URL never arrives, backoff 5 s x1.6 capped at 30 s,
  reset after 120 s healthy, a late tick means the laptop slept so redial,
  and a 120 s silence in the status file is reported as "rebuilding", not
  "live".
- Temporary by default: 6 h (owner-extendable to 24), then it closes itself.
- Refuses to start while the portal is in OPEN mode or has no password.
- The URL goes only to `output/.forge/portal_link.json`. Never a log, never
  a password, never a token.
- Disclosure the buyer must read: the relay terminates TLS and can see the
  page and the typed password — see `docs/PRIVACY.html`, "The Away Link".
- Verified by `test_portal_link.py` (offline, faked ssh, scratch state).

## Lane B (Phase 1, needs a Cloudflare account): cloudflared

Binary: `tools\cloudflared.exe`
Version: `cloudflared version 2026.10.0 (built 2026-10-05T08:39 UTC)`
Recorded: 2026-10-07 (latest stable at build).

## Owner setup (2 clicks + login, needs admin once)
1. `cloudflared login` (browser: Cloudflare login — YOUR click).
2. `cloudflared tunnel create jojo-portal`.
3. Route your tools domain hostname to the tunnel (dashboard).
4. Install non-admin service: `cloudflared service install` (admin
   shell once) — auto-start at logon, survives reboot.

## Kill switch
- Stop the tunnel: `taskkill /IM cloudflared.exe /F`.
- Portal keeps serving LAN (`http://localhost:8787`) regardless —
  break-glass LAN URL never depends on the tunnel.
- Token-gated: tunnel exposes only the portal port; auth stays on
  (Basic + SITE_SESSION + drop HMAC).

## Proof checklist (post-setup)
- [ ] status: `cloudflared tunnel info`
- [ ] egress IP != home IP (phone on mobile data reaches portal)
- [ ] reboot survival (service restarts, portal reachable)
- [ ] break-glass: LAN URL works with tunnel killed
