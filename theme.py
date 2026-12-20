"""JOJO Studio — the one design system.

Every colour, size, radius and space in the product comes from this file:
the desktop app, the first-run wizard, the web console and the buyer's key
guide. Before this existed the same product shipped three accent hues
(orange app, violet wizard, blue console), 64 colour literals and 18 font
sizes, and the "tokens" in app.py were referenced exactly once each — their
own definition line.

Why a module and not a JSON: the wizard and the console need the same values
in two different languages (Tk options and CSS), and a file someone hand
edits can drift from the code that reads it. The JSON theme customtkinter
loads is now generated from here (`write_nova_theme()`), so the defaults for
widgets that pass no colour cannot disagree with the tokens either.

The rules this system encodes, in one line each:
  depth comes from the surface ladder and soft borders, not heavy shadows;
  one primary action per screen, and coral earns it;
  four text levels, never two;
  navy, cream and coral carry the brand across every surface;
  every number is on a scale — if a value is not in the scale it is a bug.
"""

# ============================================================
# Surfaces — the ladder. A widget sits ON one of these, never
# between them. Canvas is the darkest; each step up is closer
# to the viewer.
# ============================================================
CANVAS = "#14213D"          # the window itself
SIDEBAR = "#101A30"         # the rail: deeper than the working canvas
SURFACE = "#1B2B49"         # cards
SURFACE_ALT = "#172640"     # the far edge of a layered card
RAISED = "#243753"          # inputs, chips, hovered rows
OVERLAY = "#2D4366"         # pressed, scrollbar hover, menus
HAIRLINE = "#344966"        # the quiet border in the product
HAIRLINE_STRONG = "#526987" # borders that must be seen (focus, dividers)

HOVER = "#213250"           # flat hover on a transparent row
SIDEBAR_HOVER = "#1A2944"   # hover inside the darker rail
SIDEBAR_ACTIVE = "#263B5C"  # the selected destination

# ============================================================
# Text — four levels. Anything that reads as a fifth grey is a
# mistake; the audit found 13 neutral values in use.
# ============================================================
INK = "#F4EDE0"             # titles, numbers, anything that leads
BODY = "#E5DDCF"            # running text, control labels
MUTED = "#B9C1CC"           # secondary lines, captions
FAINT = "#8999B1"           # eyebrows, timestamps, disabled, section caps

# ============================================================
# Brand + action
# ============================================================
ACCENT = "#FF6B5B"          # the brand mark, primary action, active nav
ACCENT_HOVER = "#FF8476"
ACCENT_PRESSED = "#E65346"
ACCENT_SOFT = "#FF968A"     # pill/stage text on a dark chip
ACCENT_BG = "#422B3A"
ACCENT_BORDER = "#7C4550"
ON_ACCENT = "#14213D"       # deep navy on coral for decisive contrast

PRIMARY = ACCENT
PRIMARY_HOVER = ACCENT_HOVER
PRIMARY_PRESSED = ACCENT_PRESSED
ON_PRIMARY = ON_ACCENT

# ============================================================
# Status — text on its own tinted ground. Never a bare hue on canvas.
# ============================================================
SUCCESS = "#79D6AC"
SUCCESS_BG = "#193C36"
SUCCESS_BORDER = "#2D6356"
WARNING = "#F0C36A"
WARNING_BG = "#443821"
WARNING_BORDER = "#705A32"
DANGER = "#FF8C82"
DANGER_BG = "#472D3C"
DANGER_HOVER = "#573444"
DANGER_BORDER = "#83505A"
INFO = "#8FB9F4"
INFO_BG = "#223C5B"
INFO_BORDER = "#3E6388"

DISABLED_BG = "#26344C"
DISABLED_TEXT = "#71819A"

# ============================================================
# Type. Tk cannot letter-space and cannot synthesise weights beyond
# normal/bold, so the scale is built from size + colour, and the
# "eyebrow" level buys its separation by being uppercase + FAINT.
# ============================================================
def _families():
    """(ui, mono) font names for the machine that is drawing this.

    The names used to be a Windows pair on every platform. Segoe UI and
    Consolas do not exist on a Mac, and Qt does not warn about a font it
    cannot find -- it quietly substitutes, so the interface the owner is
    paying for rendered in whatever the substitute happened to be, at
    Windows metrics, on the copy he sells for macOS.

    Arabic note: none of these faces carry a full Arabic range, and that is
    fine -- Qt/CoreText fall back glyph by glyph to the system's Arabic face.
    What matters is that the Latin UI font exists, so headings are not
    silently swapped.
    """
    import sys
    if sys.platform == "darwin":
        return "Helvetica Neue", "Menlo"
    if sys.platform == "win32":
        return "Segoe UI", "Consolas"
    return "DejaVu Sans", "DejaVu Sans Mono"


