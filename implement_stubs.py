import py_compile, datetime, shutil, re

P = "app.py"
BAK = "app.py.bak_stubs_" + datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
shutil.copy(P, BAK)
print(f"Backup: {BAK}")

src = open(P, encoding="utf-8").read()

# ============================================================
# 1. _load_library_videos - Load library videos with status
# ============================================================
old_load = '''    def _load_library_videos(self):
        """Load video library for the Channel page."""
        self._toast("Library loading not implemented yet", "info")'''

new_load = '''    def _load_library_videos(self):
        """Load video library for the Channel page."""
        def _work():
            try:
                import json as _json
                from main import load_uploads
                # Load upload ledger
                uploads = load_uploads()
                uploaded_ids = {e.get("id") for e in uploads}
                uploaded_titles = {e.get("title") for e in uploads}
                
                # Load Reels queue
                qf = OUTPUT_DIR / ".reels_queue.json"
                reels_queue = []
                if qf.exists():
                    try:
                        reels_queue = _json.loads(qf.read_text(encoding="utf-8"))
                    except Exception:
                        pass
                reels_urls = {item.get("video") for item in reels_queue}
                
                # List all final videos
                mp4s = sorted(OUTPUT_DIR.glob("*_final.mp4"), 
                             key=lambda p: p.stat().st_mtime, reverse=True)[:50]
                
                videos = []
                for p in mp4s:
                    stem = p.stem
                    if stem.endswith("_final"):
                        stem = stem[:-6]
                    title = stem.replace("_", " ")
                    video_id = p.name
                    
                    # Determine status
                    status = "Ready"
                    if video_id in uploaded_ids or p.name in uploaded_ids:
                        status = "Published"
                    elif str(p) in reels_urls or any(p.name in url for url in reels_urls):
                        status = "Queued"
                    
                    videos.append({
                        "file": str(p),
                        "title": title,
                        "status": status,
                        "size_mb": p.stat().st_size / 1e6,
                        "mtime": p.stat().st_mtime
                    })
                
                # Update UI on main thread
                self.after(0, lambda: self._populate_library_table(videos))
            except Exception as e:
                self.log_q.put(f"\nLibrary load failed: {e}\n")
        
        threading.Thread(target=_work, daemon=True).start()'''

src = src.replace(old_load, new_load)

# ============================================================
# 2. _populate_library_table - Update the library table
# ============================================================
old_populate = '''    def _populate_library_table(self, videos):
        """Tappable topic buttons (max 6). Never raises."""
        try:
            for w in list(self._cards_frame.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            for t in (topics or [])[:6]:
                ctk.CTkButton(
                    self._cards_frame, text=f" {t[:60]}",
                    anchor="w", fg_color="#16283F", border_width=1,
                    border_color="#0A84FF",
                    text_color="#F2F2F5",
                    text_color_disabled="#8A8A93",
                    command=lambda _t=t: self._pick_topic_card(_t)).pack(
                        fill="x", pady=2)
        except Exception:  # noqa: BLE001
            pass'''

new_populate = '''    def _populate_library_table(self, videos):
        """Populate the library table with videos and status."""
        try:
            for w in list(self.library_table.winfo_children()):
                try:
                    w.destroy()
                except Exception:  # noqa: BLE001
                    pass
            
            for v in videos:
                row = ctk.CTkFrame(self.library_table, fg_color="transparent")
                row.pack(fill="x", padx=8, pady=4)
                
                # Thumbnail placeholder
                thumb_label = ctk.CTkLabel(row, text="\U0001F3AC", width=40, height=30)
                thumb_label.pack(side="left", padx=(8, 8))
                
                # Title and status
                info_frame = ctk.CTkFrame(row, fg_color="transparent")
                info_frame.pack(side="left", fill="x", expand=True, padx=4)
                
                ctk.CTkLabel(info_frame, text=v["title"], font=("Segoe UI", 12), 
                           anchor="w").pack(anchor="w", padx=4, pady=(4, 0))
                
                status_color = {"Ready": "#F5B83D", "Published": "#22C55E", "Queued": "#0A84FF"}.get(v["status"], "#9A9AA6")
                status_badge = ctk.CTkLabel(info_frame, text=v["status"], 
                                           font=("Segoe UI", 10, "bold"),
                                           text_color=status_color,
                                           fg_color="#1E1E22", corner_radius=4,
                                           padx=6, pady=1)
                status_badge.pack(anchor="w", padx=4, pady=(0, 4))
                
                # Play button
                ctk.CTkButton(row, text="Play", width=60, height=28,
                             command=lambda f=v["file"]: self._play_video(f)).pack(side="right", padx=8)
                
                row.pack(fill="x", pady=2)
        except Exception:  # noqa: BLE001
            pass'''

src = src.replace(old_populate, new_populate)

# ============================================================
# 3. _update_stat_cards - Already exists but needs to use get_stats
# ============================================================
# The _update_stat_cards method already exists and uses get_stats()
# Just need to ensure it's called after library loads

# ============================================================
# 4. _publish_now - Publish selected video immediately
# ============================================================
old_publish = '''    def _publish_now(self):
        """Publish a video immediately."""
        self._toast("Publish now not implemented yet", "info")'''

new_publish = '''    def _publish_now(self):
        """Publish the selected video immediately."""
        # Get selected video from library table
        selected = getattr(self, "_selected_library_video", None)
        if not selected:
            self._toast("Select a video first", "warning")
            return
        
        path = selected.get("file")
        if not path or not os.path.exists(path):
            self._toast("Video file not found", "error")
            return
        
        # Use the existing manual upload mechanism
        self.manual_path = path
        self.manual_upload()
        self._toast("Publishing...", "info")'''

src = src.replace(old_publish, new_publish)

