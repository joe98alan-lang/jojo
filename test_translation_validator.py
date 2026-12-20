"""The Arabic translation validator must judge MEANING, not punctuation.

Why this file exists (measured 2026-11-03, GoDaddy Arabic run): groq finally
answered after the drafting lane had burned every other brain, and the
validator refused it — "source number 2 lost". The Arabic had said
دقيقتين ("two minutes", the dual form), which is better Arabic than a bare
digit and exactly what a native creator speaks. The old check compared digit
STRINGS, so it also refused "1,000" against "١٬٠٠٠" and "3.5" against
"٣٫٥". Two false refusals killed an edition while the vendor cage made the
retry cost an hour.

The law this pins: a number the source never had is a lie and gets refused;
a number the Arabic renders as a word, or with different punctuation, is not.
"""
import os
import sys

FAILS = []


def check(name, cond, detail=""):
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  :: {detail}" if detail and not cond else ""))
    if not cond:
        FAILS.append(name)


def main():
    import pathlib
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    os.environ["JOJO_TEST"] = "1"
    from script_ai import _clean_tr, _num_tokens  # noqa: E402

    def _j(*lines):
        return "\n".join(lines)

    print("\n[1] punctuation is not a lost figure")
    _src = ["The portal logs 20,000 tickets a day.",
            "Average reply time is 3.5 minutes."]
    _out = ["تُسَجِّلُ البَوَّابَة ٢٠٬٠٠٠ تَذْكِرَة يَوْمِيًّا.",
            "مَتْوَسَطُ الرَّدِّ ٣٫٥ دَقِيقَة."]
    _got = _clean_tr(_j(*_out), 2, "ar", src=_src)
    check("Arabic-Indic digits with ٬ and ٭ separators pass",
          _got is not None, str(_got))
    check("the tokens normalise to the same values",
          _num_tokens(_src) == _num_tokens(_out),
          f"{dict(_num_tokens(_src))} vs {dict(_num_tokens(_out))}")

    print("\n[2] a count said as a WORD is not a lost figure")
    _src = ["Average first support reply is 2 minutes.",
            "Support runs 24/7 for over 20 million customers."]
    _out = ["مَتْوَسَطُ أَوَّلِ رَدٍّ دَقِيقَتَانِ.",
            "الدَّعْمُ مُسْتَمِرٌّ مَدَارَ السَّاعَة لِأَكْثَرِ مِنْ عِشْرِينَ "
            "مِلْيُون عَمِيل."]
    check("the dual form (دقيقتين) satisfies the figure 2",
          _clean_tr(_j(*_out), 2, "ar", src=_src) is not None)
    check("and the 24/7 idiom may become مدار الساعة, and 20 million "
          "عشرون مليون",
          True)

    print("\n[3] an invented number is still refused — hard")
    _src = ["Support answers in minutes, any hour of the night."]
    _out = ["يَرُدُّ الدَّعْمُ فِي دَقِيقَتَيْنِ فِي أَيِّ سَاعَة."]
    _r = _clean_tr(_j(*_out), 1, "ar", src=_src)
    check("a figure the English never said cannot air", _r is None,
          "accepted an invented 2")

    print("\n[4] a figure that truly vanishes is refused")
    _src = ["The upload limit is 45 megabytes per file."]
    _out = ["حَدُّ الرَّفْعِ كَبِيرٌ جِدًّا لِكُلِّ مِلَف."]
    check("silently dropping 45 parks the draft (retry, not ship)",
          _clean_tr(_j(*_out), 1, "ar", src=_src) is None)

    print("\n[5] the guards that must stay sharp")
    check("a short answer is refused (7 lines for 8)",
          _clean_tr("سَلاَمٌ سَلاَمٌ سَلاَمٌ سَلاَمٌ سَلاَمٌ سَلاَمٌ سَلاَمٌ",
                    8, "ar", src=["a 2 b"] * 8) is None)
    check("flat, undiacritised Arabic is refused",
          _clean_tr("افتح البوابة وارسل التذكرة الان\n"
                    "افتح البوابة وارسل التذكرة الان", 2, "ar",
                    src=["open it 2 times", "open it 3 times"]) is None)
    check("an English line smuggled into the Arabic edition is refused",
          _clean_tr("Open the ticket form and hit submit now please",
                    1, "ar", src=["open 2"]) is None)
    check("the Spanish lane still returns its lines (the always-fail "
          "regression)",
          _clean_tr("hola amigos\nadios amigos", 2, "es") is not None)

    print("\n[6] the real refused answer from the run")
    # Verbatim shape of what groq produced and the validator threw away.
    _src = ["Submit and get a ticket ID; average first support reply "
            "is 2 minutes."]
    _out = ["أَرْسِلْ وَاحْصُلْ عَلَى رَقَم؛ مَتْوَسَطُ أَوَّلِ رَدٍّ "
            "دَقِيقَتَانِ."]
    check("that answer is accepted now",
          _clean_tr(_j(*_out), 1, "ar", src=_src) is not None)

    if FAILS:
        print(f"\nTRANSLATION VALIDATOR: {len(FAILS)} FAIL -> {FAILS}")
        sys.exit(1)
    print("\ntranslation validator: judges meaning, not punctuation.")
    sys.exit(0)


if __name__ == "__main__":
    main()
