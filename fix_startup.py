with open('app.py', 'r', encoding='utf-8') as f:
    lines = f.readlines()

# Fix the initial build at startup (line 772) to use v2 with fallback
# Line 772: self._build_create(self._pages["Make"])
# Replace with v2 builder with fallback

new_startup_build = '''        self._built_pages = {"Make"}
        # Use v2 builder with fallback for initial Make page
        try:
            self._build_create_v2(self._pages["Make"])
            self._page_source = {"Make": "v2"}
        except Exception as e:
            import traceback
            with open("run_error.txt", "a", encoding="utf-8") as f:
                f.write(f"[Make] v2 failed at startup: {e}\\n{traceback.format_exc()}\\n")
            self._build_create(self._pages["Make"])
            self._page_source = {"Make": "fallback"}
        self._show_page("Make")'''

# Find and replace the old startup build
old_startup = '''        self._built_pages = {"Make"}
        self._build_create(self._pages["Make"])
        self._show_page("Make")'''

new_src = ''.join(lines).replace(old_startup, new_startup_build)

with open('app.py', 'w', encoding='utf-8') as f:
    f.write(new_src)

print("Fixed startup build")