import tkinter as tk
import customtkinter as ctk
import sys
import time
import threading

# Import the app
sys.path.insert(0, '.')
from app import Studio

def test_ui():
    app = Studio()
    app.withdraw()  # Hide window for headless testing

    # Wait for UI to build
    app.update_idletasks()
    time.sleep(1)

    print("=== UI Tests ===")

    # This file used to print FAIL lines and still exit 0, so the battery
    # called a red page green. Every failure goes through bad() now and the
    # process ends with a verdict the runner can trust.
    problems = []

    def bad(msg):
        problems.append(msg)
        print(f"  FAIL: {msg}")

    # Test 1: Create page - check for banned text
    print("\n1. Testing Create page...")
    app._show_page("Create")
    app.update_idletasks()
    time.sleep(0.5)

    # Get all text in the create page. The page key is "Make"; "Create" is
    # only an alias accepted by _show_page, and the frames dictionary is
    # private (_pages) since the six-page rewrite.
    create_frame = app._pages.get("Make")
    if create_frame:
        all_text = ""

        def _text_of(widget):
            try:
                if widget is not None and hasattr(widget, "cget"):
                    return str(widget.cget("text") or "")
            except Exception:
                pass
            return ""

        def collect_text(widget):
            nonlocal all_text
            text = _text_of(widget)
            # A CTkLabel owns a plain tkinter Label carrying the identical
            # string. Counting both made every single label look duplicated,
            # so a child that repeats its parent's text is skipped: the
            # duplication this test hunts is two widgets, not one read twice.
            if text and text != _text_of(widget.master):
                all_text += text + " "
            for child in widget.winfo_children():
                collect_text(child)

        collect_text(create_frame)

        banned = ["What should JOJO make", "Make my 3 free demos", "Quick start templates", "EN fallback"]
        for b in banned:
            if b in all_text:
                bad(f"Banned text found: '{b}'")
            else:
                print(f"  PASS: Banned text absent: '{b}'")

        # Check required labels
        if "Topic (required)" in all_text:
            count = all_text.count("Topic (required)")
            if count == 1:
                print("  PASS: 'Topic (required)' appears exactly once")
            else:
                bad(f"'Topic (required)' appears {count} times")
        else:
            bad("'Topic (required)' not found")

        if "Niche" in all_text:
            count = all_text.count("Niche")
            if count == 1:
                print("  PASS: 'Niche' appears exactly once")
            else:
                bad(f"'Niche' appears {count} times")
        else:
            bad("'Niche' not found")

        # Check for Summary card and Generate button
        if "Summary" in all_text:
            print("  PASS: Summary card found")
        else:
            bad("Summary card not found")

        if "Generate" in all_text:
            print("  PASS: Generate button found")
        else:
            bad("Generate button not found")
    else:
        bad("Create frame not found")

    # Test 2: Settings page - check every section in the left rail
    print("\n2. Testing Settings page...")
    app._show_page("Settings")
    app.update_idletasks()
    time.sleep(0.5)

    settings_content = getattr(app, 'settings_content', None)
    if settings_content:
        sub_pages = ["Accounts", "Defaults", "AI", "Storage", "Privacy",
                     "License", "About"]
        nav_keys = list(getattr(app, "_settings_nav", {}))
        for sp in sub_pages:
            if sp.lower() not in nav_keys:
                bad(f"{sp} is not in the settings rail")
            # The section keys are the lowercase menu ids, and switching is
            # the public entry point: clicking a section you are already on
            # rebuilds it rather than doing nothing.
            app._select_settings_section(sp.lower())
            app.update_idletasks()
            time.sleep(0.3)

            # Count widgets in the freshly rebuilt content area
            widget_count = 0
            def count_widgets(w):
                nonlocal widget_count
                widget_count += 1
                for c in w.winfo_children():
                    count_widgets(c)
            count_widgets(settings_content)
            if widget_count > 8:
                print(f"  PASS: {sp} sub-page has {widget_count} widgets (>8)")
            else:
                bad(f"{sp} sub-page has only {widget_count} widgets (<=8)")
    else:
        bad("Settings content not found")

    # Test 3: Chip reflow test (resize)
    print("\n3. Testing chip reflow...")
    app._show_page("Create")
    app.update_idletasks()
    time.sleep(0.5)

    # Find chip frame
    chip_frame = None
    def find_chip_frame(w):
        nonlocal chip_frame
        if hasattr(w, 'winfo_children'):
            for c in w.winfo_children():
                if 'chip' in str(type(c)).lower() or 'topic' in str(c).lower():
                    chip_frame = w
                    return
                find_chip_frame(c)

    find_chip_frame(app)
    if chip_frame:
        # Simulate resize
        original_width = app.winfo_width()
        app.geometry("1100x700")
        app.update_idletasks()
        time.sleep(0.2)
        app.geometry("1500x700")
        app.update_idletasks()
        time.sleep(0.2)
        app.geometry("1100x700")
        app.update_idletasks()
        time.sleep(0.2)
        print("  PASS: Resize simulation completed")
    else:
        print("  SKIP: Chip frame not found for resize test")

    # Test 4: Check for stalls
    print("\n4. Checking for stalls...")
    try:
        with open("stalls.txt", "r") as f:
            stalls = f.read().strip()
            if stalls:
                bad(f"Stalls detected: {stalls}")
            else:
                print("  PASS: No stalls recorded")
    except FileNotFoundError:
        print("  PASS: No stalls.txt file (no stalls)")

    app.destroy()
    if problems:
        print(f"\nUI AUDIT: {len(problems)} problem(s)")
        sys.exit(1)
    print("\nUI AUDIT: clean")

if __name__ == "__main__":
    test_ui()
