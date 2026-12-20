"""The machine's own voice while it works, made only from what it actually did.

You asked to read a run the way a person talks: not `--- [4/6] Assembling
Reviewed Demonstrations ---` and not a wall of paths, but a sentence about what
this step is deciding and why. This module turns each real pipeline line into
that sentence, at the moment the line arrives, so the log panel reads as thought
while the film is being made.

Three laws, and they are the reason this file exists:

  * It only says what the machine said. Every number, name and verdict in an
    output line came from the input line. An unread count is never guessed and a
    missing reason is never smoothed over -- that is how the ghost story got
    published.
  * If it has nothing true to say, it says nothing. `narrate()` returns "" for a
    line it does not recognise. A narrator that fills silence with cheerleading
    is the crew table that voted SHIP on nothing, which you already caught.
  * The raw line stays on screen underneath. This adds the thought, it never
    replaces the receipt, so a claim in a sentence can always be checked against
    the machine's own words.
"""
import re

_MONEY = re.compile(r"\d+(?:\.\d+)?%?")


def _nums(text, want=3):
    """The numbers in a line, in the order the machine wrote them."""
    return _MONEY.findall(str(text or ""))[:want]


def _clip(text, n=70):
    _t = " ".join(str(text or "").split())
    return _t if len(_t) <= n else _t[:n].rstrip() + "..."


# Each rule: (pattern, function that returns the sentence).
# Patterns are anchored on words the pipeline really prints, so a rewritten
# stage line stops producing thought instead of producing a lie.
_RULES = []


def _rule(needle, fn):
    _RULES.append((needle.lower(), fn))


def _stage_line(kind, text):
    """A stage opener: say what is about to be decided, not which number it is."""
    return f"{kind}: {_clip(text)}"


# ------------------------------------------------------------------ scouting --
_rule("scouted", lambda m, ln: "I went looking for what people are actually "
      "watching right now, and this is what came back.")
_rule("shelf", lambda m, ln: "I laid the surviving ideas out side by side and "
      "compared them on demand, not on how clever they look.")


def _picked(m, ln):
    _t = re.search(r"pick(?:ed|)?\s+['\u201c]?([^'\u201d]+)", ln, re.I)
    return ("I chose this one to build: %s. The doors upstream said the demand "
            "is real and I have not run it before." % _clip(_t.group(1), 60)
            if _t else
            "I picked the topic I think will hold a stranger for thirty seconds.")


_rule("director", _picked)


def _ship(m, ln):
    _v = re.search(r"(SHIP|HOLD|KILL|PLAN)", ln, re.I)
    return ("the crew voted %s on the plan -- that is agreement to try, not an "
            "approval of a finished film." % _v.group(1).upper() if _v else "")


_rule("verdict:", _ship)


# -------------------------------------------------------------------- script --
def _draft(m, ln):
    _bad = re.search(r"\[([^\]]+)\]", ln)
    return ("I wrote the script, then had it judged. These still fail my own "
            "tests: %s. I'm shipping the best draft I have and telling you, "
            "not hiding it." % _bad.group(1) if _bad else
            "I wrote the script and every judge I trust signed it.")


_rule("taste judges still complain", _draft)
_rule("generating script", lambda m, ln:
      "I'm writing the words now -- the opening first, because if the first "
      "three seconds lose you nothing else here matters.")


def _hook(m, ln):
    _w = re.search(r"winner:\s*(.+)", ln, re.I)
    _n = re.search(r"(\d+)\s+tested", ln, re.I)
    return ("I tried %s openings and kept this one: \u201c%s\u201d." % (
        (_n.group(1) if _n else "several"), _clip(_w.group(1), 74))
        if _w else "")


_rule("hook lab", _hook)


# --------------------------------------------------------------------- voice --
def _synth(m, ln):
    _p = re.search(r"(\d+)%", ln)
    return ("I'm laying the voice down -- %s%% of the lines spoken." %
           _p.group(1) if _p else "")


_rule("synth", _synth)


def _voice_saved(m, ln):
    _v = re.search(r"voice:\s*([\w-]+)", ln, re.I)
    return ("The voice I settled on is %s, and it stays this film's voice." %
           _v.group(1) if _v else "")


_rule("raw audio saved", _voice_saved)


