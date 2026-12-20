import sys
import time
sys.path.insert(0, '.')
from app import Studio
app = Studio()
app.withdraw()
app.update_idletasks()

# A button with no command is the thing the owner calls "nothing works", so
# this script is only worth running if it can say so with an exit code.
dead = []

def sweep(buttons, where):
    for i, btn in enumerate(buttons):
        text = ''
        cmd = ''
        try:
            text = btn.cget('text') or ''
            cmd = str(btn.cget('command')) if btn.cget('command') else 'NO COMMAND'
        except:
            cmd = 'NO COMMAND'
        if cmd == 'NO COMMAND':
            dead.append('{}: "{}"'.format(where, text))
        print('    {}: "{}" -> {}'.format(i, text, cmd[:100]))

def find_buttons(w, out):
    if 'CTkButton' in str(type(w)):
        out.append(w)
    for c in w.winfo_children():
        find_buttons(c, out)

# Test Topics page buttons
print('=== Topics Page Buttons ===')
app._show_page('Topics')
app.update_idletasks()

ideas_frame = app._pages.get('Ideas')
if ideas_frame:
    buttons = []
    find_buttons(ideas_frame, buttons)
    sweep(buttons, 'Ideas')

# Test Settings page buttons
print('')
print('=== Settings Page Buttons ===')
app._show_page('Settings')
app.update_idletasks()
time.sleep(0.5)

for sp in ['Accounts', 'Defaults', 'AI', 'Storage', 'Privacy', 'License', 'About']:
    # _settings_show/_settings_frames were removed with the settings rewrite:
    # the rail is _settings_nav and every section redraws into the single
    # settings_content area.
    app._select_settings_section(sp.lower())
    app.update_idletasks()
    time.sleep(0.2)

    frame = app.settings_content
    if frame:
        buttons = []
        find_buttons(frame, buttons)
        print('  --- {} ---'.format(sp))
        sweep(buttons, 'Settings/' + sp)

app.destroy()
if dead:
    print('\nBUTTON AUDIT: {} button(s) with no command'.format(len(dead)))
    for d in dead:
        print('  ' + d)
    sys.exit(1)
print('\nBUTTON AUDIT: clean -- every button on Ideas and every settings section has a command')
