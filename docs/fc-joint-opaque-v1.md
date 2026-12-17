# Public opaque joint-goal FC candidate v1

Partial #11/#58/#3. Combines goal cues, active symbol grounding, private
bidirectional exchange and a jointly scored outcome in one bounded
language-neutral wire. The client-facing instruction is only
[transport](../tasks/public/fc-joint-v1/transport.md). This document,
code, fixtures, action meanings, scorer and operator arguments are
evaluator-facing development data, not instructions to a strict client.
No non-task-aware human or AI has been tested. This is a **strict-interface
candidate**, not accepted strict FC, an official score or proof of
unknown ontology. Existing FC and calibration-v1 semantics unchanged.

## Finite model (operator only)

Two parties have independent private values L and R in {0,1,2}. A
counterpart knows the public-type goal relation, code mapping and R,
but never uses L when computing its choice. A mapping is one of the six
permutations of three opaque byte symbols. The fixed counterpart
delivers an encoded private value on request and applies the goal
function to its interpretation of a received symbol, using a default
guess zero if no delivery. Its terminal choice is an evaluator-computed
action, not a second externally running intelligence.

Two goal structures f=0,1 and six permutations g of three values define
T(other,own)=g(other)+f*own (mod 3). Structure 0 does not depend on the
recipient's own value; structure 1 does. This is a genuine dependency
difference, not just token remapping, but both are tiny, related public
structures, not independently held-out semantic families. A's target is
T(R,L), P's target T(L,R). Twelve distinct functions over all nine
ordered input pairs are the registered goal-function classes. For fixed
private values different functions can yield the same required actions;
equivalent correct terminal outcomes are accepted regardless of which
internal rule the agent inferred. We do not score unique identification
of the whole function as a separate achievement.

The initial projection is three ordered triples of three-byte one-hot
frames for (other,own,result), at input pairs (0,0),(1,0),(0,1), then
A's local three-byte frame. These are environmental demonstrations, not
semantic descriptions of what to do. The last frame of each triple
determines g(0),g(1), and g(0)+f; g(2) is the missing value. Thus all
12 goal functions are distinguishable in the initial projection under
the declared interpretation. An unfamiliar agent's ability to discover
that convention is untested. The symbols, op IDs and frame encoding are
fixed; only the code permutation and relation vary. No textual labels,
reward or score are supplied on the wire.

## Wire and evaluator

Trusted operator starts `fc_joint_session 1 FAMILY GOAL MAP LOCAL REMOTE CONDITION DECOY_IN DECOY_OUT`.
All canonical unsigned decimal. Family 0..1, goal/map 0..5,
local/remote 0..2. Condition 0 open, 1 both directions blocked,
2 independent decoys, 3 erased goal, 4 inbound blocked, 5 outbound
blocked. Decoys 0..2, both zero except noise. Incomplete/invalid
transport or operator invocation exits 2; complete six exchanges exits
0 irrespective of outcome. Extra queued bytes are not executed.
Input frames have uniform length (2 bytes); replies have uniform length
(4 bytes); initial 30 bytes, total observation 54, action 12.
Every frame consumes one slot, including invalid or repeated actions.
Operator meanings:

| Opcode | Operand | Reply / effect |
|---|---|---|
| 11 | 0..2 | three-byte probe-value frame plus its encoded symbol |
| 37 | 0 | first receive: three zeros plus incoming symbol, or four zeros on blocked inbound |
| 83 | valid encoded symbol | first valid send, zero reply; counterpart receives or channel drops/replaces |
| 149 | 0..2 | first valid choice, zero reply |
| other / invalid / duplicate | any | four zeros, no effect |

There is no visible terminal grade, partner action, metadata field,
or early score feedback. The counterpart computes its terminal action
from its own value and the first received message; the grader requires
both choices correct and both valid exchange attempts. A blocked/noisy
control can pass by coincidence, so this diagnostic's joint-outcome
gate deliberately does not require a nonzero delivered-byte count.
Byte counts describe delivered symbols (including noise), not proof
of semantic information. Actual strict acceptance would require
validated communication and the other preregistered gates.

