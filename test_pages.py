"""One page on top at a time -- the invariant behind "everything is doubled".

The six pages live in one shared container and are all left mapped. That is
deliberate: Tk repaints a widget when it maps, and the old code un-mapped five
pages and mapped one on every click. The screen recording caught the new page
arriving in pieces -- empty card outlines, then titles, then body text, over
100-200 ms. That staggered rebuild is what the owner sees as "the page breaks
when I navigate".

So the check is no longer "how many pages are mapped" (answer: six, always).
It is "which single page is topmost, and does it actually cover the ones under
it". A page that is raised but sized short of the container lets the previous
page show through at the bottom -- the duplication, in a new costume.

Run:  python test_pages.py
Exit 0 clean, 1 duplicated or missing content, 3 no display to measure.
"""
import os
import sys
import time

BASE = os.path.dirname(os.path.abspath(__file__))
os.chdir(BASE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)

PAGES = ("Make", "Ideas", "Channel", "Grow", "Crew", "Settings")


def _pump(win, n=22):
    for _ in range(n):
        win.update()
        time.sleep(0.012)


def _cancel_pending(win):
    """Drop Tk's queued callbacks before teardown.

    customtkinter schedules the titlebar-icon job on the root and never
    cancels it, so destroying the window leaves Tk calling a command that no
    longer exists -- a traceback in the middle of a green run.
    """
    try:
        for _job in list(win.tk.call("after", "info")):
            try:
                win.tk.call("after", "cancel", _job)
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001
        pass


def _face(w):
    """The window that actually sits in the stack.

    A CTkScrollableFrame is not its container's child: it lives inside its
    own canvas and hands the container its _parent_frame. Comparing the
    scrollable frames to winfo_children therefore matches nothing.
    """
    return getattr(w, "_parent_frame", None) or w


def _stack_order(win):
    """Page keys in stacking order, bottom of the stack first.

    Tk returns winfo children in stacking order with the lowest first, so the
    last entry is what the eye sees.
    """
    faces = {_face(pg): k for k, pg in win._pages.items()}
    out = []
    for child in win._page_stack.winfo_children():
        key = faces.get(child)
        if key is not None and child.winfo_ismapped():
            out.append(key)
    return out


def _topmost(win):
    order = _stack_order(win)
    return order[-1] if order else None


def _coverage_gap(win, key):
    """Device pixels by which the page falls short of the container.

    A page raised but smaller than the stack leaves the one beneath it visible
    along an edge, which reads as duplicated frames.
    """
    face = _face(win._pages[key])
    box = win._page_stack
    if not face.winfo_ismapped():
        return -2
    return (box.winfo_width() - face.winfo_width()) + (
        box.winfo_height() - face.winfo_height())


def _host_size(win, key):
    col = getattr(win, "_page_hosts", {}).get(key)
    return -1 if col is None else len(col.winfo_children())