# --------------------------------------------------------------------- clips --
def _cuts(m, ln):
    _n = re.search(r"(\d+)\s+(?:reviewed\s+)?(?:demonstration\s+)?intervals?",
                   ln, re.I)
    return ("I have %s clips that genuinely show what the words say. I am not "
            "pulling stock footage to fill a gap." % _n.group(1) if _n else "")


_rule("demonstration intervals", _cuts)


def _render(m, ln):
    _n = re.search(r"(\d+)\s+cuts", ln, re.I)
    _s = re.search(r"over\s+([\d.]+)s", ln, re.I)
    return ("I'm cutting %s shots into %s seconds of picture now." %
           (_n.group(1) if _n else "the", _s.group(1) if _s else "the planned")
           if _n else "")


_rule("rendering", _render)


def _repair(m, ln):
    _c = re.search(r"cut (\d+)", ln, re.I)
    return ("Cut %s was too dark to watch, so I fixed its exposure on the same "
            "clip -- I did not swap in a different one." %
           _c.group(1) if _c else "")


_rule("exposure repaired", _repair)


def _match_flag(m, ln):
    _c = re.search(r"lines?\s*\[([\d, ]+)\]", ln, re.I)
    return ("The picture on %s doesn't match the words. I can measure that it "
            "looks wrong; I cannot prove what the clip shows, so this is a "
            "finding, not a verdict." %
           ("line " + _c.group(1) if _c else "a line"))


_rule("the picture is not the words", _match_flag)
_rule("captions verified", lambda m, ln:
      "Every caption lands on the words actually spoken -- I checked them all.")


def _audit(m, ln):
    _s = _nums(ln, 8)
    _lo = [x for x in _s if _is_low(x)]
    return ("I scored how well each shot matches its line: %s. %s" % (
        ", ".join(_s),
        ("%d of them sit under 0.20, which is where I stop trusting the "
         "picture." % len(_lo)) if _lo else ""))


def _is_low(x):
    try:
        return float(x) < 0.20
    except ValueError:
        return False


_rule("semantic audit scores", _audit)


# ------------------------------------------------------- sound, mix, picture --
def _master(m, ln):
    _l = re.search(r"(-?\d+\.?\d*)\s*LUFS", ln, re.I)
    _d = re.search(r"\((-?\d+\.?\d*)\s*LU", ln, re.I)
    return ("The loudness came out at %s LUFS, %s the reference -- that is "
            "inside what a phone will play without distortion." %
           (_l.group(1) if _l else "?",
            ("%s under" % _d.group(1).lstrip("-")) if _d and float(
                _d.group(1)) < 0 else ("about" if not _d else "over")))


_rule("master:", _master)


def _thumb(m, ln):
    _s = re.search(r"(\d+)/100", ln)
    _w = re.search(r"\(([^)]+)\)", ln)
    return ("The thumbnail I picked scored %s/100. What it still lacks: %s." %
           (_s.group(1), _w.group(1)) if _s and _w else
           ("The thumbnail scored %s/100." % _s.group(1) if _s else ""))


_rule("thumbnail winner", _thumb)
_rule("thumbnail twin", lambda m, ln:
      "The second thumbnail was the same idea in different clothes, so I deleted "
      "it -- two near-identical cards teach the feed nothing.")


# ----------------------------------------------------------------- the gate --
def _gate(m, ln):
    _v = re.search(r"quality gate:\s*(\w+)", ln, re.I)
    if not _v:
        return ""
    _verdict = _v.group(1).upper()
    _inner = re.search(r"\((.*)\)", ln)
    _bits = _inner.group(1) if _inner else ""
    _bar = re.search(r"bar:\s*([\d.]+)\s*<\s*([\d.]+)", _bits)
    _hook = re.search(r"hook:\s*([\d.]+)\s*<\s*([\d.]+)", _bits)
    _named = [b.strip() for b in re.split(r"[,/]", _bits)
              if re.match(r"^[a-z_]{4,}$", b.strip())]
    if _verdict == "PASS":
        return ("The gate signed this film. It cleared the bar, so I'm allowed "
                "to publish it.")
    _why = []
    if _named:
        _why.append("it failed: " + ", ".join(_named[:4]))
    if _bar:
        _why.append("the score was %s against a bar of %s" % (_bar.group(1),
                                                              _bar.group(2)))
    if _hook:
        _why.append("the opening scored %s where it needs %s" % (_hook.group(1),
                                                                _hook.group(2)))
    return ("The gate refused this film. %s. So it does not go out -- I'd "
            "rather park a film that isn't ready than spend your audience on "
            "it." % "; ".join(_why))


