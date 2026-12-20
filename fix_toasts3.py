with open('app.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Add toast to crew_workday
old_workday = '''    def crew_workday(self):
        """One button, whole working day (registered, closable with
        warning). Live phase status. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Working day started  exams, table, produce")
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()'''

new_workday = '''    def crew_workday(self):
        """One button, whole working day (registered, closable with
        warning). Live phase status. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Working day started  exams, table, produce")
            self._toast("Starting full workday (4 videos)...", "info")
            self._busy(True)
            self.stop_event.clear()
            self.resume_state = None
            self.run_start = time.time()'''

content = content.replace(old_workday, new_workday)

# Add toast to crew_wake_all
old_wake = '''    def crew_wake_all(self):
        """Foreman wakes all hands. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Waking the crew")'''

new_wake = '''    def crew_wake_all(self):
        """Foreman wakes all hands. Never raises out."""
        try:
            if self.worker and self.worker.is_alive():
                messagebox.showinfo("Busy", "A run is already in progress.")
                return
            self.status.set("Waking the crew")
            self._toast("Waking all agents...", "info")'''

content = content.replace(old_wake, new_wake)

# Add toast to crew_exam_day
old_exam = '''    def crew_exam_day(self):
        """Run exams, refresh roll call. Never raises out."""
        try:
            self.status.set("Exam day  crew is sitting exams")'''

new_exam = '''    def crew_exam_day(self):
        """Run exams, refresh roll call. Never raises out."""
        try:
            self.status.set("Exam day  crew is sitting exams")
            self._toast("Running certification exams...", "info")'''

content = content.replace(old_exam, new_exam)

# Add toast to crew_table
old_table = '''    def crew_table(self):
        """Foreman convenes the Table: QA judges, SHIP or fix. Never raises."""
        try:
            self.status.set("Table convenes  QA judges")'''

new_table = '''    def crew_table(self):
        """Foreman convenes the Table: QA judges, SHIP or fix. Never raises."""
        try:
            self.status.set("Table convenes  QA judges")
            self._toast("Convening QA Table...", "info")'''

content = content.replace(old_table, new_table)

# Add toast to crew_kpi
old_kpi = '''    def crew_kpi(self):
        """Score the day 30/30/30/10 + clubhouse. Never raises out."""
        try:
            self.status.set("Scoring the day")'''

new_kpi = '''    def crew_kpi(self):
        """Score the day 30/30/30/10 + clubhouse. Never raises out."""
        try:
            self.status.set("Scoring the day")
            self._toast("Calculating KPI + Clubhouse...", "info")'''

content = content.replace(old_kpi, new_kpi)

# Add toast to crew_study
old_study = '''    def crew_study(self):
        """Feed study pack: fresh research to study rooms. Never raises."""
        try:
            self.status.set("Feeding study rooms")'''

new_study = '''    def crew_study(self):
        """Feed study pack: fresh research to study rooms. Never raises."""
        try:
            self.status.set("Feeding study rooms")
            self._toast("Feeding study rooms with fresh research...", "info")'''

content = content.replace(old_study, new_study)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added toasts to Crew actions')