FONT_FAMILY, MONO_FAMILY = _families()

SIZE_DISPLAY = 28   # page title
SIZE_H1 = 18        # card header
SIZE_BODY = 13      # running text, control labels — the app's default
SIZE_SMALL = 12     # secondary lines
SIZE_CAPTION = 11   # hints, meta
SIZE_EYEBROW = 10   # uppercase section labels
SIZE_STAT = 32      # dashboard numbers

FONT_DISPLAY = (FONT_FAMILY, SIZE_DISPLAY, "bold")
FONT_H1 = (FONT_FAMILY, SIZE_H1, "bold")
FONT_BODY = (FONT_FAMILY, SIZE_BODY)
FONT_BODY_BOLD = (FONT_FAMILY, SIZE_BODY, "bold")
FONT_SMALL = (FONT_FAMILY, SIZE_SMALL)
FONT_SMALL_BOLD = (FONT_FAMILY, SIZE_SMALL, "bold")
FONT_CAPTION = (FONT_FAMILY, SIZE_CAPTION)
FONT_EYEBROW = (FONT_FAMILY, SIZE_EYEBROW, "bold")
FONT_STAT = (FONT_FAMILY, SIZE_STAT, "bold")
FONT_MONO = (MONO_FAMILY, 12)
FONT_MONO_SMALL = (MONO_FAMILY, 11)

# ============================================================
# Space — 4pt base grid. Nothing in the UI may use a number that is
# not on this ladder.
# ============================================================
S_2 = 2
S_4 = 4
S_8 = 8
S_12 = 12
S_16 = 16
S_20 = 20
S_24 = 24
S_32 = 32
S_40 = 40

CARD_PAD_X = 22
CARD_PAD_Y = 18
CARD_GAP = 16          # between cards in a column
ROW_GAP = 10           # between rows inside a card
PAGE_PAD_X = 36
PAGE_PAD_Y = 28

# Content is capped so a one-line API key does not stretch across a 1440px
# window. This is the difference between a form and a product.
CONTENT_MAX = 1000
FIELD_MAX = 460        # a text input sized to its content, not to the window
RAIL_W = 336           # right-hand column on two-column pages

SIDEBAR_WIDTH = 232
TOPBAR_H = 44
FOOTER_H = 32

# ============================================================
# Shape + size
# ============================================================
R_CTRL = 10            # buttons, inputs, chips
R_CARD = 18            # cards, panels
R_MODAL = 22           # dialogs, wizard
R_PILL = 999           # badges, status chips
R_CHIP = 8             # small square cells: the growth day strip

H_SM = 30
H_MD = 38
H_LG = 44
H_HERO = 52

WINDOW_MIN_W = 1080
WINDOW_MIN_H = 680

# ============================================================
# Deprecated aliases. app.py and its siblings reference these names
# from a previous generation; they stay pointed at the canonical
# values so nothing crashes while the call sites are converted, and
# tools/style_guard.py fails the build if a NEW one is written.
# ============================================================
BG_APP = CANVAS
BG_SIDEBAR = SIDEBAR
BG_CARD = SURFACE
BG_RAISED = RAISED
BORDER = HAIRLINE
BORDER_STRONG = HAIRLINE_STRONG
TEXT = INK
TEXT_MUTED = MUTED
TEXT_PLACEHOLDER = FAINT
NAV_ACTIVE_BG = SIDEBAR_ACTIVE
NAV_ACTIVE_TEXT = ACCENT_SOFT
SUCCESS_TEXT = SUCCESS
SUCCESS_BG = SUCCESS_BG
WARNING_TEXT = WARNING
WARNING_BG = WARNING_BG
ERROR_TEXT = DANGER
ERROR_BG = DANGER_BG
ERROR_BORDER = DANGER_BORDER
INFO_TEXT = INFO
INFO_BG = INFO_BG
RADIUS = R_CARD
SPACE_4, SPACE_8, SPACE_12 = S_4, S_8, S_12
SPACE_16, SPACE_24, SPACE_32 = S_16, S_24, S_32
FONT_TITLE = FONT_DISPLAY
FONT_H3 = FONT_H1
FONT_CAPTION_LEGACY = (FONT_FAMILY, 12.5)
FONT_BIG_NUMBER = FONT_STAT

