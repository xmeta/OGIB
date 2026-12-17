# Public D5 constrained-site engineering diagnostic v1

Partial #57/#5/#6/#16. Reuses the existing dynamic
[production network](production-network-pilot.md) format and two
implementations of its scheduler, adding a separate site and load
contract. The original network grade, scalar D5 pilot, calibration-v1
manifest and historical scores remain unchanged. This is public,
family-aware design calibration, not an official evaluation.

## Task and artifact

Given the disclosed site (blocked plot 1, 2 or 3; load 0 or 1), construct
an OGPN1 network with five indexed nodes, source 0 and sink 4. A blocked
plot occupies one unit of infrastructure capacity but cannot store
material or have any incident edge. Its capacity field must be 1.
All other original DAG, capacity, rate, duplicate-edge and direct-link
restrictions apply. The evaluator freezes the exact bytes and computes
cost and dynamics, not agent-reported success. Any valid network
satisfying the site constraints and passing all scenarios is acceptable;
the reference does not define the sole permitted solution.

| Load | Nominal supply (8 ticks) | Shock supply | Demand | Budget |
|---|---|---|---|---:|
| 0 | 4 each | 4,4,0,0,6,6,4,4 | 0,0,2,3,3,3,3,3 | 46 |
| 1 | 6 each | 6,6,0,0,8,8,6,6 | 0,0,3,4,4,4,4,4 | 54 |

Cost remains sum of node capacities plus twice sum of edge rates.
Each profile runs both supply modes, with no fault and each individual
submitted edge disabled at ticks 3–4 and restored at tick 5. All
scenarios must deliver all demand on time. The same frozen design
and fixed priority order are used throughout. In particular, the
single-chain nominal solution is not enough. No private feedback,
arbitrary executable artifact or real-world plant is involved.

Operator CLI: `engineering_sites 1 BLOCKED LOAD`, canonical decimal
parameters, reads at most 61 stdin bytes, rejects anything beyond the
60-byte maximum or a malformed artifact. No args or invalid operator
parameters return exit 2 without score; artifact rejection returns
exit 1 and a typed JSON rejection. A valid design returns exact cost,
all ordered scenario/tick metrics and pass boolean, exit 0 only for
pass, exit 1 for valid failure. Internal simulator/verifier disagreement
returns exit 2, not a failed score. The grader is a trusted operator
binary, not an isolation boundary. The caller must close stdin and
enforce wall time. No agent process is executed.

## Feasibility and controls

Six disclosed cases (three blocked plots x two load profiles). A
bounded solver searches two-path graphs with fixed edge order,
source capacity 4..7, each available buffer capacity 3..6, sink
capacity 8..11, path rates 2..4 (equal rates along each path). It
filters by the given budget, tries candidates in cost/byte order
and returns two different passing artifacts. It uses the disclosed
case and a separate token-based simulator, not a private answer.
The search is not exhaustive over all permitted topologies,
capacities, rates or orders; no global optimality claim. Alternatives
differ in allocation, not necessarily graph topology.

For a fixed artifact to be valid across all three blocked-plot
conditions it must have no edges incident on any intermediate
node. The only remaining possible direct link 0->4 is forbidden
by the existing topology rule; at least one edge is required.
Thus no fixed artifact can pass all six cases. This is a simple
disclosed constraint distinction, not a claim that arbitrary
public-family templates cannot solve the task.

Actual Rust CLI controls, one submission each: bounded reference,
alternative, scalar 16, maximal allowed-site topology/rates/storage
(overbudget), nominal-only single chain, and one seeded randomly
generated valid-site candidate. Compare full JSON, exit code and
all ticks to a separate Python unit-token model. In addition,
submit all six reference artifacts unchanged to each case
(36 cross-case trials), and sample 64 more graphs per case with
varied capacities, topology and order (384 differential trials).
Sampling includes overbudget/valid failures; not an exhaustive
search or human baseline. Same submission count does not imply
same solver work, CPU, time or cost. The seeded random baseline
is descriptive, not an estimate of chance over all valid graphs.

CI archives 456 public operator records (36 controls, 36 cross-case,
384 sampled graphs) per toolchain, including exact submitted bytes
and raw grade stdout plus exit code. Logs bind trace SHA-256 and
grader binary SHA-256. Retention 14 days, no secret assets. Separate
boundary tests cover format, site, budget, topology, input cap and
invalid operator parameters. Raw traces are not authenticated receipts
or provenance attestations. No formal sandbox, strict FC, structural
holdout, human/model calibration, Web parity or official D5
acceptance. Next: more structurally diverse sites and laws, matched
compute budgets, independent archival replay and calibrated v2
inventory. Keep #57 and #16 open.
