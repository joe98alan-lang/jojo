"""Offline runtime smoke test: imports + exercises every engine.

py_compile can't catch NameError-class bugs (like a dropped import that
only explodes when the function runs). This does. No network needed.
Run:  python smoke_test.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

failures = []


def check(name, fn):
    try:
        fn()
        print("OK  ", name)
    except Exception as e:  # noqa: BLE001
        failures.append(name)
        print("FAIL", name, "->", str(e)[:200])


def t_content():
    from content_gen import ContentGenerator
    g = ContentGenerator("Finance")
    s = g.generate_script("AI Agency Blueprint")
    assert len(s) == 8 and all(x.get("text") and x.get("keyword") for x in s)
    assert g.generate_metadata("x")["title"]
    assert g._select_template("saas mvp software") in ("universal", "saas_mvp")


def t_tts_helpers():
    from tts_engine import (split_sentences, _shift_rate, _shift_pitch,
                            probe_audio_duration, synth_with_retry, ensure_silence_asset,
                            preview_voice, generate_audio, _concat_mp3s_ffmpeg)
    assert split_sentences("Hi. Yo.") == ["Hi.", "Yo."]
    assert _shift_rate("+8%", -2) == "+6%"
    assert _shift_pitch("+0Hz", -2) == "-2Hz"
    assert probe_audio_duration("nope.mp3") == 0.0
    for f in (synth_with_retry, ensure_silence_asset, preview_voice,
              generate_audio, _concat_mp3s_ffmpeg):
        assert callable(f)


def t_concat():
    from tts_engine import _concat_mp3s_ffmpeg, ensure_silence_asset
    ensure_silence_asset()
    from tts_engine import SILENCE_MP3
    out = os.path.join(BASE, "output", ".smoke_concat.mp3")
    _concat_mp3s_ffmpeg([SILENCE_MP3, SILENCE_MP3], out)
    assert os.path.getsize(out) > 1000
    os.remove(out)


def _ass_words(ass_path):
    """The words an ASS file actually paints, override tags stripped."""
    import re
    body = open(ass_path, encoding="utf-8").read()
    events = body.split("[Events]", 1)[-1]
    out = []
    for line in events.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        text = line.split(",", 9)[-1]
        out += re.sub(r"\{[^}]*\}", "", text).split()
    return " ".join(out).upper()


def t_captions():
    from video_engine import (render_caption_png, render_watermark_png,
                              compute_line_timings, create_video, probe_duration)
    out = os.path.join(BASE, "output", ".smoke_cap.png")
    render_caption_png("Stop trying to make MONEY now", out)
    assert os.path.exists(out)
    os.remove(out)
    # The handle comes from the channel registry, not a literal typed in here:
    # a smoke test that stamps its own brand cannot notice the render lane
    # stamping someone else's.
    try:
        from channels import channel_handle as _chH
        _wm = _chH("main")
    except Exception:  # noqa: BLE001
        from content_gen import BRAND_HANDLE as _wm
    assert _wm, "no watermark handle to render"
    render_watermark_png(_wm, out)
    assert os.path.exists(out)
    os.remove(out)
    script = [{"text": "a b c", "section": "hook"}]
    assert abs(sum(compute_line_timings(9.0, script)) - 9.0) < 0.01
    # 2026-12-15: this step asserted only that a PNG appeared, which is how the
    # caption renderer that ships kept DROPPING SPOKEN WORDS for months. The
    # live path is render_captions_ass (video_engine.py:1050), and its old
    # `textwrap.wrap(text, 22)[:6]` lost 4 words of a 30-word line -- measured
    # on the real .ass, not read off the source. Words are the verdict here.
    _long = ("THE ONE SETTING EVERY STUDENT CHANGES ON A BRAND NEW LAPTOP THAT "
             "COSTS YOU THE ENTIRE BATTERY LIFE IN SIX MONTHS AND HERE IS "
             "EXACTLY WHAT TO TURN ON FIRST")
    _ass = os.path.join(BASE, "output", ".smoke_cap.ass")

    def _ass_keeps_every_word(path, text):
        drawn = _ass_words(path).split()
        want = text.upper().split()
        return all(drawn.count(w) >= want.count(w) for w in set(want))

    try:
        import video_engine as _ve
        _ve.render_captions_ass([{"text": _long, "section": "hook"}], [4.0],
                                _ass, watermark=None)
        assert _ass_keeps_every_word(_ass, _long), (
            f"live caption path dropped words from a "
            f"{len(_long.split())}-word line")
        _lines, _fs, _lh = _ve._latin_caption_layout(_long.upper())
        assert len(_lines) * _lh <= 6 * 82 + 24, (
            f"caption block {len(_lines) * _lh}px leaves the "
            f"{6 * 82}px band")
        assert 40 <= _fs <= 64, f"caption font {_fs} outside the legible range"
        # PLANTED: the old truncation must not survive this tooth.
        _real_wrap = _ve.textwrap.wrap
        _ve.textwrap = type("T", (), {"wrap": staticmethod(
            lambda t, *a, **k: _real_wrap(t, *a, **k)[:6]),
            "fill": staticmethod(_ve.textwrap.fill)})
        _ve.render_captions_ass([{"text": _long, "section": "hook"}], [4.0],
                                _ass, watermark=None)
        assert not _ass_keeps_every_word(_ass, _long), (
            "PLANTED FAILURE NOT CAUGHT: a [:6]-truncating renderer still "
            "looks complete to this tooth")
    finally:
        _ve.textwrap = __import__("textwrap")
        if os.path.exists(_ass):
            os.remove(_ass)

    # B54, tightened 2026-12-15. This line used to read
    # `assert probe_duration("nope.mp4") == 8.0`, which asserted the OPPOSITE of
    # the house rule: an unmeasurable file invented a duration and every caller
    # that trusted it cut captions against a number no file ever reported. The
    # probe now refuses, and the two internal callers that could have crashed
    # degrade on their own -- _cut_cached returns a cache miss, cut_shorts keeps
    # its "never raises" contract inside its own try. validate_demonstrations
    # lets it through on purpose: media that cannot be measured is not media.
    try:
        probe_duration("nope.mp4")
        raise AssertionError("probe_duration invented a duration for a "
                            "file that does not exist")
    except RuntimeError:
        pass
    assert callable(create_video)


def t_sound():
    import shutil
    from sound_engine import SoundEngine
    from tts_engine import SILENCE_MP3
    se = SoundEngine("business")
    assert os.path.exists(se.get_music_track())
    assert os.path.exists(se.get_sfx("whoosh"))
    script = [{"text": "make money now", "section": "hook"},
              {"text": "here is how", "section": "step"}]
    out = os.path.join(BASE, "output", ".smoke_mix.mp3")
    se.mix_audio(SILENCE_MP3, out, script, 0.12, 0.2, [0.15, 0.15])
    assert os.path.getsize(out) > 1000
    os.remove(out)
    shutil.rmtree(os.path.join(BASE, "output", ".captions"),
                  ignore_errors=True)


def t_meta():
    from upload_engine import (connection_status, _client_hint, _granted_scopes,
                               get_credentials, get_authenticated_service,
                               upload_video, import_secrets, disconnect)
    for f in (connection_status, _client_hint, _granted_scopes,
              get_credentials, get_authenticated_service,
              upload_video, import_secrets, disconnect):
        assert callable(f)
    from unittest.mock import patch
    from connection_checks import ProbeResult
    # Runtime wiring only: never touch saved credentials or the network.
    import upload_engine
    with patch.object(upload_engine, "connection_status",
                      return_value=ProbeResult("youtube", "login-needed")):
        assert isinstance(upload_engine.connection_status(), ProbeResult)
    # relevance: anchored queries + QA inspector on a real cached clip
    from image_engine import VideoSourcingSystem
    _s = VideoSourcingSystem(os.path.join(BASE, "assets", "videos"))
    _spec, _gen = _s.build_queries("muscle growth", [], "how to grow biceps",
                                   "fitness")
    assert _spec[1] == "muscle growth fitness", _spec
    import glob as _glob
    from qa_engine import check_cut, check_final_audio
    _clips = sorted(_glob.glob(os.path.join(BASE, "assets", "videos", "*.mp4")))
    if _clips:
        # Live pool grows every render: judge the first few until one is
        # clean (proves the inspector works on real footage without
        # coupling the test to whichever file sorts first today).
        _clean = [c for c in _clips[:20] if check_cut(c, 2.0) == []]
        assert _clean, "no clean clip in first 20 — pool genuinely dark?"
    else:
        # Fresh install, empty pool: QA path is covered online by
        # test_video.py; here we only prove the inspector loads.
        assert callable(check_cut)
    assert callable(check_final_audio)
    from thumbnail_engine import render_thumbnail, punchy_title, grab_frame
    assert punchy_title("The AI Agency Blueprint 2026: $0-$10k/Mo")
    assert callable(render_thumbnail) and callable(grab_frame)
    from scout_engine import scout, scout_with_evidence
    assert callable(scout) and callable(scout_with_evidence)
    from niche_views import fetch_niche_views, match_views
    assert callable(fetch_niche_views) and callable(match_views)
    from visual_matcher import available, score_images
    assert callable(available) and callable(score_images)
    from analytics_engine import fetch_stats, report_text
    assert callable(fetch_stats) and callable(report_text)
    from reels_engine import post_reel, status
    assert callable(post_reel) and callable(status)
    # Speak-smart: symbols become words for ears, stay for eyes.
    from tts_engine import speak_words
    assert speak_words("50 dollars / 5 hours").strip() == "fifty dollars per five hours"
    assert speak_words("The ROI wins").strip() == "The R, O, I, wins"
    import health
    with patch.object(health, "run_all", return_value=[]):
        assert isinstance(health.run_all(), list)
    import app  # noqa: F401
    assert hasattr(app, "notify") and hasattr(app.Studio, "run_pipeline")


def t_palette():
    # A widget that falls back to the library's own blue is invisible to a
    # grep for hex literals, so the only proof is reading the live tree.
    from test_palette import off_palette
    findings = off_palette()
    if findings is None:
        print("   (palette: skipped, no display)")
        return
    assert not findings, "off-palette widgets: " + ", ".join(
        "%s/%s/%s=%s x%d" % (w, c, p, col, n)
        for (w, c, p, col), n in sorted(findings.items()))


for name, fn in [("content", t_content), ("tts-helpers", t_tts_helpers),
                 ("concat", t_concat), ("captions", t_captions),
                 ("sound-mix", t_sound), ("wiring", t_meta),
                 ("palette", t_palette)]:
    check(name, fn)

print("FAILURES:", failures if failures else "none — all green")
sys.exit(1 if failures else 0)