BRAND = SUCCESS
NEON = ACCENT
NEON_DIM = ACCENT
JOJO_ACCENT = ACCENT
VIOLET = ACCENT
MAGENTA = ACCENT_SOFT
INK_TEXT = INK
MUTED_TEXT = MUTED
PANEL = RAISED
PILL_DIM = RAISED
LINE = HAIRLINE_STRONG
GLASS_BG = CANVAS
GLASS_CARD = RAISED
NIGHT_BG = CANVAS
NIGHT_CARD = RAISED
NIGHT_INSET = HAIRLINE

ALIASES = frozenset({
    "BG_APP", "BG_SIDEBAR", "BG_CARD", "BG_RAISED", "BORDER", "BORDER_STRONG",
    "TEXT", "TEXT_MUTED", "TEXT_PLACEHOLDER", "NAV_ACTIVE_BG", "NAV_ACTIVE_TEXT",
    "SUCCESS_TEXT", "WARNING_TEXT", "ERROR_TEXT", "ERROR_BG", "ERROR_BORDER",
    "INFO_TEXT",
    "RADIUS", "SPACE_4", "SPACE_8", "SPACE_12", "SPACE_16", "SPACE_24",
    "SPACE_32", "FONT_TITLE", "FONT_H3", "FONT_BIG_NUMBER", "BRAND", "NEON",
    "NEON_DIM", "JOJO_ACCENT", "VIOLET", "MAGENTA", "PANEL", "PILL_DIM",
    "LINE", "GLASS_BG", "GLASS_CARD", "NIGHT_BG", "NIGHT_CARD", "NIGHT_INSET",
})

SPACING = (S_2, S_4, S_8, S_12, S_16, S_20, S_24, S_32, S_40,
           CARD_PAD_X, CARD_PAD_Y, PAGE_PAD_X, PAGE_PAD_Y)
RADII = (R_CTRL, R_CARD, R_MODAL, R_PILL)
SIZES = (SIZE_EYEBROW, SIZE_CAPTION, SIZE_SMALL, SIZE_BODY, SIZE_H1,
         SIZE_DISPLAY, SIZE_STAT)
HEIGHTS = (H_SM, H_MD, H_LG, H_HERO)


def color_tokens():
    """Every colour, by name — used by the guard and by the console build."""
    out = {}
    for k, v in globals().items():
        if k.isupper() and isinstance(v, str) and v.startswith("#"):
            out[k] = v
    return out


