# Loser fix — what to do when retention flops

Retention bands (Analytics, 24–72h lag is physics):

- **<15% kept (flop):** hook surgery. Rewrite hook + first-8s only
  (hook factory, 10 candidates, winner re-tested). Body stays. If the
  second hook flops, the TOPIC is dead — never a third hook.
- **15–40% (soft):** tighten the mid-video payoff (specificity gate:
  every step carries a number/tool/time). One repair pass, then ship
  or park on the gate.
- **40%+ (hold):** leave it. Winners get sequels (suggest_clones),
  not surgery.

Rules: fix hooks, not bodies, first. Log every surgery as a lesson
(winners-first board still applies). The gate judges the repair like
any video — FAIL parks, no sentimentality.
