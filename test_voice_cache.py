"""The per-line audio cache: a spoken line is synthesised once, ever.

Why this exists: the free ElevenLabs tier allows one lane at a time
(a 3-lane pool came back 429 concurrent_limit_exceeded, measured
2026-11-03), so 8 Arabic lines cost ~83 s of wall clock. Every re-render
of the same script paid that again, and paid the billed character again.
These checks prove a repeat costs ~0 s, no API call and no quota, and
that a line is never replayed under the wrong voice or knobs.
"""
import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

FAILS = []


def check(name, ok, detail=""):
    print(f"  [{'ok' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""))
    if not ok:
        FAILS.append(name)


class FakeResp:
    def __init__(self, status=200, content=b""):
        self.status_code = status
        self.content = content
        self.text = ""


def main():
    import tts_engine as te

    tmp = tempfile.mkdtemp(prefix="voicecache_test_")
    os.environ["JOJO_VOICE_CACHE"] = os.path.join(tmp, "cache")
    os.environ["ELEVENLABS_API_KEY"] = "test-key-not-a-real-one"
    usage = os.path.join(tmp, "usage.json")
    te._eleven_usage_file = lambda: usage
    te._ELEVEN_VOICE_STICKY["vid"] = ""
    te._eleven_voice_id = lambda i: f"voice-{i}"
    te._eleven_pool = lambda: ["voice-0", "voice-1", "voice-2"]

    print("--- key law: what decides the bytes ---")
    a = te._voice_cache_key("eleven", "m", "mp3_44100_128", "st", "v0", "hello")
    b = te._voice_cache_key("eleven", "m", "mp3_44100_128", "st", "v0", "hello")
    check("same line, same key", a == b)
    for label, other in [
        ("text", te._voice_cache_key("eleven", "m", "mp3_44100_128", "st", "v0", "Hello")),
        ("voice", te._voice_cache_key("eleven", "m", "mp3_44100_128", "st", "v1", "hello")),
        ("model", te._voice_cache_key("eleven", "m2", "mp3_44100_128", "st", "v0", "hello")),
        ("format", te._voice_cache_key("eleven", "m", "mp3_44100_192", "st", "v0", "hello")),
        ("knobs", te._voice_cache_key("eleven", "m", "mp3_44100_128", "st0.9", "v0", "hello")),
        ("engine", te._voice_cache_key("edge", "m", "mp3_44100_128", "st", "v0", "hello")),
    ]:
        check(f"a change of {label} is a different line", a != other)
    check("key is one filename-safe token", len(a) == 40 and a.isalnum())

    print("--- get/put round trip ---")
    src = os.path.join(tmp, "fresh.mp3")
    with open(src, "wb") as f:
        f.write(b"x" * 4000)
    te._voice_cache_put(a, src)
    got = os.path.join(tmp, "again.mp3")
    check("hit replays the same bytes",
          te._voice_cache_get(a, got)
          and open(got, "rb").read() == b"x" * 4000)
    miss = os.path.join(tmp, "never.mp3")
    check("miss is False and writes no file",
          te._voice_cache_get("0" * 40, miss) is False and not os.path.exists(miss))
    bad = "1" * 40
    with open(os.path.join(te._voice_cache_dir(), bad + ".mp3"), "wb") as f:
        f.write(b"tri")
    check("a damaged entry is refused", te._voice_cache_get(bad, miss) is False)
    check("and removed so it cannot poison later",
          not os.path.exists(os.path.join(te._voice_cache_dir(), bad + ".mp3")))
    check("put refuses to bank a non-audio file",
          (te._voice_cache_put("2" * 40, src + ".nope"),
           not os.path.exists(os.path.join(te._voice_cache_dir(), "2" * 40 + ".mp3")))[1])

    print("--- interrupted banking keeps the old complete entry ---")
    import shutil as _sh_atomic
    atomic_key = "3" * 40
    old_src = os.path.join(tmp, "old.mp3")
    new_src = os.path.join(tmp, "new.mp3")
    open(old_src, "wb").write(b"o" * 4000)
    open(new_src, "wb").write(b"n" * 5000)
    te._voice_cache_put(atomic_key, old_src)
    final = os.path.join(te._voice_cache_dir(), atomic_key + ".mp3")
    real_copyfile = _sh_atomic.copyfile

    def _interrupted_copy(source, destination):
        with open(destination, "wb") as f:
            f.write(b"partial")
        raise OSError("simulated interrupted cache copy")

    _sh_atomic.copyfile = _interrupted_copy
    try:
        te._voice_cache_put(atomic_key, new_src)
    finally:
        _sh_atomic.copyfile = real_copyfile
    check("an interrupted copy preserves the previous complete bytes",
          open(final, "rb").read() == b"o" * 4000)
    check("the partial banking sibling is removed",
          not any(name.startswith("." + atomic_key)
                  for name in os.listdir(te._voice_cache_dir())))

    print("--- the cache is bounded ---")
    import time as _tm
    os.environ["JOJO_VOICE_CACHE"] = os.path.join(tmp, "cache2")
    _d = te._voice_cache_dir()
    for _i in range(6):
        _k = te._voice_cache_key("eleven", "m", "mp3", "st", f"v{_i}", f"line {_i}")
        _p = os.path.join(tmp, f"bank{_i}.mp3")
        with open(_p, "wb") as f:
            f.write(b"q" * 2000)
        te._voice_cache_put(_k, _p)
        _st = os.stat(os.path.join(_d, _k + ".mp3"))
        os.utime(os.path.join(_d, _k + ".mp3"),
                 (_tm.time() - (60 - _i), _st.st_mtime))
    check("everything is banked before the cap bites",
          len([f for f in os.listdir(_d) if f.endswith(".mp3")]) == 6,
          f"{len(os.listdir(_d))} files")
    te.VOICE_CACHE_MAX_BYTES = 8000
    te._voice_cache_prune(_d)
    _left = len([f for f in os.listdir(_d) if f.endswith(".mp3")])
    check("over the cap, the coldest lines go first", _left == 4, f"{_left} left")
    check("the most recently heard line survives",
          os.path.exists(os.path.join(
              _d, te._voice_cache_key("eleven", "m", "mp3", "st", "v5", "line 5")
              + ".mp3")))
    te.VOICE_CACHE_MAX_BYTES = 200 * 1024 * 1024

    print("--- eleven lane: one call per line, ever ---")
    calls = []

    class FakeRequests:
        @staticmethod
        def post(url, **kw):
            calls.append((url, kw))
            return FakeResp(200, b"y" * 5000)

    real_requests = sys.modules.get("requests")
    sys.modules["requests"] = FakeRequests
    try:
        line = "هل تحتاج مساعدة على موقعك؟"
        p1 = os.path.join(tmp, "line1.mp3")
        te.synth_eleven_line(line, p1, 0, 0)
        check("first pass spoke the line", len(calls) == 1 and os.path.exists(p1))
        p2 = os.path.join(tmp, "line1-retry.mp3")
        te.synth_eleven_line(line, p2, 0, 0)
        check("second pass cost no API call", len(calls) == 1)
        check("and produced identical audio",
              open(p1, "rb").read() == open(p2, "rb").read())
        import json as _j
        ledger = _j.load(open(usage, encoding="utf-8"))
        billed = sum(ledger.values())
        check("repeat charged no extra character", billed == len(line),
              f"ledger {billed} vs one line {len(line)}")
        # The cache is checked before the quota guard, so a script being
        # re-rendered after the month's chars are gone still speaks.
        month = list(ledger)[0]
        _j.dump({month: te.ELEVEN_FREE_MONTHLY}, open(usage, "w", encoding="utf-8"))
        try:
            te.synth_eleven_line(line, p2, 0, 0)
            check("a cached line survives a spent quota", len(calls) == 1)
        except RuntimeError as e:
            check("a cached line survives a spent quota", False, str(e)[:80])
        import json as _j2
        _j2.dump({month: 0}, open(usage, "w", encoding="utf-8"))
        te.synth_eleven_line("a different line entirely", p2, 1, 0)
        check("a new line still gets spoken", len(calls) == 2)
        # The arm, not the voice id it resolved to, decides the replay:
        # the id depends on what this key owns and the swap is remembered
        # only inside one process. A fresh render (sticky reset, the other
        # voice now speaking) must still cost nothing.
        te._ELEVEN_VOICE_STICKY["vid"] = ""
        te._eleven_voice_id = lambda i: "voice-9"
        te.synth_eleven_line(line, p2, 0, 0)
        check("a fresh process with a swapped-in voice still replays",
              len(calls) == 2, f"{len(calls)} calls")
        te._eleven_voice_id = lambda i: f"voice-{i}"
        p3 = os.path.join(tmp, "line-other-arm.mp3")
        te.synth_eleven_line(line, p3, 0, 1)
        check("a different arm is a different narrator, so it re-speaks",
              len(calls) == 3)
    finally:
        sys.modules["requests"] = real_requests

    print("--- edge lane: no double spend, backup never banked ---")
    spent = []

    class FakeCommunicate:
        def __init__(self, text, voice, rate=None, pitch=None, volume=None):
            spent.append((text, voice, rate, pitch, volume))

        async def save(self, path):
            with open(path, "wb") as f:
                f.write(b"z" * 3000)

    class FakeEdge:
        Communicate = FakeCommunicate

    real_edge = te.edge_tts
    te.edge_tts = FakeEdge
    try:
        e1 = os.path.join(tmp, "edge1.mp3")
        asyncio.run(te.synth_with_retry("Open a ticket.", "en-US-AvaNeural",
                                        "+0%", "+0Hz", "+0%", e1))
        check("first pass spoke it", len(spent) == 1)
        e2 = os.path.join(tmp, "edge2.mp3")
        asyncio.run(te.synth_with_retry("Open a ticket.", "en-US-AvaNeural",
                                        "+0%", "+0Hz", "+0%", e2))
        check("same line + same knobs = no second call", len(spent) == 1)
        asyncio.run(te.synth_with_retry("Open a ticket.", "en-US-AvaNeural",
                                        "+20%", "+0Hz", "+0%", e2))
        check("a new speaking rate is a different line", len(spent) == 2)

        # A dead endpoint falls back to gTTS; that backup audio must not
        # be banked under the edge key or every later render replays the
        # robotic fallback and never notices the endpoint came back.
        def _boom(self, path):
            raise TimeoutError("bing down")
        FakeCommunicate.save = _boom
        gt = []
        real_gtts = te._gtts_fallback
        te._gtts_fallback = lambda text, path, lang="en": (
            gt.append(text), open(path, "wb").write(b"w" * 3000))[0]
        try:
            asyncio.run(te.synth_with_retry("brand new line", "en-US-AvaNeural",
                                            "+0%", "+0Hz", "+0%", e2))
            check("fallback still delivers audio", os.path.getsize(e2) > 1000)
            k = te._voice_cache_key("edge", "en-US-AvaNeural", "mp3",
                                    "+0%|+0Hz|+0%", "brand new line")
            check("the backup voice is NOT banked as the real one",
                  not os.path.exists(os.path.join(te._voice_cache_dir(), k + ".mp3")))
        finally:
            te._gtts_fallback = real_gtts
    finally:
        te.edge_tts = real_edge

    print("--- kokoro lane: the local engine is cached too ---")
    # Kokoro is the engine this laptop falls back to, and it costs ~6 s of
    # CPU a line. A banked line must replay without waking the model, which
    # is proven here by swapping in a loader that raises if it is called.
    kk = te._voice_cache_key("kokoro", "af_heart", "mp3",
                             "speed=1.0|lang=en-us", "the same words again")
    with open(os.path.join(te._voice_cache_dir(), kk + ".mp3"), "wb") as f:
        f.write(b"y" * 4000)
    kout = os.path.join(tmp, "kokoro_replay.mp3")
    _real_model = te._kokoro_model

    def _no_model():
        raise RuntimeError("the cache missed and woke the model")

    te._kokoro_model = _no_model
    try:
        te.synth_kokoro_line("the same words again", kout, "af_heart")
        check("a banked kokoro line replays with no model loaded",
              os.path.exists(kout)
              and open(kout, "rb").read() == b"y" * 4000)
    except Exception as _eK:  # noqa: BLE001
        check("a banked kokoro line replays with no model loaded", False,
              str(_eK)[:70])
    finally:
        te._kokoro_model = _real_model
    check("a different sentence is a different line",
          te._voice_cache_key("kokoro", "af_heart", "mp3",
                              "speed=1.0|lang=en-us", "other words") != kk)
    check("a different kokoro voice is a different line",
          te._voice_cache_key("kokoro", "bf_female", "mp3",
                              "speed=1.0|lang=en-us",
                              "the same words again") != kk)

    print("--- xtts lane: deterministic local lines are cached ---")
    import types as _typesX
    fake_xtts = _typesX.ModuleType("jojo_voice")
    fake_xtts.MODEL_NAME = "tts_models/multilingual/multi-dataset/xtts_v2"
    artifact_identity = ["artifact-a"]
    fake_xtts.model_identity = lambda: artifact_identity[0]
    speaker = os.path.join(tmp, "jojo_ar_ref.wav")
    with open(speaker, "wb") as f:
        f.write(b"s" * 5000)
    fake_xtts.REF_AR = speaker
    xtts_calls = []

    def _fake_xtts(text, path, lang="ar"):
        xtts_calls.append((text, lang))
        with open(path, "wb") as f:
            f.write(text.encode("utf-8") + b"|" + lang.encode("utf-8")
                    + b"x" * 4000)

    fake_xtts.synth_xtts_line = _fake_xtts
    seeded = []
    cpu_state = ["cpu-before"]
    cuda_state = ["cuda-before"]

    def _cpu_seed(seed):
        seeded.append(("cpu", seed))
        cpu_state[0] = f"cpu-{seed}"

    class _FakeCudaX:
        @staticmethod
        def manual_seed_all(seed):
            seeded.append(("cuda", seed))
            cuda_state[0] = f"cuda-{seed}"

        @staticmethod
        def get_rng_state_all():
            return list(cuda_state)

        @staticmethod
        def set_rng_state_all(states):
            cuda_state[:] = states

    fake_torch = _typesX.ModuleType("torch")
    fake_torch.manual_seed = _cpu_seed
    fake_torch.get_rng_state = lambda: cpu_state[0]
    fake_torch.set_rng_state = lambda state: cpu_state.__setitem__(0, state)
    fake_torch.cuda = _FakeCudaX()
    real_xtts = sys.modules.get("jojo_voice")
    real_torch = sys.modules.get("torch")
    sys.modules["jojo_voice"] = fake_xtts
    sys.modules["torch"] = fake_torch
    try:
        x1 = os.path.join(tmp, "xtts1.mp3")
        x2 = os.path.join(tmp, "xtts2.mp3")
        line = "نفس الجملة"
        te.synth_xtts_line(line, x1, "ar", "xtts-arabic")
        te.synth_xtts_line(line, x2, "ar", "xtts-arabic")
        check("first xtts pass spoke the line",
              len(xtts_calls) == 1 and os.path.exists(x1))
        check("second identical xtts line is a cache hit",
              len(xtts_calls) == 1
              and open(x1, "rb").read() == open(x2, "rb").read())
        check("a hit does not perturb the deterministic RNG",
              seeded == [("cpu", 7), ("cuda", 7)]
              and cpu_state[0] == "cpu-before"
              and cuda_state[0] == "cuda-before", str(seeded))

        te.synth_xtts_line(line + ".", x2, "ar", "xtts-arabic")
        check("changed exact text is an xtts miss", len(xtts_calls) == 2)
        te.synth_xtts_line(line, x2, "en", "xtts-arabic")
        check("changed language is an xtts miss", len(xtts_calls) == 3)
        te.synth_xtts_line(line, x2, "ar", "xtts-arabic-other")
        check("changed voice id is an xtts miss", len(xtts_calls) == 4)

        # The dropdown id is not the whole speaker: REF_AR is the actual
        # conditioning input. Replacing it in place must invalidate audio.
        with open(speaker, "wb") as f:
            f.write(b"t" * 5000)
        te.synth_xtts_line(line, x2, "ar", "xtts-arabic")
        check("changed reference speaker is an xtts miss",
              len(xtts_calls) == 5)
        artifact_identity[0] = "artifact-b"
        te.synth_xtts_line(line, x2, "ar", "xtts-arabic")
        check("changed model artifact is an xtts miss", len(xtts_calls) == 6)

        def _fake_xtts_perturbs_rng(text, path, lang="ar"):
            xtts_calls.append((text, lang))
            if cpu_state[0] != "cpu-7" or cuda_state[0] != "cuda-7":
                raise AssertionError("XTTS miss was not deterministically seeded")
            cpu_state[0] = "cpu-perturbed"
            cuda_state[0] = "cuda-perturbed"
            with open(path, "wb") as f:
                f.write(b"r" * 4000)

        fake_xtts.synth_xtts_line = _fake_xtts_perturbs_rng
        te.synth_xtts_line("rng success", x2, "ar", "xtts-arabic")
        check("a deterministic miss restores CPU and CUDA RNG state",
              cpu_state[0] == "cpu-before" and cuda_state[0] == "cuda-before",
              f"{cpu_state[0]} {cuda_state[0]}")

        def _fake_xtts_failure(text, path, lang="ar"):
            xtts_calls.append((text, lang))
            cpu_state[0] = "cpu-perturbed"
            cuda_state[0] = "cuda-perturbed"
            # Large enough to pass the cache's size guard: a raised synth is
            # still a failure and must never be banked.
            with open(path, "wb") as f:
                f.write(b"partial" * 1000)
            raise RuntimeError("xtts test outage")

        fake_xtts.synth_xtts_line = _fake_xtts_failure
        failed_path = os.path.join(tmp, "xtts-failed.mp3")
        failed_key = te._xtts_cache_key("failure line", "ar",
                                        "xtts-arabic", fake_xtts)
        raised = ""
        before_failure = len(xtts_calls)
        try:
            te.synth_xtts_line("failure line", failed_path, "ar",
                               "xtts-arabic")
        except RuntimeError as e:
            raised = str(e)
        check("xtts failure still raises", raised == "xtts test outage",
              raised[:70])
        check("a failed miss also restores CPU and CUDA RNG state",
              cpu_state[0] == "cpu-before" and cuda_state[0] == "cuda-before")
        check("failed xtts audio is not banked",
              not os.path.exists(os.path.join(te._voice_cache_dir(),
                                              failed_key + ".mp3")))
        fake_xtts.synth_xtts_line = _fake_xtts
        te.synth_xtts_line("failure line", failed_path, "ar",
                           "xtts-arabic")
        check("a failed xtts line is retried, never replayed",
              len(xtts_calls) == before_failure + 2
              and os.path.getsize(failed_path) > 1000,
              f"{len(xtts_calls)} calls")

        artifact_identity[0] = ""
        before_unproven = len(xtts_calls)
        te.synth_xtts_line("unproven model", x2, "ar", "xtts-arabic")
        te.synth_xtts_line("unproven model", x2, "ar", "xtts-arabic")
        check("an unproven model identity disables reuse",
              te._xtts_cache_key("unproven model", "ar", "xtts-arabic",
                                 fake_xtts) == ""
              and len(xtts_calls) == before_unproven + 2)
        artifact_identity[0] = "artifact-b"
    finally:
        if real_xtts is None:
            sys.modules.pop("jojo_voice", None)
        else:
            sys.modules["jojo_voice"] = real_xtts
        if real_torch is None:
            sys.modules.pop("torch", None)
        else:
            sys.modules["torch"] = real_torch

    print("--- xtts identity comes from actual artifact files ---")
    import jojo_voice as _jv_real
    import types as _types_a
    artifact_root = os.path.join(tmp, "artifacts")
    artifact_dir = os.path.join(artifact_root,
                                _jv_real.MODEL_NAME.replace("/", "--"))
    os.makedirs(artifact_dir)
    artifact_files = {
        "model.pth": b"model-weights-a" * 200,
        "config.json": b'{"model":"xtts","temperature":0.75}',
        "vocab.json": b'{"tokens":{"a":1}}',
        "speakers_xtts.pth": b"speaker-table",
    }
    for name, data in artifact_files.items():
        open(os.path.join(artifact_dir, name), "wb").write(data)
    fake_loaded = _types_a.SimpleNamespace(manager=_types_a.SimpleNamespace(
        output_prefix=artifact_root))
    saved = (_jv_real._XTTS, _jv_real._ARTIFACT_OWNER,
             _jv_real._ARTIFACT_PATHS, _jv_real._ARTIFACT_SIGNATURE,
             _jv_real._ARTIFACT_DIGEST, _jv_real._ARTIFACT_LOADED_SIGNATURE,
             _jv_real._ARTIFACT_DISABLED, _jv_real._hash_artifact_files)

    def _reset_identity(owner):
        _jv_real._XTTS = owner
        _jv_real._ARTIFACT_OWNER = None
        _jv_real._ARTIFACT_PATHS = ()
        _jv_real._ARTIFACT_SIGNATURE = None
        _jv_real._ARTIFACT_DIGEST = ""
        _jv_real._ARTIFACT_LOADED_SIGNATURE = None
        _jv_real._ARTIFACT_DISABLED = False

    hash_calls = []
    real_hash = _jv_real._hash_artifact_files

    def _counting_hash(paths):
        hash_calls.append(tuple(paths))
        return real_hash(paths)

    _jv_real._hash_artifact_files = _counting_hash
    try:
        _reset_identity(fake_loaded)
        loaded_id = _jv_real.model_identity()
        repeated_id = _jv_real.model_identity()
        check("loaded model identity is memoized after one content hash",
              bool(loaded_id) and loaded_id == repeated_id and len(hash_calls) == 1,
              f"{len(hash_calls)} hashes")
        open(os.path.join(artifact_dir, "config.json"), "wb").write(
            b'{"model":"xtts","temperature":0.80}')
        check("changing files under a loaded model fails closed",
              _jv_real.model_identity() == "" and len(hash_calls) == 1)

        _reset_identity(None)
        _saved_td = sys.modules.get("TTS")
        _saved_tu = sys.modules.get("TTS.utils")
        _saved_tg = sys.modules.get("TTS.utils.generic_utils")
        _fake_tts = _types_a.ModuleType("TTS")
        _fake_utils = _types_a.ModuleType("TTS.utils")
        _fake_generic = _types_a.ModuleType("TTS.utils.generic_utils")
        _fake_generic.get_user_data_dir = lambda name: artifact_root
        _fake_tts.utils = _fake_utils
        _fake_utils.generic_utils = _fake_generic
        sys.modules["TTS"] = _fake_tts
        sys.modules["TTS.utils"] = _fake_utils
        sys.modules["TTS.utils.generic_utils"] = _fake_generic
        try:
            before_id = _jv_real.model_identity()
            open(os.path.join(artifact_dir, "model.pth"), "wb").write(
                b"model-weights-b" * 200)
            after_id = _jv_real.model_identity()
            check("changing the checkpoint before load changes identity",
                  bool(before_id) and bool(after_id) and before_id != after_id)
            os.remove(os.path.join(artifact_dir, "vocab.json"))
            check("a missing tokenizer artifact has no claimed identity",
                  _jv_real.model_identity() == "")
        finally:
            for _name, _module in (("TTS", _saved_td),
                                   ("TTS.utils", _saved_tu),
                                   ("TTS.utils.generic_utils", _saved_tg)):
                if _module is None:
                    sys.modules.pop(_name, None)
                else:
                    sys.modules[_name] = _module
    finally:
        (_jv_real._XTTS, _jv_real._ARTIFACT_OWNER,
         _jv_real._ARTIFACT_PATHS, _jv_real._ARTIFACT_SIGNATURE,
         _jv_real._ARTIFACT_DIGEST, _jv_real._ARTIFACT_LOADED_SIGNATURE,
         _jv_real._ARTIFACT_DISABLED, _jv_real._hash_artifact_files) = saved

    print()
    print("FAILURES: none — a spoken line is spoken once" if not FAILS
          else "FAILURES: " + ", ".join(FAILS))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