def nova_theme_dict():
    """The customtkinter theme file, generated from these tokens.

    Widgets that pass no colour at all inherit from here. That used to be 40
    of 251 widgets rendering a hand-edited JSON with its own body size (13)
    and its own greys -- the mechanism that produced the mixed look.

    Shape matters: customtkinter reads a flat map of class name -> properties
    (no "widget" nesting), and app.py refuses the file if CTkFont is not a
    dict carrying "family". Getting this wrong does not warn, it silently
    boots the stock blue theme on every launch.
    """
    return {
        "CTk": {"fg_color": CANVAS},
        "CTkToplevel": {"fg_color": CANVAS},
        "CTkFrame": {"corner_radius": R_CARD, "border_width": 0,
                     "fg_color": SURFACE, "border_color": "transparent",
                     "top_color": SURFACE, "bottom_color": CANVAS},
        "CTkButton": {"corner_radius": R_CTRL, "border_width": 0,
                      "fg_color": RAISED, "hover_color": OVERLAY,
                      "border_color": "transparent", "text_color": INK,
                      "text_color_disabled": DISABLED_TEXT},
        "CTkLabel": {"corner_radius": 0, "bg_color": "transparent",
                     "text_color": BODY},
        "CTkEntry": {"corner_radius": R_CTRL, "border_width": 1,
                     "fg_color": CANVAS, "border_color": HAIRLINE,
                     "text_color": INK, "placeholder_text_color": FAINT},
        "CTkCheckBox": {"corner_radius": S_4, "border_width": 0,
                        "fg_color": ACCENT, "hover_color": ACCENT_HOVER,
                        "border_color": HAIRLINE_STRONG,
                        "checkmark_color": ON_ACCENT, "text_color": BODY,
                        "text_color_disabled": DISABLED_TEXT},
        "CTkSwitch": {"corner_radius": R_PILL, "border_width": 0,
                      "fg_color": CANVAS, "progress_color": ACCENT,
                      "button_color": INK, "thumb_color": INK,
                      "text_color": BODY,
                      "text_color_disabled": DISABLED_TEXT},
        "CTkRadioButton": {"corner_radius": R_PILL,
                           "border_width_checked": 0,
                           "border_width_unchecked": 2,
                           "fg_color": ACCENT,
                           "border_color": HAIRLINE_STRONG,
                           "hover_color": ACCENT_HOVER, "text_color": BODY,
                           "text_color_disabled": DISABLED_TEXT},
        "CTkProgressBar": {"corner_radius": R_PILL, "border_width": 0,
                           "fg_color": RAISED, "progress_color": ACCENT,
                           "border_color": "transparent"},
        "CTkSlider": {"corner_radius": R_PILL, "border_width": 0,
                      "fg_color": HAIRLINE, "progress_color": ACCENT,
                      "button_color": INK,
                      "button_hover_color": PRIMARY_HOVER},
        "CTkOptionMenu": {"corner_radius": R_CTRL, "border_width": 0,
                          "fg_color": RAISED, "button_color": RAISED,
                          "button_hover_color": OVERLAY, "text_color": INK,
                          "text_color_disabled": DISABLED_TEXT,
                          "dropdown_fg_color": SURFACE,
                          "dropdown_hover_color": HOVER,
                          "dropdown_text_color": INK,
                          "dropdown_text_color_disabled": DISABLED_TEXT},
        "CTkComboBox": {"corner_radius": R_CTRL, "border_width": 1,
                        "fg_color": RAISED, "border_color": HAIRLINE,
                        "button_color": RAISED,
                        "button_hover_color": OVERLAY, "text_color": INK,
                        "text_color_disabled": DISABLED_TEXT},
        "CTkScrollbar": {"corner_radius": R_PILL, "border_width": 0,
                         "fg_color": "transparent",
                         "button_color": HAIRLINE_STRONG,
                         "button_hover_color": OVERLAY,
                         "scrollbar_width": 10, "border_color": HAIRLINE},
        "CTkSegmentedButton": {"corner_radius": R_CTRL, "border_width": 1,
                               "fg_color": CANVAS,
                               "border_color": HAIRLINE,
                               "selected_color": RAISED,
                               "selected_hover_color": OVERLAY,
                               "unselected_color": CANVAS,
                               "unselected_hover_color": HOVER,
                               "text_color": INK,
                               "text_color_disabled": DISABLED_TEXT},
        "CTkTextbox": {"corner_radius": R_CTRL, "border_width": 1,
                       "fg_color": CANVAS, "border_color": HAIRLINE,
                       "text_color": BODY,
                       "scrollbar_button_color": HAIRLINE_STRONG,
                       "scrollbar_button_hover_color": OVERLAY},
        "CTkScrollableFrame": {"label_fg_color": SURFACE,
                               "label_text_color": INK},
        "DropdownMenu": {"fg_color": SURFACE, "hover_color": HOVER,
                         "text_color": INK,
                         "disabled_text_color": DISABLED_TEXT},
        "CTkFont": {"family": FONT_FAMILY, "size": SIZE_BODY,
                    "weight": "normal"},
    }


def _rgba(hex_color, alpha):
    """'#0B0D10' + 0.94 -> 'rgba(11,13,16,.94)'. CSS has no color-mix
    guarantee on the older Android browser the phone page runs on."""
    h = str(hex_color).lstrip("#")
    if len(h) != 6:
        h = "000000"
    return "rgba(%d,%d,%d,%s)" % (
        int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16),
        ("%.3f" % float(alpha)).rstrip("0").rstrip("."))


