with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add toast to run_pipeline
old_run = '''    def run_pipeline(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        # v4: button guards busy; double-tap safe
        self._busy(True)
        self.stop_event.clear()
        self.resume_state = None
        self.run_start = time.time()'''

new_run = '''    def run_pipeline(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        # v4: button guards busy; double-tap safe
        self._busy(True)
        self.stop_event.clear()
        self.resume_state = None
        self.run_start = time.time()
        topic = self.topic.get().strip() or "untitled"
        self._toast(f"Generating video: {topic[:40]}...", "info")'''

content = content.replace(old_run, new_run)

# Add toast to series_run
old_series_run = '''    def series_run(self):
        """One-click: scout fresh topics for the named (or current) Series
        and batch them through the normal pipeline (guards apply)."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        try:
            import series as _sz
            name = self.series_name.get().strip()
            all_s = _sz.load_all()
            cfg = dict(all_s.get(name)) if name in all_s else None
            if cfg is None:
                cfg = self._series_cfg_from_ui()
                name = name or f"{cfg['niche']} daily"
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Series failed", str(e))
            return
        self.status.set(f"Series '{name}': scouting fresh topics...")'''

new_series_run = '''    def series_run(self):
        """One-click: scout fresh topics for the named (or current) Series
        and batch them through the normal pipeline (guards apply)."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        try:
            import series as _sz
            name = self.series_name.get().strip()
            all_s = _sz.load_all()
            cfg = dict(all_s.get(name)) if name in all_s else None
            if cfg is None:
                cfg = self._series_cfg_from_ui()
                name = name or f"{cfg['niche']} daily"
        except Exception as e:  # noqa: BLE001
            messagebox.showerror("Series failed", str(e))
            return
        self.status.set(f"Series '{name}': scouting fresh topics...")
        self._toast(f"Running series: {name}", "info")'''

content = content.replace(old_series_run, new_series_run)

# Add toast to growth_rising
old_growth = '''    def growth_rising(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Scanning for rising topics...")
        threading.Thread(target=self._growth_rising_work, daemon=True).start()'''

new_growth = '''    def growth_rising(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        self.status.set("Scanning for rising topics...")
        self._toast("Scanning for rising topics...", "info")
        threading.Thread(target=self._growth_rising_work, daemon=True).start()'''

content = content.replace(old_growth, new_growth)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added toasts to run_pipeline, series_run, growth_rising')