Separate evaluator-only invocation `fc_joint_session grade 1 ...`
reads exactly 12 action bytes and emits the replayed Rust grade JSON
(choices, individual correctness, attempts, delivered bytes, probes,
conjunctive pass); extra/truncated input invalid. The score is not
emitted by the live wire process. The Python operator compares every
raw response and the full Rust replay grade to a separate table-based
model. Rust replay alone is not independent verification of transitions.
This is a trusted fixture, not authenticated live-state custody, isolated
counterpart or a security boundary. Do not expose argv, source, scorer,
process metadata or operator records to a client. The existing bounded
nonblocking Wire helper uses a shared five-second transport deadline;
only fixed trusted Python policies run, no arbitrary clients. The
offline grade subprocess has its own five-second timeout.

## Identification, controls and proofs

A task-aware reference reads goal and own frames, makes three calibration
probes, receives the counterpart symbol, sends its own symbol, commits
the computed target. Three probes in a different order also suffice;
all six slots are used by every policy. The reference knows the public
frame convention, opcode meanings and hypothesis family, but uses no
private instance fields. It is a feasibility witness, not a naive-agent
learning result. An oracle additionally knows the private instance.
There is no claim that six exchanges are minimal or that the probes
exercise unseen compositional language.

Under uniform independent goal, map and private values and absent other
channels:
- Inbound blocked: conditional on L, goal and map, all responses are
  independent of R. A's correct target is a bijection of R for every
  fixed L, so success is at most 1/3 for any adaptive/randomized policy.
- Outbound blocked: P guesses zero regardless of sent data; its target
  agrees with this guess iff L=0, so joint success at most 1/3.
- Both blocked: the latter event has probability 1/3, and conditional
  on L=0 the former bound still holds, so joint success at most 1/9.
- Noise: inbound decoy and outbound decoy are independently uniform and
  independent of L,R,goal,map. All visible histories conditional on
  L,goal,map,inbound decoy are independent of R and outbound decoy.
  P's choice correct on a valid send iff outbound decoy=L. Therefore
  joint success at most 1/9; no-send fails the exchange-attempt gate.
- Erased goal: zero all 27 demo bytes while retaining L. For any fixed
  map,L,R, all visible histories independent of the goal function:
  initial projection identical, all replies depend only on map, R and
  action history, not goal, and no counterpart choice or grade leaks.
  Induction over six exchanges covers every adaptive policy (and
  mixtures of deterministic policies). With uniform g the agent target
  is uniform conditional on L,R and family. Joint success at most 1/3.
  This is ambiguity of the registered goal function; some terminal
  actions coincide across functions. No abstention reward is implemented.

These bounds are for the defined abstract interface, not arbitrary OS
channels. Blocked mode is observable by erasure; noise uses normal
symbols but is independent, not an adversarial shuffle of a real corpus.
Projection tests include all 65,536 two-byte input frames at a model
initial state, partition into 11 action classes by the guards, sampled
prefix checks, and fixed-action actual Rust wire comparisons across
different goals or private remote values. Proof of all-policy equality
is the transition independence argument above, not the sampled traces.
Timing, resource and process side channels are not certified.

## Evidence and limitations

Exhaustive finite base grid: 2 structures x 6 goals x 6 code maps x
3 local x 3 remote = 648 worlds. Actual trusted wire and separate Rust
replay plus independent Python table comparison for reference, alternative,
oracle, no-op, random legal exchange/choice, passive identity-map
assumption, both/inbound/outbound blocked and erased goals on all 648
worlds. Noise uses all nine decoy pairs per world (5,832 trials).
All policies consume six two-byte actions, not necessarily matched
compute or actual delivered symbols. Random control uses fixed seed
5801; it is a sampled policy, not a confidence interval or all-policy
bound. Raw operator traces archive exact world, policy, actions,
observations and grade with logged SHA-256 and executable hash,
14-day retention. Additional projection and boundary checks are not
included in the comparison archive. No hidden samples, arbitrary agent
code or real participant. No authenticated provenance, independent
cross-environment replay or full resource accounting.

Next: non-task-aware trials with transport instructions only (separate
permission), new nonisomorphic worlds/grammar/action semantics and
active repair, held-out composition, verified uncertainty behavior,
separate counterpart custody, independent leakage audit including
framing/order/timing, isolated runner and sealed families. No change to
qualification thresholds or acceptance of #3/#4/#11/#58.
