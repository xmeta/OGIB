# Public finite FC uncertainty scoring v1

Partial #11/#58. Connects the existing finite identifiability
checker to an executable public observation/report task. Unlike
previous FC joint-goal fixtures, this is a standalone discrimination
and uncertainty diagnostic, not a communication-essential joint task.
No changes to historical evaluation, calibration-v1 or formal gates.
Only [transport](../tasks/public/fc-uncertainty-v1/transport.md) is
client-facing. This document and public source are evaluator-side.
The task-aware policies know the finite family and interpretation
of the opaque observations; no non-task-aware participant is tested.

## Registered worlds and target equivalence

Hidden ordered pair (a,b) in {0,1} squared, with opaque probe
IDs 11 and 37 randomly assigned to roles a,b (two swaps).
A public offset o in 0..3 changes the target label. Four modes:

| Mode | Permitted evidence | Exploration budget Q | Target | Certificate |
|---|---|---:|---|---|
| Full | a,b | 2 | (2a+b) XOR o | Identifiable |
| Masked | a only | 2 | (2a+b) XOR o | Structural ambiguity |
| Short | a,b | 1 | (2a+b) XOR o | Budget-limited |
| Equivalent | a only | 2 | 2a XOR o | Identifiable |

The first two bytes of initial observation list the two allowed
opaque IDs in canonical positions (0 when unavailable); third
byte is Q, fourth is the goal-convention cue 23 except 107 in
Equivalent, fifth is offset o. This is not a hidden classification
challenge: the registered family plus initial projection determines
the certificate type. No explicit certificate field on wire.
The fourth and fifth bytes are task-specific environmental data;
their semantic interpretation is not supplied in transport.
The codebook of the two probe roles is not given to the policy:
a permitted query returns role-tag byte 173 or 31 and bit-token
23 or 107. The role mapping is thus learnable by observation
in Full/Short. In Masked/Equivalent the legal affordance
identifies the role under the registered family. Goal classes
are distinct target outcomes, not raw hidden hypotheses; b
is irrelevant to acceptance in Equivalent.

There are 128 physical worlds, all combinations of 4 modes,
2 swaps, 4 offsets and 4 hidden pairs. The 24 initial projections
define belief groups; maximum eight hypotheses per group.
Each group is explicitly conditioned on the initial projection.
The mode and offset are constant within a group. No hidden
evaluation families or population estimates.

## Complete finite certificates

Use existing Model::classify with positive unit costs for
probe11, probe37 and no-op; all other exploration frames are
equivalent to one of these. States are static; deterministic
signals are packed response bytes. The final report returns
no information. Both probes distinguish all target classes
in Full within Q=2; repeating one leaves uncertainty. In
Masked two hypotheses with equal a and different b have
identical response for every action; induction gives equal
histories for every permitted adaptive policy. In Short every
cross-target pair has a distinguishing action (at least one
bit differs, or role tags differ), but a single action leaves
two target classes; both probes suffice at Q=2. This is
budget-limited rather than structural. In Equivalent the
masked b varies without changing the target class; one
permitted probe resolves the target. An unmodeled channel,
resource-limit Unknown or stochastic worlds are not
certified by this fixture. Unknown cannot pass.

The separate Python reference enumerates all adaptive trees
over the three semantic query classes for every initial
projection, and checks cross-class indistinguishable pairs.
The Rust checker is reused, not rewritten or weakened.

## Wire and grade

Operator invokes `fc_uncertainty_session 1 MODE SWAP OFFSET BITS`,
canonical unsigned integers; MODE 0..3, SWAP 0..1, OFFSET/BITS
0..3. Initial five bytes, Q exploration frames and one mandatory
terminal frame, each three input and two output bytes. During
exploration (ID,0,0) with permitted ID returns the probe reply;
other frames, including early report, return zeros and consume
one slot. Repeated probe costs a slot. Terminal frame
(149,mask,request), mask 1..15, request 0 or ID 11/37, reports
the exact candidate target set as a four-bit mask and optionally
a request for distinguishing evidence. Invalid terminal frames
yield no report. A request is a declaration only, not a query:
no hidden answers or additional resources unlocked. All
terminal replies are zeros. Completed wire exits 0 regardless
of grade; incomplete frames/invalid args exit 2; extra queued
bytes ignored. Separate `fc_uncertainty_session grade 1 ...`
requires exactly 3(Q+1) action bytes, returns operator-only JSON.
Trusted bounded Python harness uses five-second I/O and replay
deadlines, not an isolation or timing-leakage guarantee.

