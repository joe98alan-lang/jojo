with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# STEP 4: Fix Summary card - put Generate button INSIDE the Summary card
# Find the Summary card section and modify

# Find the Summary card section
summary_start = -1
summary_end = -1
for i, line in enumerate(lines):
    if '# Summary card' in line:
        summary_start = i
    if summary_start != -1 and '# Generate button' in line:
        summary_end = i
        break

print(f"Summary card: lines {summary_start+1} to {summary_end}")

# The current structure has:
# - Summary card with "Summary" title, time, destination
# - Generate button OUTSIDE the card (on 'right' frame)
# - _run_hint label

# We need to move the Generate button and _run_hint INSIDE the sum_card

old_summary = '''        # Summary card
        sum_card = jcard(right, accent=True)
        sum_card.pack(fill="x", pady=(0, 12))
        jlabel(sum_card, "Summary", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.summary_time = jlabel(sum_card, "Estimated time: About 6 min", "body")
        self.summary_time.pack(anchor="w", padx=16, pady=2)
        self.summary_dest = jlabel(sum_card, "When done: Saved for review", "body")
        self.summary_dest.pack(anchor="w", padx=16, pady=(2, 12))

        # Last video card (hidden until video exists)
        self.last_video_card = jcard(right)
        self.last_video_card.pack(fill="x", pady=(0, 12))
        self.last_video_card.pack_forget()
        jlabel(self.last_video_card, "Last video", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.last_vid_title = jlabel(self.last_video_card, "", "body")
        self.last_vid_title.pack(anchor="w", padx=16, pady=2)
        # Pipeline badges
        self.stage_badges = {}
        stages = ["Script", "Voice", "Clips", "Render", "Sound", "Merge"]
        badge_row = ctk.CTkFrame(self.last_video_card, fg_color="transparent")
        badge_row.pack(fill="x", padx=16, pady=8)
        for s in stages:
            b = jbadge(badge_row, s, "neutral")
            b.pack(side="left", padx=4)
            self.stage_badges[s] = b
        jbtn(self.last_video_card, "View in Library", "secondary",
             lambda: self._show_page("Library")).pack(anchor="w", padx=16, pady=(8, 16))
        # Generate button
        self.btn_run = jbtn(right, "Generate video", "primary", self.run_pipeline, height=48)
        self.btn_run.pack(fill="x", padx=16, pady=(0, 8))
        self._run_hint = jlabel(right, "", "muted")
        self._run_hint.pack(fill="x", padx=16, pady=(0, 16))'''

new_summary = '''        # Summary card (with Generate button inside)
        sum_card = jcard(right, accent=False)
        sum_card.pack(fill="x", pady=(0, 12))
        jlabel(sum_card, "Summary", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.summary_time = jlabel(sum_card, "Estimated time: About 6 min", "body")
        self.summary_time.pack(anchor="w", padx=16, pady=2)
        self.summary_dest = jlabel(sum_card, "When done: Saved for review", "body")
        self.summary_dest.pack(anchor="w", padx=16, pady=(2, 12))

        # Generate button (inside summary card)
        self.btn_run = jbtn(sum_card, "Generate video", "primary", self.run_pipeline, height=48)
        self.btn_run.pack(fill="x", padx=16, pady=(8, 16))
        self._run_hint = jlabel(sum_card, "", "muted")
        self._run_hint.pack(fill="x", padx=16, pady=(0, 16))

        # Last video card (hidden until video exists)
        self.last_video_card = jcard(right)
        self.last_video_card.pack(fill="x", pady=(0, 12))
        self.last_video_card.pack_forget()
        jlabel(self.last_video_card, "Last video", "h3").pack(anchor="w", padx=16, pady=(12, 8))
        self.last_vid_title = jlabel(self.last_video_card, "", "body")
        self.last_vid_title.pack(anchor="w", padx=16, pady=2)
        # Pipeline badges
        self.stage_badges = {}
        stages = ["Script", "Voice", "Clips", "Render", "Sound", "Merge"]
        badge_row = ctk.CTkFrame(self.last_video_card, fg_color="transparent")
        badge_row.pack(fill="x", padx=16, pady=8)
        for s in stages:
            b = jbadge(badge_row, s, "neutral")
            b.pack(side="left", padx=4)
            self.stage_badges[s] = b
        jbtn(self.last_video_card, "View in Library", "secondary",
             lambda: self._show_page("Library")).pack(anchor="w", padx=16, pady=(8, 16))'''

# Find the section to replace
content = ''.join(lines)
old_section = content[content.find('        # Summary card'):content.find('        # Chip handler')]
if old_section:
    print("Found section")
    # Replace
    new_content = content.replace(old_section, new_summary)
    with open('app.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print("STEP 4: Fixed Summary card with Generate button inside")
else:
    print("Could not find section")