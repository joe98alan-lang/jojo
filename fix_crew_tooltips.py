with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Add tooltips to Crew page buttons
# Find each button and add ToolTip after it
tooltips = {
    1579: 'ToolTip(self.btn_workday, "Runs the full production pipeline: scouts topics, writes scripts, generates voice, creates visuals, merges, renders, and uploads 4 videos. Takes 30-60 min.")',
    1599: 'ToolTip(self.btn_wake, "Wakes all agents (Foreman, Scout, Script, Voice, Clips, Render, Sound, Merge, Upload, QA, Fixer) and checks their status. Fast health check.")',
    1606: 'ToolTip(self.btn_exam, "Runs certification exams on all 10 agents. Each agent must pass its quality gate. Failed agents enter study mode.")',
    1609: 'ToolTip(self.btn_table, "Foreman convenes the QA Table: judges each video, rules SHIP or FIX. Fixed videos go back to agents for revision.")',
    1616: 'ToolTip(self.btn_kpi, "Scores the day using 30/30/30/10 formula (Retention/Revenue/Velocity/Quality) + updates Clubhouse leaderboard.")',
    1623: 'ToolTip(self.btn_study, "Feeds fresh research from trending topics into agent study rooms. Improves future video quality.")',
    1640: 'ToolTip(self.btn_talk, "Shows recent agent communications in plain language. What did Scout tell Script? What did QA flag?" )',
    1647: 'ToolTip(self.btn_console, "Starts the web dashboard at http://localhost:8787/crew. Open manually in browser (no auto-open).")',
}

# First, store button references so we can add tooltips
# We need to assign each button to self.btn_xxx
# Let me first find and modify the button assignments

# Line 1579: START WORKING DAY button - add self.btn_workday =
# Line 1599: Wake button - add self.btn_wake =
# Line 1606: Exam button - add self.btn_exam =
# Line 1609: Table button - add self.btn_table =
# Line 1616: KPI button - add self.btn_kpi =
# Line 1623: Study button - add self.btn_study =
# Line 1640: Talk button - add self.btn_talk =
# Line 1647: Web Console button - add self.btn_console =

new_lines = []
i = 0
while i < len(lines):
    line = lines[i]
    new_lines.append(line)
    
    # Check if this line has a button we want to assign
    if i == 1578 and 'ctk.CTkButton(mrow, text=" START WORKING DAY' in line:
        # Next line has the button config, we need to capture the button
        # The button is created on this line and packed on subsequent lines
        # We'll need to wrap it
        pass
    i += 1

# Actually, let me use a different approach - replace the button creation lines
# to store the button reference and add tooltip

content = ''.join(lines)

# Replace each button creation to store reference and add tooltip
replacements = [
    # START WORKING DAY
    ('''            ctk.CTkButton(mrow, text=" START WORKING DAY\\nfull shift  4 videos",
                          fg_color="#34C759", text_color="black",
                          font=ctk.CTkFont(size=14, weight="bold"),
                          height=52,
                          command=self.crew_workday).pack(
                              side="left", fill="x", expand=True,
                              padx=(0, 8))''',
     '''            self.btn_workday = ctk.CTkButton(mrow, text=" START WORKING DAY\\nfull shift  4 videos",
                          fg_color="#34C759", text_color="black",
                          font=ctk.CTkFont(size=14, weight="bold"),
                          height=52,
                          command=self.crew_workday)
            self.btn_workday.pack(side="left", fill="x", expand=True, padx=(0, 8))
            ToolTip(self.btn_workday, "Runs the full production pipeline: scouts topics, writes scripts, generates voice, creates visuals, merges, renders, and uploads 4 videos. Takes 30-60 min.")'''),
    
    # Wake
    ('''            ctk.CTkButton(row, text=" Wake\\nroll call",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_wake_all).pack(side="left",
                                                            padx=(0, 6))''',
     '''            self.btn_wake = ctk.CTkButton(row, text=" Wake\\nroll call",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_wake_all)
            self.btn_wake.pack(side="left", padx=(0, 6))
            ToolTip(self.btn_wake, "Wakes all agents (Foreman, Scout, Script, Voice, Clips, Render, Sound, Merge, Upload, QA, Fixer) and checks their status. Fast health check.")'''),
    
    # Exam
    ('''            ctk.CTkButton(row, text=" Exam\\ncertify 10",
                          command=self.crew_exam_day).pack(side="left",
                                                            padx=(0, 6))''',
     '''            self.btn_exam = ctk.CTkButton(row, text=" Exam\\ncertify 10",
                          command=self.crew_exam_day)
            self.btn_exam.pack(side="left", padx=(0, 6))
            ToolTip(self.btn_exam, "Runs certification exams on all 10 agents. Each agent must pass its quality gate. Failed agents enter study mode.")'''),
    
    # Table
    ('''            ctk.CTkButton(row, text=" Table\\nSHIP or fix",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_table).pack(side="left",
                                                         padx=(0, 6))''',
     '''            self.btn_table = ctk.CTkButton(row, text=" Table\\nSHIP or fix",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_table)
            self.btn_table.pack(side="left", padx=(0, 6))
            ToolTip(self.btn_table, "Foreman convenes the QA Table: judges each video, rules SHIP or FIX. Fixed videos go back to agents for revision.")'''),
    
    # KPI
    ('''            ctk.CTkButton(row, text=" KPI\\nscore + top-3",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_kpi).pack(side="left",
                                                       padx=(0, 6))''',
     '''            self.btn_kpi = ctk.CTkButton(row, text=" KPI\\nscore + top-3",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_kpi)
            self.btn_kpi.pack(side="left", padx=(0, 6))
            ToolTip(self.btn_kpi, "Scores the day using 30/30/30/10 formula (Retention/Revenue/Velocity/Quality) + updates Clubhouse leaderboard.")'''),
    
    # Study
    ('''            ctk.CTkButton(row, text=" Study\\nfeed research",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_study).pack(side="left")''',
     '''            self.btn_study = ctk.CTkButton(row, text=" Study\\nfeed research",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_study)
            self.btn_study.pack(side="left")
            ToolTip(self.btn_study, "Feeds fresh research from trending topics into agent study rooms. Improves future video quality.")'''),
    
    # Talk
    ('''            ctk.CTkButton(trow, text=" Talk",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_talk).pack(side="left",
                                                        padx=(0, 6))''',
     '''            self.btn_talk = ctk.CTkButton(trow, text=" Talk",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_talk)
            self.btn_talk.pack(side="left", padx=(0, 6))
            ToolTip(self.btn_talk, "Shows recent agent communications in plain language. What did Scout tell Script? What did QA flag?")'''),
    
    # Web Console
    ('''            ctk.CTkButton(trow, text=" Web Console",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_open_console).pack(side="left")''',
     '''            self.btn_console = ctk.CTkButton(trow, text=" Web Console",
                          fg_color="#26262B", border_width=1,
                          border_color="#34343A",
                          text_color="#F2F2F5",
                          text_color_disabled="#8A8A93",
                          command=self.crew_open_console)
            self.btn_console.pack(side="left")
            ToolTip(self.btn_console, "Starts the web dashboard at http://localhost:8787/crew. Open manually in browser (no auto-open).")'''),
]

for old, new in replacements:
    content = content.replace(old, new)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(content)
print('Added tooltips to Crew page buttons')