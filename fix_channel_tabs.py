with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the entire _build_channel method with tabbed version
old_channel = '''    def _build_channel(self, f):
        # Scoreboard: DONE / UPLOADED / QUEUED / B-ROLL, refreshed live.
        dash = ctk.CTkFrame(f, fg_color="#1E1E22", corner_radius=12,
                            border_width=1, border_color="#34343A")
        dash.pack(fill="x", padx=10, pady=8)
        self.dash_tiles = {}
        trow = ctk.CTkFrame(dash, fg_color="transparent")
        trow.pack(fill="x", padx=12, pady=10)
        for key, label, color in (("done", "DONE", "#0A84FF"),
                                  ("uploaded", "UPLOADED", "#34C759"),
                                  ("queued", "QUEUED", "#FF9F0A"),
                                  ("clips", "B-ROLL", "#5E5CE6")):
            cell = ctk.CTkFrame(trow, fg_color="#26262B", corner_radius=10,
                                border_width=1, border_color="#34343A")
            cell.pack(side="left", fill="x", expand=True, padx=4)
            val = ctk.CTkLabel(cell, text="", font=ctk.CTkFont(size=22, weight="bold"),
                               text_color=color)
            val.pack(pady=(6, 0))
            ctk.CTkLabel(cell, text=label, font=ctk.CTkFont(size=10),
                         text_color="#9A9AA6").pack(pady=(0, 6))
            self.dash_tiles[key] = val
        # v9: session semantics labeled  this exact confusion (49 lifetime
        # vs 0 session) cost a support round. Counts reset every launch.
        # v13: left-aligned with the tiles (was floating centered).
        ctk.CTkLabel(dash, text="this launch  resets on restart",
                     font=ctk.CTkFont(size=10),
                     text_color="#9A9AA0").pack(anchor="w", padx=14, pady=(0, 8))
        self._refresh_dashboard()
        ctk.CTkLabel(f, text=" Connections  link once, post forever",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=10, pady=(4, 0))
        yt = ctk.CTkFrame(f, fg_color="transparent")
        yt.pack(fill="x", padx=10, pady=8)
        ctk.CTkButton(yt, text=" Connect YouTube",
                      command=self.connect_youtube).pack(side="left", padx=(0, 8))
        ctk.CTkButton(yt, text=" Credentials", fg_color="#26262B",
                      border_width=1, border_color="#34343A",
                      text_color="#F2F2F5", text_color_disabled="#8A8A93",
                      command=self.import_credentials).pack(side="left", padx=(0, 8))
        # v19: Retention double-click forked quota-burning fetches 
        # same disease as the scout pair. Ref + in-flight guard.
        self.btn_retention = ctk.CTkButton(yt, text=" Retention",
                      command=self.show_retention)
        self.btn_retention.pack(side="left")
        self._retention_busy = False
        # v22: double-click layered two talking audios over each other.
        # Ref + in-flight guard, same family as scout/retention/reels.
        self.btn_preview_voice = ctk.CTkButton(yt, text=" Preview Voice", fg_color="#26262B",
                      border_width=1, border_color="#34343A",
                      text_color="#F2F2F5", text_color_disabled="#8A8A93",
                      command=self.preview_voice)
        self.btn_preview_voice.pack(side="left", padx=(8, 0))
        self._preview_busy = False
        ctk.CTkLabel(f, text="Instagram Reels (optional)",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10)
        rg = ctk.CTkFrame(f, fg_color="transparent")
        rg.pack(fill="x", padx=10, pady=2)
        rg.columnconfigure(1, weight=1)
        ctk.CTkLabel(rg, text="IG User ID").grid(row=0, column=0, sticky="w")
        self.ig_user = ctk.CTkEntry(rg, width=160)
        self.ig_user.grid(row=0, column=1, sticky="w", padx=8)
        ctk.CTkLabel(rg, text="Token").grid(row=0, column=2, sticky="w")
        self.ig_token = ctk.CTkEntry(rg, show="")
        self.ig_token.grid(row=0, column=3, sticky="ew", padx=8)
        # v13: one primary per row  Post is the action, Save/Auto-Link
        # are white-outline secondary (was 3 identical blues, no hierarchy).
        ctk.CTkButton(rg, text="Save", width=70, fg_color="#26262B",
                       border_width=1, border_color="#34343A",
                       text_color="#F2F2F5",
                       text_color_disabled="#8A8A93",
                       command=self.save_reels_creds).grid(row=0, column=4)
        ctk.CTkButton(rg, text=" Auto-Link", width=90, fg_color="#26262B",
                       border_width=1, border_color="#34343A",
                       text_color="#F2F2F5",
                       text_color_disabled="#8A8A93",
                       command=self.autofill_reels_link).grid(row=0, column=5, padx=(8, 0))
        # v21: double-clicking Post forked duplicate publishes (Meta
        # charges no money but the feed gets twins). Ref + in-flight guard.
        self.btn_post_reel = ctk.CTkButton(rg, text=" Post Last Reel",
                       command=self.post_reels)
        self.btn_post_reel.grid(row=0, column=6, padx=(8, 0))
        self._reels_busy = False
        self.reels_url = ctk.CTkEntry(
            rg, placeholder_text=" Auto-Link fills this, or paste a public direct .mp4 link")
        self.reels_url.grid(row=1, column=0, columnspan=6, sticky="ew", pady=6)
        self._load_reels_creds()
        ctk.CTkLabel(f, text=" Post  publish or schedule",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=10, pady=(6, 0))
        ctk.CTkLabel(f, text="Manual upload  drag an .mp4 here or Browse",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10)
        drow = ctk.CTkFrame(f, fg_color="transparent")
        drow.pack(fill="x", padx=10, pady=(0, 4))
        self.drop_label = ctk.CTkLabel(drow, text="  Drop video file here",
                                       width=280, height=44,
                                       fg_color="#26262B", corner_radius=8)
        self.drop_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(drow, text=" Browse", width=100,
                      command=self.browse_upload).pack(side="left", padx=(0, 8))
        self.btn_manual_upload = ctk.CTkButton(drow, text="  Upload This File",
                                               text_color_disabled="#8A8A93",
                                               width=160, state="disabled",
                                               command=self.manual_upload)
        self.btn_manual_upload.pack(side="left")
        self.manual_path = ""
        self._set_btn(self.btn_manual_upload, False)
        self._hook_dropfiles()
        ctk.CTkLabel(f, text=" Library  your finished videos",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=10, pady=(6, 0))
        ctk.CTkLabel(f, text="Finished videos (double-click to play)",
                     font=ctk.CTkFont(weight="bold")).pack(anchor="w", padx=10)
        # Thumbnail strip: latest covers, click to play. Pure decoration 
        # the Listbox below stays the source of truth (never removed).
        # v13: 160x90 + title (was 120x68 postage stamps with cut-off text).
        self.thumb_strip = ctk.CTkScrollableFrame(
            f, fg_color="transparent", orientation="horizontal", height=128)
        self.thumb_strip.pack(fill="x", padx=10, pady=(0, 4))
        self._thumb_imgs = []
        hrow = ctk.CTkFrame(f, fg_color="transparent")
        hrow.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        self.history = tk.Listbox(hrow, height=4, font=("Segoe UI", 11),
                                  bg="#26262B", fg="#F2F2F5", relief="flat",
                                  highlightthickness=0,
                                  selectbackground="#0A84FF",
                                  selectforeground="white")
        self.history.pack(side="left", fill="both", expand=True)
        self.history.bind("<Double-Button-1>", lambda _e: self.play_selected())
        side = ctk.CTkFrame(hrow, fg_color="transparent")
        side.pack(side="left", padx=(8, 0))
        ctk.CTkButton(side, text="", width=40,
                      command=self.refresh_history).pack(pady=2)
        ctk.CTkButton(side, text=" Folder", width=80,
                      command=self.open_output).pack(pady=2)
        ctk.CTkButton(side, text=" Health", width=80,
                      command=self.health_check).pack(pady=2)
        # Lazy build fills on first visit (boot no longer pre-fills).
        try:
            self.refresh_history()
        except Exception:  # noqa: BLE001
            pass'''

