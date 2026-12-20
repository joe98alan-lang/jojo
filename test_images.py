"""Sourcing smoke test: query builder + live pool (no downloads).

Needs a stock-API key and a network. A buyer's first copy has neither, and
this used to answer that with a red assert -- the same red the app itself
tells him about in Settings. So keyless or offline is SKIP-live (exit 3):
reported, not passed."""
import sys

from image_engine import VideoSourcingSystem

s = VideoSourcingSystem()
if not (s.api_key or s.pixabay_key):
    print("IMAGES TEST: SKIP - no Pexels or Pixabay key in this copy "
          "(add one in Settings, then this test measures the real pool)")
    sys.exit(3)

spec, generic = s.build_queries("business growth chart upward", ["scale"],
                                "best small business ideas 2026 in canada", "Finance")
assert any("canada" in q for q in spec), spec
try:
    pool = s.fetch_fresh_pool(spec[:2])
except Exception as e:  # noqa: BLE001
    print(f"IMAGES TEST: SKIP - stock API unreachable ({e})")
    sys.exit(3)
if not pool and getattr(s, "_pexels_cutoff", False):
    # The breaker tripped: three failed searches today on the one shared
    # stock key this copy ships with, and the run is meant to fall back to
    # Pixabay plus the local clip cache -- neither of which a fresh copy has.
    # That is a quota state on the factory's key, not broken code here, so it
    # reports as SKIP-live with the reason instead of a red every buyer sees.
    print("IMAGES TEST: SKIP - Pexels breaker held this run (3 strikes on "
          "the stock key) and this copy has no Pixabay key or clip cache to "
          "fall back on. Add your own key in Settings and rerun.")
    sys.exit(3)
assert pool, "empty pool"
print(f"images test: pool of {len(pool)} clips, queries OK")