def css_vars():
    """:root{...} for the phone console, from the same tokens as the app.

    The launcher used to carry eight hex values in twelve copies of its own
    palette (#0B0B0E, #0A84FF) that no desktop screen ever used, so the page
    on the phone and the window on the PC looked like two products.
    """
    return (
        ":root{color-scheme:dark"
        ";--canvas:%s;--surface:%s;--raised:%s;--hover:%s;--overlay:%s"
        ";--line:%s;--line-strong:%s"
        ";--ink:%s;--body:%s;--muted:%s;--faint:%s"
        ";--accent:%s;--accent-hover:%s;--primary:%s;--on-primary:%s"
        ";--primary-hover:%s;--disabled:%s"
        ";--ok:%s;--bad:%s;--warn:%s;--info:%s"
        ";--ok-bg:%s;--bad-bg:%s;--warn-bg:%s;--info-bg:%s"
        ";--on-accent:%s"
        ";--scrim:%s;--glass:%s;--glass-strong:%s"
        ";--glow:%s;--grad:%s;--grad-rail:%s"
        ";--r-card:%dpx;--r-pill:%dpx;--r-ctrl:%dpx;--r-modal:%dpx"
        ";--gap:%dpx;--pad-x:%dpx;--pad-y:%dpx"
        ";--font:%s}" % (
            CANVAS, SURFACE, RAISED, HOVER, OVERLAY,
            HAIRLINE, HAIRLINE_STRONG,
            INK, BODY, MUTED, FAINT,
            ACCENT, ACCENT_HOVER, PRIMARY, ON_PRIMARY,
            PRIMARY_HOVER, DISABLED_TEXT,
            SUCCESS, DANGER, WARNING, INFO,
            SUCCESS_BG, DANGER_BG, WARNING_BG, INFO_BG,
            ON_ACCENT,
            _rgba(CANVAS, 0.94), _rgba(CANVAS, 0.6), _rgba(SURFACE, 0.55),
            _rgba(ACCENT, 0.10),
            "linear-gradient(135deg,%s,%s)" % (ACCENT, ACCENT_HOVER),
            "linear-gradient(90deg,%s,%s,%s)" % (ACCENT, ACCENT_HOVER, ACCENT),
            R_CARD, R_PILL, R_CTRL, R_MODAL,
            CARD_GAP, CARD_PAD_X, CARD_PAD_Y,
            "-apple-system,BlinkMacSystemFont,'%s',Roboto,Helvetica,Arial,"
            "sans-serif" % FONT_FAMILY))