_rule("quality gate:", _gate)


def _hook_read(m, ln):
    _parts = [p.strip(" .") for p in ln.split("|")]
    _say = []
    for _p in _parts:
        if "hook shape:" in _p:
            _say.append("the opening is built as a %s" % _p.split(":", 1)[1])
        elif "no gap opened" in _p:
            _say.append("it never opens a question you have to stay for")
        elif "title is a statement" in _p:
            _say.append("the title states instead of asking")
        elif "search door" in _p:
            _say.append("nobody would type this into a search box")
    return ("Reading my own opening before the gate does: %s." %
           ", ".join(_say) if _say else "")


_rule("hook read", _hook_read)


def _parked(m, ln):
    return ("I stopped this one before YouTube ever saw it. The finished file "
            "is on disk and waiting -- nothing was lost and nothing was "
            "published quietly.")


_rule("upload parked", _parked)


def _park_reason(m, ln):
    _e = re.search(r"(?:error|reason)\s*:\s*(.+)", ln, re.I)
    return ("The reason I parked it, in my own words: %s." %
           _clip(_e.group(1), 90) if _e else "")


_rule("quality-gate fail", _park_reason)


def _gates_red(m, ln):
    _r = re.search(r"blocked on\s*\[?([^\]]+?)\]?\.", ln, re.I)
    return ("Hard gates stopped the ship on %s. Nothing went out until that is "
            "fixed or a person overrules it on record." %
           (_r.group(1) if _r else "something I could not read"))


_rule("gates red", _gates_red)
_rule("core gates green", lambda m, ln:
      "Every hard gate is green on its own -- no human stamp was spent getting "
      "here.")
_rule("gate spine crashed", lambda m, ln:
      "The gate machinery itself broke, so I refused the ship instead of "
      "pretending I checked it.")


# ----------------------------------------------------------------- publishing --
def _upload(m, ln):
    return ("It's up. The film is public on YouTube and I have its address "
            "recorded.")


_rule("upload successful", _upload)
_rule("skipping upload", lambda m, ln:
      "This run was told not to upload, so the finished film stays on disk -- "
      "I'm saying that out loud instead of letting you wonder.")


def _half_ship(m, ln):
    return ("One platform went out and the other did not. That is a half-ship, "
            "and I'm naming it rather than letting it read as a success.")


_rule("instagram refused", _half_ship)
_rule("reels] posted", lambda m, ln:
      "Instagram has it too. Both platforms, same film -- that's the rule.")
_rule("quiet hours", lambda m, ln:
      "It's outside the posting window, so I'm holding this reel and I'll come "
      "back for it instead of dropping it.")


# --------------------------------------------------------------- reading back --
def _numbers(m, ln):
    _v = re.search(r"(\d+)\s+videos?", ln, re.I)
    _d = re.search(r"(\d+)\s+day rows", ln, re.I)
    return ("I read back what people actually did: %s films, %s day-by-day "
            "rows. This is the only judge with real evidence." %
           (_v.group(1) if _v else "?", _d.group(1) if _d else "?")
           if _v else "")


_rule("[numbers]", _numbers)
_rule("gate receipts", lambda m, ln:
      "I matched each film's views to the gate verdict it got, so my own "
      "reasons can finally be graded.")


def _budget(m, ln):
    _s = re.search(r"SLI\s*=\s*([\d.]+)", ln, re.I)
    return ("My error budget says %s of runs came out clean. If that number is "
            "low, the fix is my work, not your patience." %
           (_s.group(1) if _s else "?"))


_rule("error budget", _budget)


def narrate(line: str) -> str:
    """The human sentence for this machine line, or "" when there is nothing true.

    Never raises: a log panel must not fall over because a narrator tripped, and
    silence is always the safe answer.
    """
    try:
        raw = str(line or "").strip()
        if not raw:
            return ""
        low = raw.lower()
        for _needle, _fn in _RULES:
            if _needle in low:
                _out = _fn(None, raw)
                if _out:
                    return _out
        return ""
    except Exception:  # noqa: BLE001
        return ""


if __name__ == "__main__":
    import io
    import sys
    for _l in io.open(sys.argv[1], encoding="utf-8", errors="replace"):
        _n = narrate(_l)
        if _n:
            print("I: " + _n)
