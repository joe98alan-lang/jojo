with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix 1: Ideas v2 - replace "transparent" with BG_APP for CTkScrollableFrame
# Find the Ideas v2 builder and fix the scrollable frame
for i, line in enumerate(lines):
    if 'self._topic_cards_frame = ctk.CTkScrollableFrame(f, fg_color="transparent")' in line:
        lines[i] = line.replace('fg_color="transparent"', 'fg_color=BG_APP')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

# Fix 2: Growth v2 - same issue with transparent
for i, line in enumerate(lines):
    if 'self.rising_topics_frame = ctk.CTkScrollableFrame(rising_card, fg_color="transparent"' in line:
        lines[i] = line.replace('fg_color="transparent"', 'fg_color=BG_CARD')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

    if 'self.winners_frame = ctk.CTkScrollableFrame(winners_card, fg_color="transparent"' in line:
        lines[i] = line.replace('fg_color="transparent"', 'fg_color=BG_CARD')
        print(f'Fixed line {i+1}: {lines[i].strip()}')

# Fix 3: Channel v2 - add _update_stat_cards method
# Find the end of _build_channel_v2 and add the method before it
for i, line in enumerate(lines):
    if 'def _build_growth_v2' in line and 'def _build_channel_v2' in ''.join(lines[max(0,i-10):i]):
        # Found the start of _build_growth_v2, insert _update_stat_cards before it
        update_stat_cards = '''
    def _update_stat_cards(self):
        """Update the stat cards with current stats."""
        try:
            ready, published, queued, failed, broll = self.get_stats()
            if hasattr(self, 'stat_cards'):
                self.stat_cards['ready'].configure(text=str(ready))
                self.stat_cards['published'].configure(text=str(published))
                self.stat_cards['queued'].configure(text=str(queued))
                self.stat_cards['failed'].configure(text=str(0))  # failed not tracked yet
        except Exception:
            pass

'''
        # Insert before _build_growth_v2
        insert_idx = lines.index('    def _build_growth_v2(self, f):\n')
        lines.insert(insert_idx, update_stat_cards)
        print('Added _update_stat_cards method')

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print("Fixed transparent color issues and added _update_stat_cards")