with open('content_gen.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Insert dissent/hold logic after line 1946 (_scores = ...) and before line 1947 (_ver = 1)
# The logic should be at indent 8

dissent_hold_code = [
    '\n',
    '        # DECIDE-HARDER dissent: the best loser rides with the winner\n',
    '        # (what it lost on = the dissent row). All-zero scores = no hook\n',
    '        # earns it: hold, don\'t ship applause. Applause ends as a method.\n',
    '        try:\n',
    '            _dissent = {}\n',
    '            _passed = [(_c, _s) for _c, _s in zip(_top, _scores)\n',
    '                        if _s >= 50]\n',
    '            _failed = [(_c, _s) for _c, _s in zip(_top, _scores)\n',
    '                        if _s < 50]\n',
    '            if _failed:\n',
    '                _dissent = {"runner_up": str(_failed[0][0])[:160],\n',
    '                            "reason": "below_threshold"}\n',
    '        except Exception:  # noqa: BLE001\n',
    '            _dissent = {}\n',
    '        try:\n',
    '            _hold = not any(_scores)\n',
    '        except Exception:  # noqa: BLE001\n',
    '            _hold = True\n',
    '\n',
]

# Insert after line 1946 (index 1945)
new_lines = lines[:1947] + dissent_hold_code + lines[1947:]

with open('content_gen.py', 'w', encoding='utf-8') as f:
    f.writelines(new_lines)
print('Fixed!')