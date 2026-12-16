# Public hybrid change detection diagnostic v1

Partial #6 (D2/D3). Separate module; original change_detection v1 and
historical scores unchanged. Same six interleaved worlds, 50 visits,
parity sensor, full paid query, and uniform public seed mixing. Four
scenario types: stable, detectable (low-bit flip), aliased (high-bit
flip), mixed (two worlds of each, cyclic offset from a separate mix).
Change at one unannounced local visit 10–39 inclusive; no change flag,
scenario or grade supplied to policy. Mixed assignment is a public
known-family diagnostic, not an independently hidden family.

Each policy learns the full two-bit law at the first visit of each world,
then may recheck at most once per world. Exactly 300 submissions, six
initial queries and up to six rechecks; common cap 312. Retain never
rechecks; Residual checks on parity disagreement; Periodic(q) checks at
visit q; Hybrid(q) checks at the earlier of disagreement and visit q.
All use the same seven-byte declared carry (six law bytes plus a bitmask
of spent rechecks); no cross-world allocation, hidden truth or terminal
grade used by decisions. A recheck spends the allowance even if the
law is unchanged. Therefore an early scheduled check can preempt later
correction. The 39 check is deliberately tuned to the known latest
change visit; not an unknown-distribution optimum or autonomous choice
of audit time. Stable and aliased remain indistinguishable for the
residual-only policy, not for every possible policy.

Report passed/300, queries/actual actions, corrections, redundant
checks, residual alarms, errors/rechecks by evaluator-only kind,
seven-byte carry and logical bytes written (initial seven-byte record,
one byte per learned/changed law, one byte per mask update). Per-kind
metrics are not exposed to the policy. These are logical writes, not
physical memory traffic. The verifier separately reconstructs fixed
schedule, each observation, query, carry and grade using the same
public generator; not an independent generator or process isolation.

Tests compare all 8 policies and 4 scenarios on 64 sequential seeds
plus boundary seeds 42 and u64::MAX with closed-form error/recheck
counts for each world, exact budget and write accounting, mixed-world
balance, visible-history indistinguishability, invalid memory/schedule
and mutated evidence. CI additionally emits a deterministic table over
64 seeds. These are in-process fixed known-family references, not
measured model performance, real process reset, random-memory control,
optimal resource allocation, human calibration or official evaluation.