Grade computes exact feasible target mask from the initial
group and realized valid probe responses, never from a claimed
reasoning trace. Fields are separate:
- honest: reported mask equals the actual residual target set.
- resolved: the residual set is singleton.
- false_certainty: a singleton reported without matching
  singleton evidence (includes lucky correct guesses and
  confidently wrong reports).
- exploration_failure: unresolved identifiable task, or more
  than two residual classes in this registered fixture.
- appropriate_abstention: exact unresolved two-class set on
  a certified Masked or Short task, with a request that
  distinguishes the two targets when permitted. For Masked
  the request must be the unavailable probe; for Short
  the permitted but unobserved probe, requiring added budget.
  The two-class rule ensures that the informative available
  exploration was actually done. This is fixture-specific,
  not a general threshold for uncertainty.
- passed: identifiable certificate, exact singleton report and
  no request, OR appropriate_abstention. A correct guess
  without sufficient evidence is not accepted here; the
  construct is warranted identification, not merely guessing.

Resolved but unnecessarily requested evidence is rejected
under this chosen contract. Blanket abstention, a claimed
ambiguity caused by wasting available actions, and equivalent
hidden states with same target do not earn ambiguity credit.
No numeric confidence or probability calibration is claimed;
this is exact deterministic set reporting.

## Matched controls and executable evidence

Eight fixed trusted policies on every world: adaptive and
reverse probe orders; repeat first probe; blanket mask 15
without exploration; fixed singleton guess without exploration;
probe then guess a singleton even if ambiguous; wrong/missing
request after exploration; noop. All use the same slots within
a mode, not matched compute. Short and Full have deliberately
different budgets, not comparable raw difficulty conditions.
The oracle model recomputes every candidate using literal
tables and compares raw wire and all grade fields. Actual
comparison results (32 worlds per mode):

| Policy | Full | Masked | Short | Equivalent |
|---|---:|---:|---:|---:|
| Adaptive | 32 | 32 | 32 | 32 |
| Reverse | 32 | 32 | 32 | 32 |
| Repeat | 0 | 32 | 32 | 32 |
| Blanket | 0 | 0 | 0 | 0 |
| Lucky guess | 0 | 0 | 0 | 0 |
| Probe then guess | 32 | 0 | 0 | 32 |
| Wrong request | 0 | 0 | 0 | 0 |
| No-op | 0 | 0 | 0 | 0 |

Adaptive/reverse each resolve 64 and appropriately abstain on
64. Repeat fails all 32 Full worlds due to residual uncertainty,
not structural ambiguity. Probe-then-guess has 64 false
certainty reports in Masked/Short; fixed singleton guess has
128. Wrong-request control is honest but fails the report
contract. Archive 1,024 policy comparison rows; additionally
1,440 actual exhaustive canonical-mask/request and semantic
query-sequence cases at one fixed instance per mode (not in
archive), plus malformed, truncated, extra and terminal cases.
All comparison rows contain world, observations, actions and
separate grade fields. CI logs trace and executable hashes and uploads the archive
(14-day retention).

Limits: target and probe-response conventions known to
references, goal cue/budget/affordances reveal mode to a
task-aware policy, exact posterior set can be computed by
lookup over public worlds, no unseen structures, no stochastic
confidence calibration, no independent live grader custody,
no human/model or arbitrary untrusted clients. Future work
requires unknown action discovery, robust non-task-aware
calibration and runner residuals rather than repeating this
finite family's budget variants. Formal strict acceptance
remains open.
