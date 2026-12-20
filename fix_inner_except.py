with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the try-except structure at lines 804-812
# Current structure:
# 804: try: (8)
# 805:     self.after... (12)
# 806: except: (8)
# 807:     pass (12)
# 809:     try: (12) <- inside outer except!
# 810:         self.after... (16)
# 811: except: (8) <- WRONG! This matches outer try, not inner

# We need to add an inner except at 12 spaces before line 811
# Insert: "            except Exception:  # noqa: BLE001\n            pass\n"

# Line 811 is index 810: "        except Exception:  # noqa: BLE001"
# This is the outer except. We need to insert inner except before it.

# The inner try is at line 809 (index 808). Its except should be at 12 spaces.
# After line 810 (index 809): "                self.after(4000, self._write_ui_proof)"
# We need to insert inner except at index 810 (before current line 811)

inner_except = '            except Exception:  # noqa: BLE001\n'
inner_pass = '                pass\n'

lines.insert(810, inner_pass)
lines.insert(810, inner_except)

with open('app.py', 'w', encoding='utf-8') as f:
    f.writelines(lines)

print('Added missing inner except block')