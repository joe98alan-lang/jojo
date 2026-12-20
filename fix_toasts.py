with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add toast to scout_topics
old_scout = '''    def scout_topics(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting trending topics...")
        self._scout_busy(True)
        threading.Thread(target=self._scout_work, args=(niche, "youtube"),
                         daemon=True).start()'''

new_scout = '''    def scout_topics(self):
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting trending topics...")
        self._scout_busy(True)
        self._toast("Scouting YouTube topics...", "info")
        threading.Thread(target=self._scout_work, args=(niche, "youtube"),
                         daemon=True).start()'''

content = content.replace(old_scout, new_scout)

# Add toast to scout_ig_topics
old_scout_ig = '''    def scout_ig_topics(self):
        """Instagram-native scout: reels seeds + reels scoring. Same demand
        source (stated honestly), different rules  IG topics compete on
        hooks and brevity, not search intent."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting IG topics...")
        self._scout_busy(True)
        threading.Thread(target=self._scout_work, args=(niche, "instagram"),
                         daemon=True).start()'''

new_scout_ig = '''    def scout_ig_topics(self):
        """Instagram-native scout: reels seeds + reels scoring. Same demand
        source (stated honestly), different rules  IG topics compete on
        hooks and brevity, not search intent."""
        if self.worker and self.worker.is_alive():
            messagebox.showinfo("Busy", "A run is already in progress.")
            return
        niche = self.niche.get()  # snapshot on UI thread
        self.status.set("Scouting IG topics...")
        self._scout_busy(True)
        self._toast("Scouting Instagram Reels topics...", "info")
        threading.Thread(target=self._scout_work, args=(niche, "instagram"),
                         daemon=True).start()'''

content = content.replace(old_scout_ig, new_scout_ig)

# Add toast to _scout_work success
old_scout_work_success = '''            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n" +
                                "\n".join(lines) + "\n")
                # Pass evidence for rich cards
                self.after(0, lambda: self._fill_batch(topics, items))
            self.after(0, lambda: self.status.set("Ready."))
            self.after(0, lambda: self._scout_busy(False))'''

new_scout_work_success = '''            else:
                lines = [f"- {t}  [demand {e['score']} | {e['why']}]"
                         for t, e in items]
                self.log_q.put(f"\n--- SCOUTED {tag} TOPICS (demand-proven) ---\n" +
                                "\n".join(lines) + "\n")
                # Pass evidence for rich cards
                self.after(0, lambda: self._fill_batch(topics, items))
                self.after(0, lambda: self._toast(f"Found {len(topics)} {tag} topics!", "success"))
            self.after(0, lambda: self.status.set("Ready."))
            self.after(0, lambda: self._scout_busy(False))'''

content = content.replace(old_scout_work_success, new_scout_work_success)

# Add toast to _scout_work failure
old_scout_work_fail = '''        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nScout failed: {e}\n")
            self.after(0, lambda: self.status.set("Scout failed - see log."))
            self.after(0, lambda: self._scout_busy(False))'''

new_scout_work_fail = '''        except Exception as e:  # noqa: BLE001
            self.log_q.put(f"\nScout failed: {e}\n")
            self.after(0, lambda: self.status.set("Scout failed - see log."))
            self.after(0, lambda: self._toast(f"Scout failed: {e}", "error"))
            self.after(0, lambda: self._scout_busy(False))'''

content = content.replace(old_scout_work_fail, new_scout_work_fail)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added toasts to scout methods')