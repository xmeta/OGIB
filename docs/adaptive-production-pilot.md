# Public bounded adaptive production controller v1

Partial #16/#17. Separate production-only diagnostic using the validated OGTG1 graph from the typed production pilot. Its original v1 science and production grading is unchanged. This new fixture is task-aware, not strict FC, and does not execute arbitrary code. The graph's predicted-law field is retained in its original bytes but is not graded here; this is a matched scheduling experiment, not a new science trial.

## Frozen policy contract

ASCII OGPC1 (5 bytes), rule count r (0–4), r records of (field,index,threshold,operation permutation), then fallback permutation. The graph has m operations, so every permutation contains exactly m distinct indices 0..m-1; exact byte length 6+r*(3+m)+m. A rule tests value >= threshold; first matching rule wins, otherwise use fallback. Field 0 = post-injection stock at node index, threshold 1–12; 1 = currently offered source input at index 0/1, threshold 1–8; 2 = current power, index 0, threshold 1–4; 3 = current demand, index 0, threshold 1; 4 = operation enabled flag at operation index, threshold 1. Other encodings rejected. Zero rules is a static priority permutation. Policy and exact graph copied together; no branching loops, mutable code, future-state oracle or arbitrary execution. At most four comparisons and one bounded permutation per tick. Policy byte length reported separately from graph construction cost.

## Dynamic scenarios and observations

Ten ticks, original typed graph's supply/demand and single-operation outage schedule: nominal both sources offer 8 every tick; shock both zero at ticks 4–5; demand [0,0,0,1,1,1,1,1,1,1]. Power is now 2 per tick, except shock recovery tick 6 has 3. All stock starts zero. Same post-injection reservation semantics as OGTG1: only old input units and old destination space can be used, one batch per converter, waste and power accounted, new arrivals not reusable within tick. Current post-injection stock, offered amounts, power, demand and enabled flags form the observation. No scenario identity, future supply, future demand, or future fault information enters the policy. Faults are visible when active. For both supply modes, test nominal and each single operation disabled at ticks 4–5, restored tick 6. All scenarios reset; pass iff zero unmet units in every scenario. Record exact observations, chosen rule, full order, operation executions, waste, delivered/unmet and stocks. No agent-provided grade.

## Matched comparison

Shared intermediate graph with kinds [0,1,2,3,3,3], capacities [4,3,3,1,1,2], operations two preferred-mode first-stage converters (0,1 -> 2), two second-stage converters (2,1 -> 3/4), two rate-1 transports (3/4 -> 5). Graph cost 30. Both laws use their appropriate first-stage mode. Same graph, scenario set and time/energy limits in each condition:
- Static upstream order [0,1,2,3,4,5]: 7/14 pass; each shock scenario misses one unit.
- Static downstream order [2,3,0,1,4,5]: 14/14 pass.
- One-rule controller: if intermediate stock >=1 choose downstream order, else upstream order: 14/14 pass, both branches exercised in each scenario.

Development JS arithmetic checked the comparison before Rust implementation. This is a genuine state-conditioned policy, not online learning; a well-chosen static policy also solves the fixture. Do not claim general superiority or adaptive necessity. All cases public; no measured AI/human performance.

## Verification

Independent byte-level policy interpreter and staged token-bag simulator reconstruct every record, not only the final score. Test all five fields, first-match precedence, matched controls, malformed policy/permutation/indices/thresholds, immutable graph association, tampered observation/branch/order/metric/grade, 432 capacity/threshold/order/law combinations, per-node and global material conservation, power, fault and snapshot bounds. Both implementations share validated artifact formats; no security boundary, provenance, external agent, hidden families, statistical calibration or independent administrative verification. Next: richer controller expressiveness, observation-only interactive policies and scientific/communication/production integration with matched ablations, separate measured resource budget and sealed evaluation.

## Reviewed exhaustive static baseline
Review 6365178405 (#23) reported 720 static permutations: 360 pass 7 scenarios, 240 pass 8, 120 pass all 14. Rust now enumerates all 720 in each law and compares the complete grades against the token reference. The best static baseline equals the adaptive baseline on this fixture; no necessity claim. This does not change scoring.