new_channel = '''    def _build_channel(self, f):
        """Channel page with tabs: Connect, Upload, Library, Analytics."""
        # Tab view
        self.channel_tabs = ctk.CTkTabview(f, fg_color="transparent")
        self.channel_tabs.pack(fill="both", expand=True, padx=4, pady=4)
        
        # Tab 1: Connect
        tab_connect = self.channel_tabs.add("Connect")
        self._build_channel_connect(tab_connect)
        
        # Tab 2: Upload
        tab_upload = self.channel_tabs.add("Upload")
        self._build_channel_upload(tab_upload)
        
        # Tab 3: Library
        tab_library = self.channel_tabs.add("Library")
        self._build_channel_library(tab_library)
        
        # Tab 4: Analytics
        tab_analytics = self.channel_tabs.add("Analytics")
        self._build_channel_analytics(tab_analytics)

    def _build_channel_connect(self, f):
        """Connect tab: YouTube + Instagram connections."""
        # YouTube section
        yt_card = ctk.CTkFrame(f, fg_color="#1E1E22", corner_radius=12,
                                border_width=1, border_color="#34343A")
        yt_card.pack(fill="x", padx=10, pady=8)
        ctk.CTkLabel(yt_card, text=" YouTube",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=12, pady=(8, 0))
        
        yt_row = ctk.CTkFrame(yt_card, fg_color="transparent")
        yt_row.pack(fill="x", padx=12, pady=(0, 8))
        self.btn_connect_yt = ctk.CTkButton(yt_row, text=" Connect YouTube",
                      command=self.connect_youtube)
        self.btn_connect_yt.pack(side="left", padx=(0, 8))
        ctk.CTkButton(yt_row, text=" Credentials", fg_color="#26262B",
                      border_width=1, border_color="#34343A",
                      text_color="#F2F2F5", text_color_disabled="#8A8A93",
                      command=self.import_credentials).pack(side="left", padx=(0, 8))
        self.btn_retention = ctk.CTkButton(yt_row, text=" Retention",
                      command=self.show_retention)
        self.btn_retention.pack(side="left", padx=(0, 8))
        self._retention_busy = False
        
        self.btn_preview_voice = ctk.CTkButton(yt_row, text=" Preview Voice", fg_color=JOJO_ACCENT,
                      border_width=1, border_color=JOJO_ACCENT,
                      text_color="white", text_color_disabled="#8A8A93",
                      command=self.preview_voice)
        self.btn_preview_voice.pack(side="left", padx=(8, 0))
        self._preview_busy = False
        
        # Instagram Reels section
        ig_card = ctk.CTkFrame(f, fg_color="#1E1E22", corner_radius=12,
                                border_width=1, border_color="#34343A")
        ig_card.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(ig_card, text=" Instagram Reels (optional)",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#FF375F").pack(anchor="w", padx=12, pady=(8, 0))
        
        rg = ctk.CTkFrame(ig_card, fg_color="transparent")
        rg.pack(fill="x", padx=12, pady=(0, 8))
        rg.columnconfigure(1, weight=1)
        
        # Row 1: User ID + Token
        ctk.CTkLabel(rg, text="IG User ID").grid(row=0, column=0, sticky="w", pady=4)
        self.ig_user = ctk.CTkEntry(rg, width=160)
        self.ig_user.grid(row=0, column=1, sticky="w", padx=8, pady=4)
        ctk.CTkLabel(rg, text="Token").grid(row=0, column=2, sticky="w", pady=4)
        self.ig_token = ctk.CTkEntry(rg, show="")
        self.ig_token.grid(row=0, column=3, sticky="ew", padx=8, pady=4)
        
        # Row 2: Actions
        ctk.CTkButton(rg, text="Save", width=70, fg_color="#26262B",
                       border_width=1, border_color="#34343A",
                       text_color="#F2F2F5",
                       text_color_disabled="#8A8A93",
                       command=self.save_reels_creds).grid(row=1, column=0, columnspan=2, pady=4)
        ctk.CTkButton(rg, text=" Auto-Link", width=90, fg_color="#26262B",
                       border_width=1, border_color="#34343A",
                       text_color="#F2F2F5",
                       text_color_disabled="#8A8A93",
                       command=self.autofill_reels_link).grid(row=1, column=2, columnspan=2, padx=(8, 0), pady=4)
        self.btn_post_reel = ctk.CTkButton(rg, text=" Post Last Reel",
                       command=self.post_reels)
        self.btn_post_reel.grid(row=1, column=4, columnspan=2, padx=(8, 0), pady=4)
        self._reels_busy = False
        
        # Row 3: Reels URL
        self.reels_url = ctk.CTkEntry(
            rg, placeholder_text=" Auto-Link fills this, or paste a public direct .mp4 link")
        self.reels_url.grid(row=2, column=0, columnspan=6, sticky="ew", pady=(4, 8))
        self._load_reels_creds()

    def _build_channel_upload(self, f):
        """Upload tab: Manual video upload."""
        ctk.CTkLabel(f, text=" Manual Upload",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=10, pady=(8, 0))
        ctk.CTkLabel(f, text="Drag an .mp4 here or click Browse",
                     font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=10, pady=(0, 4))
        
        drow = ctk.CTkFrame(f, fg_color="transparent")
        drow.pack(fill="x", padx=10, pady=(0, 4))
        self.drop_label = ctk.CTkLabel(drow, text="  Drop video file here",
                                       width=280, height=44,
                                       fg_color="#26262B", corner_radius=8)
        self.drop_label.pack(side="left", padx=(0, 8))
        ctk.CTkButton(drow, text=" Browse", width=100,
                      command=self.browse_upload).pack(side="left", padx=(0, 8))
        self.btn_manual_upload = ctk.CTkButton(drow, text="  Upload This File",
                                               fg_color=JOJO_ACCENT, text_color="white",
                                               text_color_disabled="#8A8A93",
                                               width=160, state="disabled",
                                               command=self.manual_upload)
        self.btn_manual_upload.pack(side="left")
        self.manual_path = ""
        self._set_btn(self.btn_manual_upload, False)
        self._hook_dropfiles()

    def _build_channel_library(self, f):
        """Library tab: Finished videos with thumbnails."""
        ctk.CTkLabel(f, text=" Your Finished Videos",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=10, pady=(8, 0))
        ctk.CTkLabel(f, text="Double-click to play  |  Drag to reorder (coming soon)",
                     font=ctk.CTkFont(size=11),
                     text_color="#9A9AA6").pack(anchor="w", padx=10, pady=(0, 4))
        
        # Thumbnail strip
        self.thumb_strip = ctk.CTkScrollableFrame(
            f, fg_color="transparent", orientation="horizontal", height=140)
        self.thumb_strip.pack(fill="x", padx=10, pady=(0, 4))
        self._thumb_imgs = []
        
        # Video list (replacing Listbox with CTkScrollableFrame for consistency)
        self.library_frame = ctk.CTkScrollableFrame(f, fg_color="transparent")
        self.library_frame.pack(fill="both", expand=True, padx=10, pady=(0, 6))
        
        # Toolbar
        toolbar = ctk.CTkFrame(f, fg_color="transparent")
        toolbar.pack(fill="x", padx=10, pady=(0, 6))
        ctk.CTkButton(toolbar, text=" Refresh", width=100,
                      command=self.refresh_history).pack(side="left", padx=(0, 8))
        ctk.CTkButton(toolbar, text=" Open Folder", width=100,
                      command=self.open_output).pack(side="left", padx=(0, 8))
        ctk.CTkButton(toolbar, text=" Health Check", width=100,
                      command=self.health_check).pack(side="left")
        
        # Initial load
        try:
            self.refresh_history()
        except Exception:  # noqa: BLE001
            pass

    def _build_channel_analytics(self, f):
        """Analytics tab: Dashboard + Retention."""
        # Dashboard scoreboard
        dash = ctk.CTkFrame(f, fg_color="#1E1E22", corner_radius=12,
                            border_width=1, border_color="#34343A")
        dash.pack(fill="x", padx=10, pady=8)
        self.dash_tiles = {}
        trow = ctk.CTkFrame(dash, fg_color="transparent")
        trow.pack(fill="x", padx=12, pady=10)
        for key, label, color in (("done", "DONE", "#0A84FF"),
                                  ("uploaded", "UPLOADED", "#34C759"),
                                  ("queued", "QUEUED", "#FF9F0A"),
                                  ("clips", "B-ROLL", "#5E5CE6")):
            cell = ctk.CTkFrame(trow, fg_color="#26262B", corner_radius=10,
                                border_width=1, border_color="#34343A")
            cell.pack(side="left", fill="x", expand=True, padx=4)
            val = ctk.CTkLabel(cell, text="", font=ctk.CTkFont(size=22, weight="bold"),
                               text_color=color)
            val.pack(pady=(6, 0))
            ctk.CTkLabel(cell, text=label, font=ctk.CTkFont(size=10),
                         text_color="#9A9AA6").pack(pady=(0, 6))
            self.dash_tiles[key] = val
        ctk.CTkLabel(dash, text="this launch  resets on restart",
                     font=ctk.CTkFont(size=10),
                     text_color="#9A9AA6").pack(anchor="w", padx=14, pady=(0, 8))
        self._refresh_dashboard()
        
        # Retention section
        ret_card = ctk.CTkFrame(f, fg_color="#1E1E22", corner_radius=12,
                                border_width=1, border_color="#34343A")
        ret_card.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(ret_card, text=" Retention Analysis",
                     font=ctk.CTkFont(size=13, weight="bold"),
                     text_color="#0A84FF").pack(anchor="w", padx=12, pady=(8, 0))
        ret_row = ctk.CTkFrame(ret_card, fg_color="transparent")
        ret_row.pack(fill="x", padx=12, pady=(0, 8))
        ctk.CTkButton(ret_row, text=" Fetch Retention Data",
                      command=self.show_retention).pack(side="left")
        self._retention_busy = False
        
        # Retention bars container
        self.retention_bars = ctk.CTkFrame(ret_card, fg_color="transparent")
        self.retention_bars.pack(fill="x", padx=12, pady=(0, 12))
        ctk.CTkLabel(self.retention_bars, text="Run \"Fetch Retention Data\" to see retention bars",
                     font=ctk.CTkFont(size=11), text_color="#9A9AA6").pack(pady=20)'''

content = content.replace(old_channel, new_channel)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Refactored Channel page into tabs')