# ============================================================
# 5. _schedule_publish - Schedule video for later
# ============================================================
old_schedule = '''    def _schedule_publish(self):
        """Schedule a video for publishing."""
        self._toast("Schedule publish not implemented yet", "info")'''

new_schedule = '''    def _schedule_publish(self):
        """Schedule a video for publishing."""
        # Check if stagger/scheduling is available
        if hasattr(self, "stagger") and self.stagger.get():
            # Use existing stagger functionality
            selected = getattr(self, "_selected_library_video", None)
            if not selected:
                self._toast("Select a video first", "warning")
                return
            # Add to schedule queue
            path = selected.get("file")
            if path:
                self.stagger_releases(path)
                self._toast("Scheduled for staggered release", "success")
            else:
                self._toast("No video file found", "error")
        else:
            # No scheduling available
            self._toast("Stagger releases not enabled", "warning")'''

src = src.replace(old_schedule, new_schedule)

# ============================================================
# 6. _create_from_batch - Already exists but needs fix
# ============================================================
old_create = '''    def _create_from_batch(self):
        """Create videos from the current batch queue."""
        try:
            batch_text = self.batch.get("1.0", "end-1c").strip()
            if not batch_text:
                self._toast("Batch is empty", "warning")
                return
            topics = [t.strip() for t in batch_text.split("\n") if t.strip()]
            if topics:
                self.topic.delete(0, "end")
                self.topic.insert(0, topics[0])
                self._show_page("Make")
                self._toast(f"Starting creation of {len(topics)} videos", "info")
                self.run_pipeline()
            else:
                self._toast("No valid topics in batch", "warning")
        except Exception as e:
            self._toast(f"Create from batch failed: {e}", "error")'''

new_create = '''    def _create_from_batch(self):
        """Create videos from the current batch queue."""
        try:
            batch_text = self.batch.get("1.0", "end-1c").strip()
            if not batch_text:
                self._toast("Batch is empty", "warning")
                return
            topics = [t.strip() for t in batch_text.split("\n") if t.strip()]
            if not topics:
                self._toast("No valid topics in batch", "warning")
                return
            
            # Set first topic and switch to Create page
            self.topic.delete(0, "end")
            self.topic.insert(0, topics[0])
            self._show_page("Make")
            self._toast(f"Starting creation of {len(topics)} videos", "info")
            
            # Run pipeline for first video
            self.run_pipeline()
            
            # Queue remaining topics
            if len(topics) > 1:
                remaining = "\n".join(topics[1:])
                self.batch.delete("1.0", "end")
                self.batch.insert("1.0", remaining)
        except Exception as e:
            self._toast(f"Create from batch failed: {e}", "error")'''

src = src.replace(old_create, new_create)

# ============================================================
# 6b. Add selection tracking for library table
# ============================================================
# We need to add selection tracking to the library table
# This will be added to _populate_library_table

# ============================================================
# 6b. Add selection tracking for library table
# ============================================================
# We need to add selection tracking to the library table
# This will be added to _populate_library_table

# ============================================================
# 7. _on_success - call library refresh and stat update
# ============================================================
old_success = '''    def _on_success(self):
        self.refresh_history()
        self._refresh_dashboard()
        try:
            from content_gen import action_scores as _actF
            _tok, _treas = _taste(final_title or topic or "")
            checks["title_taste"] = {
                "ok": bool(_tok),
                "detail": "tasty" if _tok else "; ".join(_treas)[:160]}
        except Exception as e:  # noqa: BLE001
            checks["title_taste"] = {"ok": False, "detail": str(e)[:120]}'''

new_success = '''    def _on_success(self):
        self.refresh_history()
        self._refresh_dashboard()
        # Also refresh library and stats
        try:
            self._load_library_videos()
        except Exception:
            pass
        try:
            self._update_stat_cards()
        except Exception:
            pass
        try:
            from content_gen import action_scores as _actF
            _tok, _treas = _taste(final_title or topic or "")
            checks["title_taste"] = {
                "ok": bool(_tok),
                "detail": "tasty" if _tok else "; ".join(_treas)[:160]}
        except Exception as e:  # noqa: BLE001
            checks["title_taste"] = {"ok": False, "detail": str(e)[:120]}'''

src = src.replace(old_success, new_success)

# ============================================================
# 7. Fix _build_settings_content to be a proper method
# ============================================================
old_settings = '''    def _build_settings_content():
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        self.settings_section.trace_add("write", lambda *a: _build_settings_content())
        _build_settings_content()'''

new_settings = '''    def _build_settings_content(self):
        for w in self.settings_content.winfo_children():
            w.destroy()
        section = self.settings_section.get()
        if section == "accounts":
            self._build_accounts_section()
        else:
            jlabel(self.settings_content, "Coming soon", "title").pack(expand=True)
        self.settings_section.trace_add("write", lambda *a: self._build_settings_content())
        self._build_settings_content()'''

src = src.replace(old_settings, new_settings)

# Fix the trace_add callback
src = src.replace(
    'self.settings_section.trace_add("write", lambda *a: _build_settings_content())',
    'self.settings_section.trace_add("write", lambda *a: self._build_settings_content())'
)

# Fix the call to _build_settings_content
src = src.replace(
    '_build_settings_content()\n        def _build_accounts_section(self):',
    'self._build_settings_content()\n    def _build_accounts_section(self):'
)

# ============================================================
# Write and verify
# ============================================================
with open(P, "w", encoding="utf-8") as f:
    f.write(src)

print("All edits applied. Verifying...")
try:
    py_compile.compile(P, doraise=True)
    print("Compile OK")
except Exception as e:
    print(f"Compile FAILED: {e}")
    import traceback
    traceback.print_exc()
    shutil.copy(BAK, P)
    raise SystemExit(1)