def css_sheet():
    """The phone console's stylesheet, built from the tokens above.

    Every rule the launcher's pages use, in one place. A page that needs
    something extra appends it; a page may not carry its own palette.
    """
    return (
        "*{box-sizing:border-box}"
        "body{background:var(--canvas);color:var(--body);"
        "font-family:var(--font);margin:0;padding:20px 16px 56px;"
        "max-width:720px;margin-left:auto;margin-right:auto;"
        "font-size:16px;line-height:1.55;-webkit-font-smoothing:antialiased}"
        "h2{font-size:23px;font-weight:700;margin:10px 0 6px;"
        "letter-spacing:-.3px;color:var(--ink)}"
        "h3{color:var(--muted);margin:2px 0 10px;font-size:12px;"
        "font-weight:700;text-transform:uppercase;letter-spacing:1.3px}"
        "a{color:var(--accent)}"
        "small{color:var(--muted)}"
        "li{margin:9px 0}"
        ".sticky{position:sticky;top:0;background:var(--scrim);"
        "backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);"
        "padding:12px 0 10px;z-index:5;border-bottom:1px solid var(--line)}"
        ".card{background:var(--surface);border:1px solid var(--line);"
        "border-radius:var(--r-modal);padding:16px;margin:16px 0}"
        ".grid2{display:grid;grid-template-columns:1fr 1fr;gap:10px}"
        ".grid3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px}"
        "@media(max-width:480px){.grid3{grid-template-columns:1fr 1fr}}"
        "button{display:block;width:100%;margin:0;padding:6px 10px;"
        "font-family:var(--font);font-size:19px;font-weight:700;border:0;"
        "border-radius:14px;background:var(--primary);color:var(--on-primary);"
        "min-height:58px;touch-action:manipulation;cursor:pointer;"
        "letter-spacing:-.1px}"
        "button:hover{background:var(--primary-hover)}"
        "button:active{transform:scale(.985);opacity:.92}"
        "button:disabled{background:var(--overlay);color:var(--disabled);"
        "cursor:not-allowed;transform:none}"
        "button small{display:block;font-weight:400;font-size:14px;"
        "opacity:.8;margin-top:3px;color:inherit}"
        "button.ghost,button.nav{background:var(--raised);"
        "border:1px solid var(--line);color:var(--ink);font-weight:600}"
        "button.ghost{font-size:15px;min-height:52px}"
        "button.nav{font-size:14px;padding:12px 6px;min-height:56px}"
        "button.ghost:hover,button.nav:hover{background:var(--hover);"
        "border-color:var(--line-strong);color:var(--ink)}"
        "button.stop{background:var(--raised);border:1px solid var(--bad);"
        "color:var(--bad)}"
        "button.stop:hover{background:var(--bad-bg)}"
        ".cap{color:var(--muted);font-size:14px;margin:8px 2px 0;"
        "line-height:1.5}"
        "pre{background:var(--canvas);border:1px solid var(--line);"
        "padding:12px 14px;border-radius:12px;white-space:pre-wrap;"
        "font-size:13px;line-height:1.6;max-height:240px;overflow-y:auto;"
        "color:var(--body)}"
        ".result{background:var(--surface);border:1px solid var(--ok);"
        "padding:12px 14px;border-radius:14px;margin:10px 0}"
        ".result.bad{border-color:var(--bad)}"
        ".result.warn{border-color:var(--line-strong)}"
        ".tag{display:inline-block;background:var(--accent);"
        "color:var(--on-accent);border-radius:6px;padding:2px 8px;"
        "font-size:14px;margin-right:6px;font-weight:700}"
        ".tag.safe{background:var(--ok)}.tag.slow{background:var(--muted)}"
        ".pill{display:inline-block;border-radius:var(--r-pill);"
        "padding:5px 13px;font-size:13px;font-weight:700;"
        "margin:0 6px 6px 0;background:var(--raised);color:var(--muted)}"
        ".pill.idle{color:var(--ok)}.pill.busy{color:var(--accent)}"
        ".pill.lock{color:var(--bad)}"
        ".ok{color:var(--ok)}.warn{color:var(--warn)}"
        ".bad{color:var(--bad)}.say{color:var(--ink);font-style:italic}"
        "details.more{margin:16px 0}"
        "details.more summary{cursor:pointer;color:var(--accent);"
        "font-size:15px;font-weight:700;padding:14px 4px;min-height:48px;"
        "touch-action:manipulation;list-style:none}"
        "details.more summary::before{content:'+ ';font-weight:700}"
        "details.more[open] summary::before{content:'- '}"
        "input,select{width:100%;padding:13px 14px;margin:6px 0;"
        "font-family:var(--font);font-size:16px;border-radius:12px;"
        "border:1px solid var(--line);background:var(--canvas);"
        "color:var(--ink)}"
        "input:focus,select:focus{outline:2px solid var(--accent);"
        "outline-offset:1px;border-color:var(--accent)}"
        "table{width:100%;border-collapse:collapse;font-size:14px}"
        "td,th{padding:10px 8px;border-bottom:1px solid var(--line);"
        "text-align:left}"
        "th{color:var(--muted);font-size:12px;text-transform:uppercase;"
        "letter-spacing:.9px;font-weight:700}"
        ".strip{background:var(--surface);border:1px solid var(--line);"
        "border-radius:12px;padding:12px 14px;margin:12px 0;font-size:14px;"
        "line-height:1.55}"
        ".chips{margin:10px 0}"
        ".chips button{display:inline-block;width:auto;margin:4px 6px 4px 0;"
        "padding:10px 16px;font-size:14px;font-weight:600;min-height:44px;"
        "border:1px solid var(--line);border-radius:var(--r-pill);"
        "background:var(--raised);color:var(--ink)}"
        ".chips button.sel{background:var(--accent);border-color:var(--accent);"
        "color:var(--on-accent)}"
        ".roster{background:var(--surface);border:1px solid var(--line);"
        "border-radius:12px;padding:12px 14px;margin:12px 0;font-size:14px;"
        "line-height:1.65}"
        ".roster .who{font-weight:700;color:var(--ink)}"
        ".dot{color:var(--ok)}.idle{color:var(--muted)}"
        "canvas{width:100%;border:1px solid var(--line);border-radius:14px;"
        "background:var(--canvas);image-rendering:pixelated}"
        "code{font-size:15px;color:var(--ok);word-break:break-all;"
        "background:var(--raised);padding:8px 12px;border-radius:10px;"
        "display:inline-block;margin:6px 0}")


def write_nova_theme(path):
    """Regenerate assets/nova-theme.json. Returns True if it changed."""
    import json
    payload = json.dumps(nova_theme_dict(), indent=2) + "\n"
    try:
        current = open(path, encoding="utf-8").read()
    except OSError:
        current = None
    if current == payload:
        return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(payload)
    return True
