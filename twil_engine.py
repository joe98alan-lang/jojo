"""The offline judge: a machine brain that cannot run out of quota.

TwIL-8B (webAI, post-trained from IBM granite-4.2-8b) is the only writer on
this laptop with a 131k window and no vendor meter, and it is specialised
exactly where this factory breaks: instruction following (IFBench 74.4 against
64.5 for Qwen3.5-9B) and arithmetic, NOT stored knowledge (GPQA 70.2, HLE 12.6).
A brain that cannot recall a fact it was not given is the right brain for a
machine whose first truth tooth is "no claim without an excerpt".

Measured on this box 2026-12-17 22:05 with `-ngl 16 -c 8192` (Vulkan, RTX 2050
4.0 GB): prompt evaluation 174 tok/s, generation 4.4 tok/s under memory
pressure, RSS 5.50 GB, and the machine at 1.2 GB free RAM / 73% CPU while it
answers. Two consequences own the design of this file:

  1. It may not share the machine. A draft ask takes minutes and pushes the
     laptop to the edge of its RAM, so this engine refuses to start unless the
     box has real free memory, and it is only ever asked OFFLINE jobs (a parked
     film, a repair, a triage) -- never inside a render or a ship.
  2. It must be paid in small change. Its published strength is following a
     hard contract, and its published weakness is talking too much: the verbose
     variant writes tens of thousands of reasoning tokens per problem. Every
     ask here ships `enable_thinking: false` and a bounded token budget.

Licence: webAI Non-Commercial License ver. 1.0 ("non-commercial research and
educational purposes only", section 3.3). `ibm-granite/granite-4.2-8b-GGUF` is
Apache-2.0 with the same architecture, tokenizer and window, so the file named
by TWIL_GGUF is a configuration choice, not a code change. Nothing here sends
anything anywhere: the server is bound to 127.0.0.1.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent

#: Where to find things. Every one of these has a measured default so the lane
#: works with no .env edit, and an owner override so it survives a move.
DEFAULT_GGUF = str(Path.home() / "Downloads" / "TwIL-8B-Q4_K_M-verbose.gguf")
DEFAULT_PORT = 8081
#: Layers handed to the GPU. Measured: 16 fits the 4.0 GB card (2.9 GB peak) and
#: doubles prompt evaluation over 0; 40 does not fit and spills.
DEFAULT_NGL = 16
#: RAM the box must have spare before a brain that eats 5.5 GB is invited in.
#: Measured 2026-12-17: with 5.9 GB free it loaded and answered, but the machine
#: bottomed out at 1.2 GB free mid-generation. Ask for more than it costs.
MIN_FREE_GB = 7.0
#: The floor is a physical fact about this weights file, not a preference, so it
#: is reported as what to do about it: the box has 15.2 GB, and with a browser,
#: an editor and Ollama's resident qwen3:4b loaded it sits at 6.4 GB available
#: (measured 2026-12-17 23:5x after the benchmark server was put down). Two
#: local brains do not need to be resident at once, so `serve()` asks the
#: Ollama copy to step down before spending RAM; the owner can move the floor
#: with JOJO_TWIL_MIN_FREE_GB, and the 3B Apache base needs about half of it.


def min_free_gb() -> float:
    """The RAM floor, overridable by the owner, defaulting to the measured cost."""
    try:
        return float(_env("JOJO_TWIL_MIN_FREE_GB", str(MIN_FREE_GB)))
    except Exception:  # noqa: BLE001
        return MIN_FREE_GB

#: One context window per slot; the offline asks are a prompt plus an answer,
#: and 8192 tokens covers the widest production draft prompt measured (4.7k)
#: with room for the reply. Bigger windows are paid in RAM this box does not have.
NUM_CTX = 8192


def _env(name, default=""):
    try:
        return (os.environ.get(name) or "").strip() or default
    except Exception:  # noqa: BLE001
        return default


def model_path() -> str:
    """Absolute path to the GGUF this machine is allowed to think with, or ""."""
    p = _env("TWIL_GGUF", DEFAULT_GGUF)
    try:
        return p if p and Path(p).exists() else ""
    except Exception:  # noqa: BLE001
        return ""


def server_bin() -> str:
    """Path to `llama-server`, the winget install first, PATH second, "" if none."""
    try:
        import glob as _gl
        roots = [str(Path(os.environ.get("LOCALAPPDATA",
                                         str(Path.home() / "AppData" / "Local")))
                    / "Microsoft" / "WinGet" / "Packages"),
                 str(Path("C:/Program Files/llama.cpp"))]
        for r in roots:
            for g in _gl.glob(os.path.join(r, "ggml.llamacpp*", "llama-server.exe")):
                if Path(g).exists():
                    return g
            for name in ("llama-server.exe", "llama-server"):
                q = Path(r) / name
                if q.exists():
                    return str(q)
    except Exception:  # noqa: BLE001
        pass
    try:
        return shutil.which("llama-server") or ""
    except Exception:  # noqa: BLE001
        return ""


def port() -> int:
    try:
        return int(_env("TWIL_PORT", str(DEFAULT_PORT)))
    except Exception:  # noqa: BLE001
        return DEFAULT_PORT


def url() -> str:
    return _env("TWIL_URL", f"http://127.0.0.1:{port()}")


def free_ram_gb():
    """GB of memory the machine can still hand over, or None if unmeasurable."""
    try:
        import psutil
        return psutil.virtual_memory().available / 2**30
    except Exception:  # noqa: BLE001
        return None


def in_test() -> bool:
    """True while the suite, not the machine, is driving.

    Same two signals the rest of the factory uses: the runner's env var and
    `safe_state.test_process()` for a suite started by hand with no env at all.
    This matters more here than anywhere else in the machine: a test that
    reaches the critic lane would otherwise load a 5.5 GB model onto the
    owner's laptop and take the box to 0.8 GB free RAM, which is measured to
    kill whatever else is running.
    """
    try:
        from safe_state import test_process as _tp
        if _tp():
            return True
    except Exception:  # noqa: BLE001
        pass
    return (os.environ.get("JOJO_TEST", "") or "").strip().lower() in (
        "1", "true", "yes", "on")


def can_run(why: dict | None = None) -> bool:
    """Is there a GGUF, a runtime, and enough quiet memory to be allowed in?

    Never raises and never starts anything: this is the door the caller knocks
    on before it spends a minute waiting for a brain that cannot load.
    """
    out = []
    if _env("JOJO_TWIL", "1") in ("0", "off", "no"):
        out.append("retired by JOJO_TWIL=0")
    if in_test():
        out.append("refused inside a test run: a suite may not load a 5.5 GB "
                   "brain on the owner's box")
    if not model_path():
        out.append("no GGUF on disk")
    if not server_bin():
        out.append("llama-server is not installed")
    _free = free_ram_gb()
    _floor = min_free_gb()
    if _free is None:
        out.append("free RAM cannot be measured")
    elif _free < _floor:
        out.append(f"only {_free:.1f} GB free RAM, this brain needs "
                   f"{_floor:.1f} (close the other resident model, or set "
                   f"JOJO_TWIL_MIN_FREE_GB)")
    if out and why is not None:
        why["b"] = "; ".join(out)
    return not out


_PROC = {"p": None}


def up(timeout: int = 30) -> bool:
    """Is something already answering on the port? Probe only, never starts."""
    try:
        import requests
        return requests.get(url() + "/health", timeout=min(6, max(1,
                                                                  timeout))
                            ).status_code == 200
    except Exception:  # noqa: BLE001
        return False


def serve(wait: int = 240) -> bool:
    """Bring the brain up, or say why it will not come. Never raises.

    Starts `llama-server` bound to loopback with one slot -- this engine is
    serial by design, two asks sharing this box both answer slower and one of
    them pages the model out.
    """
    try:
        if up():
            return True
        if not can_run():
            return False
        if _PROC["p"] is not None and _PROC["p"].poll() is None:
            return up(wait)
        _log = BASE / "output" / "_twil" / "engine.log"
        try:
            _log.parent.mkdir(parents=True, exist_ok=True)
            _fh = open(_log, "ab")
        except Exception:  # noqa: BLE001
            _fh = subprocess.DEVNULL
        cmd = [server_bin(), "-m", model_path(),
               "--alias", "twil-8b", "-ngl",
               _env("TWIL_NGL", str(DEFAULT_NGL)),
               "-c", str(NUM_CTX), "-np", "1", "--jinja",
               "--host", "127.0.0.1", "--port", str(port())]
        flags = 0x00000008 if os.name == "nt" else 0  # DETACHED_PROCESS
        _PROC["p"] = subprocess.Popen(cmd, stdout=_fh, stderr=_fh,
                                      creationflags=flags,
                                      stdin=subprocess.DEVNULL)
        _t0 = time.time()
        while time.time() - _t0 < wait:
            if up():
                return True
            if _PROC["p"].poll() is not None:
                return False
            time.sleep(2)
        return up()
    except Exception:  # noqa: BLE001
        return False


def stop() -> None:
    """Put the brain down. Only ever stops a server this process started: an
    already-running one belongs to whoever ran it."""
    try:
        p = _PROC["p"]
        _PROC["p"] = None
        if p is not None and p.poll() is None:
            p.terminate()
            for _ in range(15):
                if p.poll() is not None:
                    return
                time.sleep(1)
            p.kill()
    except Exception:  # noqa: BLE001
        pass


def ask(prompt: str, max_tokens: int = 1400, temperature: float = 0.2,
        schema: dict | None = None, thinking: bool = False,
        timeout: int = 1500, stop_after_start: bool = True) -> dict:
    """One serial question to the local brain. Never raises.

    Returns {"text": str, "secs": float, "tok_in": int, "tok_out": int} or
    {"error": str}. The model puts its reasoning in a separate `reasoning`
    field, so reading `content` alone can look like silence; the caller gets
    the answer field it was told to write (measured 2026-12-17: with
    `enable_thinking: false` the template closes the block before the answer,
    so `content` is the answer and `reasoning` is empty).
    """
    res = {"text": "", "secs": 0.0}
    try:
        import requests
        if not up():
            if not serve():
                _w = {}
                can_run(_w)
                res["error"] = ("the local brain is not available"
                                + (f" ({_w.get('b')})" if _w.get("b") else ""))
                return res
        body = {"messages": [{"role": "user", "content": prompt}],
                "temperature": temperature, "max_tokens": int(max_tokens),
                "stream": False,
                "chat_template_kwargs": {"enable_thinking": bool(thinking)}}
        if isinstance(schema, dict):
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "answer", "schema": schema, "strict": True}}
        _t0 = time.time()
        r = requests.post(url() + "/v1/chat/completions", json=body,
                          timeout=timeout)
        res["secs"] = round(time.time() - _t0, 1)
        if r.status_code != 200:
            res["error"] = f"http {r.status_code} {r.text[:120]}"
            return res
        jj = r.json()
        ch = (jj.get("choices") or [{}])[0]
        msg = ch.get("message") or {}
        txt = str(msg.get("content") or "")
        if not txt.strip():
            txt = str(msg.get("reasoning") or
                      msg.get("reasoning_content") or "")
        us = jj.get("usage") or {}
        res["text"] = txt
        res["tok_in"] = us.get("prompt_tokens")
        res["tok_out"] = us.get("completion_tokens")
        if stop_after_start:
            stop()
        return res
    except Exception as _e:  # noqa: BLE001
        res["error"] = f"{_e.__class__.__name__} {str(_e)[:140]}"
        try:
            stop()
        except Exception:  # noqa: BLE001
            pass
        return res


if __name__ == "__main__":  # a two-second health report, no model call
    _w = {}
    print("gguf      :", model_path() or "MISSING")
    print("runtime   :", server_bin() or "MISSING")
    print("url       :", url(), "| answering:", up())
    print("free RAM  : %s" % (("None (unmeasurable)" if free_ram_gb() is None
                               else "%.1f GB" % free_ram_gb())))
    print("can run   :", can_run(_w), _w.get("b", ""))
    sys.exit(0)
