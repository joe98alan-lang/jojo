import py_compile, shutil, os, sys, subprocess, traceback, datetime, json, re

P = "app.py"
BAK = "app.py.bak_mockups_v4_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# Find where the v2 page builders were inserted (before the last module-level function)
insert_pos = src.rfind("    def ")
if insert_pos != -1:
    next_func = src.find("\n", insert_pos + 1)
    while next_func != -1 and next_func < len(src) - 1:
        if src[next_func + 1] != " " and src[next_func + 1] != "\t":
            break
        next_func = src.find("\n", next_func + 1)
    if next_func != -1:
        insert_pos = next_func
    else:
        insert_pos = len(src)

# Find where the _build_create_v2 ends and insert the rest after it
create_end = src.find("    def _build_", src.find("_build_create_v2") + 1)
if create_end == -1:
    create_end = src.find("\n\n", src.find("_build_create_v2") + 1000)
    if create_end == -1:
        create_end = len(src)

print(f"Insert position: {create_end}")

# Remaining v2 page builders
remaining_v2 = '''

    def _build_ideas_v2(self, f):
        """Topics page v2 - mockups spec."""
        jlabel(f, "Topics", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Find what viewers are searching for, keep the best, create.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Top bar
        topbar = ctk.CTkFrame(f, fg_color="transparent")
        topbar.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jbtn(topbar, "Add manually", "secondary", lambda: self._toast("Coming soon", "info")).pack(side="left", padx=(0, 8))
        jbtn(topbar, "Clear all", "danger", lambda: self._confirm_clear_batch()).pack(side="left", padx=(0, 8))

        # Filter row
        filter_row = ctk.CTkFrame(f, fg_color="transparent")
        filter_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        self.niche = jmenu(filter_row, NICHES, variable=tk.StringVar(value="Finance"))
        self.niche.pack(side="left", padx=(0, 8))
        self.region = jmenu(filter_row, ["US", "Global", "UK", "DE", "FR"], variable=tk.StringVar(value="US"))
        self.region.pack(side="left", padx=(0, 8))
        self.lang = jmenu(filter_row, ["en", "ar", "es", "hi"], variable=tk.StringVar(value="en"))
        self.lang.pack(side="left", padx=(0, 8))
        self.results_count = jmenu(filter_row, ["10", "20", "30"], variable=tk.StringVar(value="20"))
        self.results_count.pack(side="left", padx=(0, 8))
        jbtn(filter_row, "Find topics", "primary", self.scout_topics).pack(side="left", padx=(8, 8))
        jbtn(filter_row, "From Instagram", "secondary", self.scout_ig_topics).pack(side="left")

        # Table
        self._topic_cards_frame = ctk.CTkScrollableFrame(f, fg_color="transparent")
        self._topic_cards_frame.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, 12))

        # Bottom bar
        bottombar = ctk.CTkFrame(f, fg_color=BG_CARD, border_width=1, border_color=ACCENT, corner_radius=RADIUS)
        bottombar.pack(fill="x", padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        self.topics_selected_var = tk.StringVar(value="0 selected")
        jlabel(bottombar, "", "body", textvariable=self.topics_selected_var).pack(side="left", padx=16, pady=12)
        jbtn(bottombar, "Preview script", "secondary", self.preview_script).pack(side="right", padx=8)
        jbtn(bottombar, "Add to queue", "secondary", self._add_to_batch).pack(side="right", padx=8)
        jbtn(bottombar, "Create now", "primary", self._create_from_batch).pack(side="right", padx=8)

        # AI writer label
        ai_row = ctk.CTkFrame(f, fg_color="transparent")
        ai_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jlabel(ai_row, "AI script writer (Gemini key):", "muted").pack(side="left")
        self.ai_key = jentry(ai_row, placeholder="Paste key")
        self.ai_key.pack(side="left", fill="x", expand=True, padx=8)
        jbtn(ai_row, "Test key", "secondary", self._test_ai_key).pack(side="left", padx=8)

        self._ensure_page("Ideas")
        self._load_ai_key()

    def _build_channel_v2(self, f):
        """Library page v2 - mockups spec."""
        jlabel(f, "Library", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "All your videos in one place.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Top bar with Import button
        topbar = ctk.CTkFrame(f, fg_color="transparent")
        topbar.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jbtn(topbar, "Import video", "secondary", self.browse_upload).pack(side="right")

        # Stat cards
        stats_row = ctk.CTkFrame(f, fg_color="transparent")
        stats_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 16))
        self.stat_cards = {}
        for label, key in [("Ready", "ready"), ("Published", "published"), ("Queued", "queued"), ("Failed", "failed")]:
            card = jcard(stats_row)
            card.pack(side="left", fill="x", expand=True, padx=4)
            val = jlabel(card, "0", "big")
            val.pack(pady=(12, 2))
            jlabel(card, label, "muted").pack(pady=(0, 8))
            self.stat_cards[key] = val
        self._update_stat_cards()

        # Video table
        table_card = jcard(f)
        table_card.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, 16))
        jlabel(table_card, "Videos", "h3").pack(anchor="w", padx=16, pady=(12, 8))

        self.library_table = ctk.CTkScrollableFrame(table_card, fg_color="transparent", height=400)
        self.library_table.pack(fill="both", expand=True, padx=16, pady=(0, 12))

        # Publish panel
        pub_card = jcard(f)
        pub_card.pack(fill="x", padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        jlabel(pub_card, "Publish video", "h3").pack(anchor="w", padx=16, pady=(12, 8))

        pub_grid = ctk.CTkFrame(pub_card, fg_color="transparent")
        pub_grid.pack(fill="x", padx=16, pady=(0, 16))
        pub_grid.grid_columnconfigure(1, weight=1)

        jlabel(pub_grid, "Title", "muted").grid(row=0, column=0, sticky="w", pady=4)
        self.pub_title = jentry(pub_grid, placeholder="Video title")
        self.pub_title.grid(row=0, column=1, sticky="ew", padx=8)

        jlabel(pub_grid, "Description", "muted").grid(row=1, column=0, sticky="w", pady=4)
        self.pub_desc = ctk.CTkTextbox(pub_grid, height=60)
        self.pub_desc.grid(row=1, column=1, sticky="ew", padx=8)

        jlabel(pub_grid, "Privacy", "muted").grid(row=2, column=0, sticky="w", pady=4)
        self.pub_privacy = jmenu(pub_grid, ["Private", "Unlisted", "Public"])
        self.pub_privacy.grid(row=2, column=1, sticky="ew", padx=8)

        jlabel(pub_grid, "Date", "muted").grid(row=3, column=0, sticky="w", pady=4)
        self.pub_date = jentry(pub_grid, placeholder="YYYY-MM-DD")
        self.pub_date.grid(row=3, column=1, sticky="ew", padx=8)

        jlabel(pub_grid, "Time", "muted").grid(row=4, column=0, sticky="w", pady=4)
        self.pub_time = jentry(pub_grid, placeholder="HH:MM")
        self.pub_time.grid(row=4, column=1, sticky="ew", padx=8)

        self.pub_yt = tk.BooleanVar(value=True)
        jcheckbox(pub_grid, "YouTube", self.pub_yt).grid(row=5, column=0, columnspan=2, sticky="w", pady=4)
        self.pub_ig = tk.BooleanVar(value=False)
        jcheckbox(pub_grid, "Instagram Reels", self.pub_ig).grid(row=6, column=0, columnspan=2, sticky="w", pady=4)

        btn_row = ctk.CTkFrame(pub_card, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(8, 16))
        jbtn(btn_row, "Schedule", "primary", self._schedule_publish).pack(side="left", padx=(0, 8))
        jbtn(btn_row, "Publish now", "secondary", self._publish_now).pack(side="left")

        # Load videos in background
        self.after(100, self._load_library_videos)

    def _build_growth_v2(self, f):
        """Growth page v2 - mockups spec."""
        jlabel(f, "Growth", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "See what is trending and repeat what already works on your channel.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Rising topics card
        rising_card = jcard(f)
        rising_card.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        rh = ctk.CTkFrame(rising_card, fg_color="transparent")
        rh.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(rh, "Rising topics", "h3").pack(side="left")
        jbtn(rh, "Find rising topics", "primary", self.growth_rising).pack(side="right")

        self.rising_topics_frame = ctk.CTkScrollableFrame(rising_card, fg_color="transparent", height=200)
        self.rising_topics_frame.pack(fill="x", padx=16, pady=(0, 12))

        # My winners card
        winners_card = jcard(f)
        winners_card.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        wh = ctk.CTkFrame(winners_card, fg_color="transparent")
        wh.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(wh, "My winners", "h3").pack(side="left")
        jbtn(wh, "Load my top videos", "secondary", self.growth_clones).pack(side="right")
        jlabel(wh, "Average viewer retention", "muted").pack(side="left", padx=(16, 0))

        self.winners_frame = ctk.CTkScrollableFrame(winners_card, fg_color="transparent", height=200)
        self.winners_frame.pack(fill="x", padx=16, pady=(0, 12))
        jlabel(self.winners_frame, "Your top videos will appear here as bars once you load them.", "muted").pack(pady=20)

        # Bottom bar
        bottombar = ctk.CTkFrame(f, fg_color=BG_CARD, border_width=1, border_color=ACCENT, corner_radius=RADIUS)
        bottombar.pack(fill="x", padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        self.growth_selected_var = tk.StringVar(value="0 topics selected")
        jlabel(bottombar, "", "body", textvariable=self.growth_selected_var).pack(side="left", padx=16, pady=12)
        jbtn(bottombar, "Send to Topics", "primary", self.growth_to_batch).pack(side="right", padx=8)

    def _build_crew_v2(self, f):
        """Autopilot page v2 - mockups spec."""
        jlabel(f, "Autopilot", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Let JOJO make your daily videos while you do something else.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # On/Off badge
        header = ctk.CTkFrame(f, fg_color="transparent")
        header.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jlabel(header, "Autopilot", "title").pack(side="left")
        self.autopilot_enabled = tk.BooleanVar(value=False)
        self.autopilot_badge = jbadge(header, "Off", "err")
        self.autopilot_badge.pack(side="right")
        def _toggle_autopilot():
            self.autopilot_enabled.set(not self.autopilot_enabled.get())
            self.autopilot_badge.configure(text="On" if self.autopilot_enabled.get() else "Off",
                                          kind="ok" if self.autopilot_enabled.get() else "err")
        jbtn(header, "Toggle", "secondary", _toggle_autopilot).pack(side="right", padx=8)

        # Schedule card
        sched_card = jcard(f)
        sched_card.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jlabel(sched_card, "Schedule", "h3").pack(anchor="w", padx=16, pady=(12, 8))

        grid = ctk.CTkFrame(sched_card, fg_color="transparent")
        grid.pack(fill="x", padx=16, pady=(0, 12))
        grid.grid_columnconfigure(1, weight=1)
        jlabel(grid, "Days", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.auto_days = jmenu(grid, ["Every day", "Weekdays"], variable=tk.StringVar(value="Every day"))
        self.auto_days.grid(row=0, column=1, sticky="ew", padx=8, pady=4)
        jlabel(grid, "Start time", "muted").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.auto_time = jentry(grid, placeholder="09:00", variable=tk.StringVar(value="09:00"))
        self.auto_time.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        jlabel(grid, "Timezone", "muted").grid(row=2, column=0, sticky="w", padx=(0, 8), pady=4)
        self.auto_tz = jmenu(grid, ["UTC", "EST", "PST", "CET"], variable=tk.StringVar(value="UTC"))
        self.auto_tz.grid(row=2, column=1, sticky="ew", padx=8, pady=4)
        jlabel(grid, "Videos per day", "muted").grid(row=3, column=0, sticky="w", padx=(0, 8), pady=4)
        self.auto_vpd = jmenu(grid, ["1", "2", "3", "4"], variable=tk.StringVar(value="2"))
        self.auto_vpd.grid(row=3, column=1, sticky="ew", padx=8, pady=4)

        # Mode selection
        mode_card = jcard(f)
        mode_card.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jlabel(mode_card, "Mode", "h3").pack(anchor="w", padx=16, pady=(12, 8))

        self.autopilot_mode = tk.StringVar(value="review")
        mode_review = jcard(mode_card, accent=True)
        mode_review.pack(fill="x", padx=16, pady=(0, 8))
        mode_review.bind("<Button-1>", lambda e: self.autopilot_mode.set("review"))
        jlabel(mode_review, "Review first", "h3").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(mode_review, "Videos wait in Library until you approve.", "muted").pack(anchor="w", padx=16, pady=(0, 12))
        mode_review.configure(border_color=ACCENT, border_width=2)

        mode_auto = jcard(mode_card)
        mode_auto.pack(fill="x", padx=16, pady=(0, 16))
        mode_auto.bind("<Button-1>", lambda e: self.autopilot_mode.set("auto"))
        jlabel(mode_auto, "Publish automatically", "h3").pack(anchor="w", padx=16, pady=(12, 4))
        jlabel(mode_auto, "Upload as soon as a video is ready.", "muted").pack(anchor="w", padx=16, pady=(0, 12))

        def _update_mode_cards():
            if self.autopilot_mode.get() == "review":
                mode_review.configure(border_color=ACCENT, border_width=2)
                mode_auto.configure(border_color=BORDER, border_width=1)
            else:
                mode_review.configure(border_color=BORDER, border_width=1)
                mode_auto.configure(border_color=ACCENT, border_width=2)
        self.autopilot_mode.trace_add("write", lambda *a: _update_mode_cards())

        # Controls
        ctrl_row = ctk.CTkFrame(f, fg_color="transparent")
        ctrl_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, 12))
        jbtn(ctrl_row, "Start now", "primary", self.crew_workday).pack(side="left", padx=(0, 8))
        jbtn(ctrl_row, "Stop", "secondary", lambda: self._toast("Coming soon", "info")).pack(side="left")

        # Health + Activity
        ha_row = ctk.CTkFrame(f, fg_color="transparent")
        ha_row.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        ha_row.grid_columnconfigure(0, weight=1)
        ha_row.grid_columnconfigure(1, weight=1)

        # Health card
        health_card = jcard(ha_row)
        health_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8), pady=(0, 16))
        jlabel(health_card, "Health", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        for label, kind in [("YouTube", "ok"), ("AI key", "ok"), ("Disk space", "warn"), ("Last run", "info")]:
            row = ctk.CTkFrame(health_card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=4)
            jbadge(row, label, kind).pack(side="left", padx=(0, 8))
            jlabel(row, "OK" if kind == "ok" else "Check", "muted").pack(side="left")

        # Activity card
        act_card = jcard(ha_row)
        act_card.grid(row=0, column=1, sticky="nsew", padx=(8, 0), pady=(0, 16))
        jlabel(act_card, "Activity", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.activity_frame = ctk.CTkScrollableFrame(act_card, fg_color="transparent", height=200)
        self.activity_frame.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        jbtn(act_card, "Export log", "secondary", lambda: self._toast("Coming soon", "info")).pack(anchor="w", padx=16, pady=(0, 12))

        # Advanced switch
        adv_row = ctk.CTkFrame(f, fg_color="transparent")
        adv_row.pack(fill="x", padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        self.advanced_mode = tk.BooleanVar(value=False)
        jcheckbox(adv_row, "Advanced (show old Crew controls)", self.advanced_mode).pack(side="left")
        def _toggle_advanced():
            try:
                if self.advanced_mode.get():
                    self._build_crewpage(self._pages["Crew"])
                else:
                    for w in f.winfo_children():
                        w.destroy()
                    self._build_crew_v2(f)
            except Exception:
                pass
        self.advanced_mode.trace_add("write", lambda *a: _toggle_advanced())

    def _build_settings_v2(self, f):
        """Settings page v2 - mockups spec."""
        jlabel(f, "Settings", "title").pack(anchor="w", padx=PAGE_PAD_X, pady=(PAGE_PAD_Y, 4))
        jlabel(f, "Accounts, defaults, license and updates.", "muted").pack(anchor="w", padx=PAGE_PAD_X, pady=(0, 16))

        # Left sub-menu
        main_row = ctk.CTkFrame(f, fg_color="transparent")
        main_row.pack(fill="both", expand=True, padx=PAGE_PAD_X, pady=(0, PAGE_PAD_Y))
        main_row.grid_columnconfigure(1, weight=1)

        # Left menu
        menu = ctk.CTkFrame(main_row, fg_color=BG_CARD, corner_radius=RADIUS, border_width=1, border_color=BORDER)
        menu.grid(row=0, column=0, sticky="ns", padx=(0, 16))
        menu.grid_propagate(False)
        menu.configure(width=170)

        menu_items = [
            ("Accounts", "accounts"),
            ("Defaults", "defaults"),
            ("AI", "ai"),
            ("Storage", "storage"),
            ("License", "license"),
            ("About", "about"),
        ]
        self.settings_section = tk.StringVar(value="accounts")
        for label, key in menu_items:
            btn = ctk.CTkButton(menu, text=label, anchor="w",
                               font=("Segoe UI", 13), fg_color="transparent",
                               text_color=TEXT_MUTED, hover_color=BG_RAISED,
                               height=40, corner_radius=8,
                               command=lambda k=key: self.settings_section.set(k))
            btn.pack(fill="x", padx=8, pady=4)
            if key == "accounts":
                btn.configure(fg_color=NAV_ACTIVE_BG, text_color=NAV_ACTIVE_TEXT)

        # Content area
        self.settings_content = ctk.CTkFrame(main_row, fg_color="transparent")
        self.settings_content.grid(row=0, column=1, sticky="nsew", padx=(16, 0))

        def _build_settings_content():
            for w in self.settings_content.winfo_children():
                w.destroy()
            section = self.settings_section.get()
            if section == "accounts":
                self._build_accounts_section()
            else:
                jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)

        self.settings_section.trace_add("write", lambda *a: _build_settings_content())
        _build_settings_content()

    def _build_accounts_section(self):
        """Build the Accounts section."""
        f = self.settings_content

        # YouTube card
        yt_card = jcard(f)
        yt_card.pack(fill="x", padx=16, pady=(0, 12))
        yh = ctk.CTkFrame(yt_card, fg_color="transparent")
        yh.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(yh, "YouTube", "h3").pack(side="left")
        self.yt_badge = jbadge(yh, "Not connected", "err")
        self.yt_badge.pack(side="right")
        yt_ch = ctk.CTkFrame(yt_card, fg_color="transparent")
        yt_ch.pack(fill="x", padx=16, pady=(0, 12))
        self.yt_channel_label = jlabel(yt_ch, "Connect to see channel", "muted")
        self.yt_channel_label.pack(anchor="w")
        jbtn(yt_ch, "Re-authorize", "secondary", self.connect_youtube).pack(side="right", padx=8)
        jbtn(yt_ch, "Disconnect", "danger", lambda: self._confirm_disconnect_yt()).pack(side="right")

        # Instagram card
        ig_card = jcard(f)
        ig_card.pack(fill="x", padx=16, pady=(0, 12))
        ig_h = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_h.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(ig_h, "Instagram Reels (optional)", "h3").pack(side="left")
        self.ig_badge = jbadge(ig_h, "Not connected", "err")
        self.ig_badge.pack(side="right")

        ig_grid = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_grid.pack(fill="x", padx=16, pady=(0, 12))
        ig_grid.grid_columnconfigure(1, weight=1)
        jlabel(ig_grid, "IG User ID", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ig_user = jentry(ig_grid, placeholder="Paste your ID")
        self.ig_user.grid(row=0, column=1, sticky="ew", padx=8)
        jlabel(ig_grid, "Access Token", "muted").grid(row=1, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ig_token = jentry(ig_grid, placeholder="Paste your token", show="*")
        self.ig_token.grid(row=1, column=1, sticky="ew", padx=8, pady=4)
        ig_btns = ctk.CTkFrame(ig_card, fg_color="transparent")
        ig_btns.pack(fill="x", padx=16, pady=(0, 12))
        jbtn(ig_btns, "Save", "primary", self.save_reels_creds).pack(side="left", padx=(0, 8))
        jbtn(ig_btns, "Test connection", "secondary", self._test_ig_connection).pack(side="left", padx=8)
        jlabel(ig_card, "How do I get these?", "muted").pack(anchor="w", padx=16, pady=(0, 12))

        # AI key card
        ai_card = jcard(f)
        ai_card.pack(fill="x", padx=16, pady=(0, 12))
        ai_h = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_h.pack(fill="x", padx=16, pady=(12, 8))
        jlabel(ai_h, "AI script writer", "h3").pack(side="left")
        self.ai_badge = jbadge(ai_h, "Key missing", "err")
        self.ai_badge.pack(side="right")

        ai_grid = ctk.CTkFrame(ai_card, fg_color="transparent")
        ai_grid.pack(fill="x", padx=16, pady=(0, 12))
        ai_grid.grid_columnconfigure(1, weight=1)
        jlabel(ai_grid, "Gemini key", "muted").grid(row=0, column=0, sticky="w", padx=(0, 8), pady=4)
        self.ai_key = jentry(ai_grid, placeholder="Paste key", show="*")
        self.ai_key.grid(row=0, column=1, sticky="ew", padx=8)
        jbtn(ai_grid, "Test key", "secondary", self._test_ai_key).grid(row=0, column=2, padx=8)
'''

# Find where the v2 builders were inserted
insert_pos = src.rfind("    def _build_")
if insert_pos != -1:
    # Find the end of the last v2 method
    next_func = src.find("\n\n", src.rfind("    def _build_settings_v2") + 100)
    if insert_pos == -1:
        insert_pos = len(src)

src = src[:insert_pos] + remaining_v2 + src[insert_pos:]

# Fix jlabel calls with textvariable
src = re.sub(r'jlabel\(([^,]+),\s*textvariable=([^,]+),\s*"([^"]+)"\)',
             r'jlabel(\1, "", "\3", textvariable=\2)', src)

with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("Remaining v2 pages added. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy(BAK, P)
    raise SystemExit(1)