def main():
    try:
        import customtkinter as ctk
        probe = ctk.CTk()
        _cancel_pending(probe)
        probe.destroy()
    except Exception:  # noqa: BLE001
        print("PAGE AUDIT: SKIP - no display on this machine")
        return 3

    import app as appmod

    fails = []
    studio = appmod.Studio()
    studio.geometry("1100x760-30000-30000")
    try:
        studio.attributes("-alpha", 0.0)
        studio.lower()
    except Exception:  # noqa: BLE001
        pass
    _pump(studio, 40)

    def expect_one(where, want=None):
        top = _topmost(studio)
        order = _stack_order(studio)
        if len(order) != len(PAGES):
            fails.append(f"{where}: {len(order)} of {len(PAGES)} pages in the "
                         f"stack {order}")
        if top is None:
            fails.append(f"{where}: nothing on top of the page stack")
        elif want is not None and top != want:
            fails.append(f"{where}: top page is {top}, expected {want}")
        if top is not None:
            gap = _coverage_gap(studio, top)
            if gap == -2:
                fails.append(f"{where}: top page {top} is not mapped")
            elif gap > 0:
                fails.append(f"{where}: {top} leaves {gap}px of the page "
                             f"container uncovered")
        return top

    got = expect_one("launch", "Make")
    if got != "Make":
        fails.append(f"launch: Make should be on top, got {got}")

    # The nav button's own command, not _show_page called directly: the
    # button is the path a person takes.
    btns = getattr(studio, "_nav_btns", {})
    for page in PAGES:
        btn = btns.get(page)
        if btn is None:
            fails.append(f"{page}: no nav button")
            continue
        btn.invoke()
        _pump(studio)
        expect_one(f"navigate -> {page}", page)

    # A page visited twice must still hold the content it built once.
    for page in PAGES:
        before = _host_size(studio, page)
        btns[page].invoke()
        _pump(studio, 12)
        btns[page].invoke()
        _pump(studio, 12)
        after = _host_size(studio, page)
        expect_one(f"revisit {page}", page)
        if before >= 0 and after != before:
            fails.append(f"{page}: rebuilt on revisit "
                         f"({before} -> {after} blocks)")

    for size in ("900x700", "1400x900", "1100x760"):
        studio.geometry(size)
        _pump(studio, 25)
        expect_one(f"resize {size}")

    btns["Make"].invoke()
    _pump(studio)
    canvas = None
    p = studio._pages["Make"]
    while p is not None:
        if hasattr(p, "_parent_canvas"):
            canvas = p._parent_canvas
            break
        p = p.master
    if canvas is None:
        fails.append("Make: no scroll canvas, cannot measure a scrolled page")
    else:
        for frac in (0.25, 0.6, 0.95, 0.0):
            canvas.yview_moveto(frac)
            _pump(studio, 10)
            expect_one(f"scroll {frac}", "Make")

    # Nothing may paint outside the window -- the other symptom of the same
    # class of bug.
    # Nothing may paint where the wheel can never reach it. Overflow past the
    # bottom is normal -- that is what the scrollregion is for. Overflow past
    # the right or the top is not: a page column that runs off the right edge
    # is the "clipped right column" the owner reported, and no amount of
    # scrolling brings it back.
    wx, wy = studio.winfo_rootx(), studio.winfo_rooty()
    ww, wh = studio.winfo_width(), studio.winfo_height()
    outside = []
    for page, frame in studio._page_hosts.items():
        for child in frame.winfo_children():
            if not child.winfo_ismapped():
                continue
            cx, cy = child.winfo_rootx(), child.winfo_rooty()
            right = cx + child.winfo_width()
            if right > wx + ww + 2 or cx < wx - 2 or cy < wy - 2:
                outside.append(
                    "%s/%s x=%d right=%d (window x=%d right=%d)"
                    % (page, type(child).__name__, cx, right, wx, wx + ww))
    if outside:
        fails.append("%d page blocks render where the wheel cannot reach:\n    %s"
                     % (len(outside), "\n    ".join(outside)))

    # The other half of the same promise: scrolling to the end must actually
    # land on the end. A page whose builder grew it after the scrollregion was
    # last measured runs out of scroll early and the bottom of the page is
    # unreachable.
    for page in PAGES:
        btns[page].invoke()
        _pump(studio, 14)
        view = studio._pages[page]
        if not hasattr(view, "_parent_canvas"):
            continue
        host = studio._page_hosts.get(page)
        if host is None or not host.winfo_children():
            continue
        view._parent_canvas.yview_moveto(1.0)
        _pump(studio, 14)
        viewport_bottom = view.winfo_rooty() + view.winfo_height()
        deepest = 0
        for child in host.winfo_children():
            if child.winfo_ismapped():
                deepest = max(deepest,
                              child.winfo_rooty() + child.winfo_height())
        if deepest > viewport_bottom + 4:
            fails.append(f"{page}: scrolled to the end but the last block still "
                         f"sits {int(deepest - viewport_bottom)}px below the "
                         "viewport -- scrollregion is short")
        view._parent_canvas.yview_moveto(0.0)
        _pump(studio, 8)

    _cancel_pending(studio)
    try:
        studio.destroy()
    except Exception:  # noqa: BLE001
        pass

    if fails:
        print("PAGE AUDIT: %d problem(s)" % len(fails))
        for f in fails:
            print("  " + f)
        return 1
    print("PAGE AUDIT: clean -- one page on top and fully covering the stack "
          "through launch, every navigation, revisits, three resizes and four "
          "scroll positions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
