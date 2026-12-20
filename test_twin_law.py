"""Twin law: only the YouTube channel blocks. Local drafts re-shoot free.
Offline. Run: python test_twin_law.py
"""
import os
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
os.chdir(BASE)

fails = []


def check(name, cond, detail=""):
    print(("OK   " if cond else "FAIL ") + name, detail[:100])
    if not cond:
        fails.append(name)


from main import is_shipped_to_youtube, load_youtube_titles

check("youtube ledger loads", isinstance(load_youtube_titles(), list))
check("local-only final is re-shootable",
      is_shipped_to_youtube("Quantum Gardening Robots") == "")

# The blocking law itself, proved with a ledger this file owns. Naming one
# of my channel's aired titles and asserting it blocks measures my history,
# not his code: on a clean Tesla install the ledger is empty, nothing has
# aired, and both checks below reported the twin law as broken when it was
# intact (proven 2026-11-02). topic_twins is the tooth, so feed it the pair.
from content_gen import topic_twins as _tw

_aired = "How To Make Money Online As A Teenager"
check("twin law blocks an aired title",
      _tw("How To Make Money Online As A Teenager", [_aired]) != "", _aired)
check("twin law blocks a paraphrase",
      _tw("how to make money online as a teenager!", [_aired]) != "")

# End-to-end through the real ledger, but only when this copy has one.
_real = load_youtube_titles()
if _real:
    check("aired title blocks", is_shipped_to_youtube(_real[0]) != "",
          _real[0][:60])
    check("paraphrase of aired blocks",
          is_shipped_to_youtube(_real[0].lower() + "!") != "",
          _real[0][:60])
else:
    print("SKIP  aired title blocks + paraphrase of aired blocks -- this "
          "copy has shipped nothing public yet")

from studio_agents import build_crew

_crew, _ = build_crew(run_exams=False)
_scout = _crew.get("scout")
check("scout hired", _scout is not None)
check("scout twin agrees (local free)",
      _scout._twin_of("Quantum Gardening Robots") == "")
check("scout verdict ships local draft",
      _scout.verdict({"topic": "Quantum Gardening Robots",
                      "niche": "Tech"}).get("ship") is True)
check("scout vetoes off-shelf",
      _scout.verdict({"topic": "Save $500 passive income monthly",
                      "niche": "Tech"}).get("ship") is False)

print("FAILURES:", fails if fails else "none — twin law holds")
sys.exit(1 if fails else 0)
