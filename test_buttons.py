import sys
import time
sys.path.insert(0, '.')
from app import Studio
app = Studio()
app.withdraw()
app.update_idletasks()

app._show_page('Make')
app.update_idletasks()

make_frame = app._pages.get('Make')
if make_frame:
    buttons = []
    def find_buttons(w):
        if 'CTkButton' in str(type(w)):
            buttons.append(w)
        for c in w.winfo_children():
            find_buttons(c)
    find_buttons(make_frame)
    
    print('=== CTkButtons with commands ===')
    for i, btn in enumerate(buttons):
        text = ''
        cmd = ''
        try:
            text = btn.cget('text') or ''
            cmd = str(btn.cget('command')) if btn.cget('command') else 'NO COMMAND'
        except:
            pass
        print('  {}: "{}" -> {}'.format(i, text, cmd[:80]))

app.destroy()