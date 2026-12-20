import py_compile, shutil, os, sys, subprocess

P = "app.py"
BAK = "app.py.bak_before_patch2"
src = open(P, encoding="utf-8").read()
EDITS = []

def edit(name, old, new):
    EDITS.append((name, old, new))

edit("A2 channel build guard", '''    def _build_channel(self, f):
        # Scoreboard: DONE / UPLOADED / QUEUED / B-ROLL, refreshed live.
''', '''    def _build_channel(self, f):
        if getattr(self, "_channel_built", False):
            return  # never build this page twice into the same frame
        self._channel_built = True
        # Scoreboard: DONE / UPLOADED / QUEUED / B-ROLL, refreshed live.
''')

edit("A3 all-time files", '''            finals = [p for p in OUTPUT_DIR.glob("*_final.mp4")
                      if p.stat().st_mtime >= sess]
            clips = [p for p in (BASE_DIR / "assets" / "videos").glob("*.mp4")
                     if p.stat().st_mtime >= sess]
''', '''            finals = list(OUTPUT_DIR.glob("*_final.mp4"))
            clips = list((BASE_DIR / "assets" / "videos").glob("*.mp4"))
''')

edit("A3 all-time uploads", '''                        if ts >= sess:
                            sess_up += 1
''', '''                        sess_up += 1
''')

edit("A3 label", 'text="this launch \u2014 resets on restart",', 'text="all time",')

edit("A6 scrollable pages", '''        for name in ("Make", "Ideas", "Channel", "Grow", "Crew"):
            pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=4, pady=2)
            self._pages[name] = pg
''', '''        for name in ("Make", "Ideas", "Channel", "Grow", "Crew"):
            pg = None
            if name in ("Make", "Channel"):
                try:
                    pg = ctk.CTkScrollableFrame(
                        main, fg_color="#141417",
                        scrollbar_fg_color="#141417",
                        scrollbar_button_color="#34343A",
                        scrollbar_button_hover_color="#4A4A52")
                except Exception:  # noqa: BLE001
                    pg = None
            if pg is None:
                pg = ctk.CTkFrame(main, fg_color="transparent")
            pg.pack(fill="both", expand=True, padx=4, pady=2)
            self._pages[name] = pg
''')

edit("A6 min size", '        self.minsize(960, 640)\n', '        self.minsize(1100, 700)\n')

edit("shortcut Ctrl+A", '''        self.bind("<Control-a>", lambda e: self._show_page("Autopilot"))  # Ctrl+A = Autopilot
        self.bind("<Command-a>", lambda e: self._show_page("Autopilot"))  # Cmd+A = Autopilot (Mac)
''', '')

edit("shortcut Ctrl+G", '''            self.bind_all("<Control-g>", lambda _e: self.run_pipeline())
''', '')

edit("A8 poll method", '''    def _build_create(self, f):
''', '''    def _update_run_state(self):
        """Generate is gray until Topic has text (checked 4 times a second)."""
        try:
            busy = bool(self.worker and self.worker.is_alive())
            if not busy:
                ok = bool(self.topic.get().strip())
                want = "normal" if ok else "disabled"
                if str(self.btn_run.cget("state")) != want:
                    self._set_btn(self.btn_run, ok)
                hint = "" if ok else "Add a topic to continue"
                if self._run_hint.cget("text") != hint:
                    self._run_hint.configure(text=hint)
        except Exception:  # noqa: BLE001
            pass
        try:
            self.after(250, self._update_run_state)
        except Exception:  # noqa: BLE001
            pass

    def _build_create(self, f):
''')

edit("A8 hint label", '''        self.btn_run.pack(fill="x", padx=10, pady=(12, 6))
''', '''        self.btn_run.pack(fill="x", padx=10, pady=(12, 6))
        self._run_hint = ctk.CTkLabel(f, text="", height=18,
                                      font=ctk.CTkFont(size=12),
                                      text_color="#9A9AA6")
        self._run_hint.pack(fill="x", padx=10, pady=(0, 2))
        self.after(300, self._update_run_state)
''')

new_src = src
for name, old, new in EDITS:
    n = new_src.count(old)
    if n != 1:
        print("ABORT: edit '%s' matched %d times (need exactly 1). NOTHING was changed." % (name, n))
        raise SystemExit(1)
    new_src = new_src.replace(old, new)

shutil.copy(P, BAK)
open(P, "w", encoding="utf-8").write(new_src)
try:
    py_compile.compile(P, doraise=True)
except Exception as e:
    shutil.copy(BAK, P)
    print("COMPILE FAILED, original restored:", e)
    raise SystemExit(1)

print("Edits applied. Starting the app for a 15 second test, do not click anything...")
p = subprocess.Popen([sys.executable, P], stdout=subprocess.PIPE,
                     stderr=subprocess.PIPE, text=True,
                     encoding="utf-8", errors="replace")
try:
    out, err = p.communicate(timeout=15)
    crashed = True
except subprocess.TimeoutExpired:
    p.kill()
    out, err = p.communicate()
    crashed = False

log = "STDOUT:\n%s\nSTDERR:\n%s" % (out, err)
open("run_error.txt", "w", encoding="utf-8").write(log)
if crashed:
    shutil.copy(P, "app.py.patched_failed")
    shutil.copy(BAK, P)
    print("APP CRASHED ON START. Original restored.")
    print(log[-3000:])
else:
    print("PATCH OK: %d edits applied. App ran 15 seconds without crashing." % len(EDITS))
    print("STDERR TAIL:", err[-1500:] if err else "(empty)")