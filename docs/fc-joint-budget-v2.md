# Public joint FC budget curve and condition-unknown control

Partial #11/#58/#5. Implements the #65 independent review's
shorter-horizon recommendation; does not modify the v1 wire contract,
world semantics, historical evidence, or official qualification criteria.
No non-task-aware participant, private assets or external model runs.

## Version 2 transport

Operator invokes `fc_joint_session 2 FAMILY GOAL MAP LOCAL REMOTE CONDITION DECOY_IN DECOY_OUT H`.
The last argument is a canonical integer 0..6. Same world and byte
projection as [v1](fc-joint-opaque-v1.md), but exactly H exchanges,
including invalid/no-op frames; initial 30 bytes, then H four-byte
replies for H two-byte inputs. Zero budget is a completed transport
with a failed joint outcome. Incomplete frames or invalid operator
arguments are invalid infrastructure (exit 2). The live wire does not
expose the grade. Extra queued bytes after H exchanges are not executed. Grade mode `fc_joint_session grade 2 ... H` requires
exactly 2H input bytes and returns the original grade fields. Version
1 remains six exchanges with no budget argument. No reset. See
[transport-only instructions](../tasks/public/fc-joint-v2/transport.md).
No OS side-channel or isolation claim.

## Exact optimization

The public hypothesis class and its action roles, goal cue convention,
symbol alphabet, prior and budget are known to the reference. The policy
receives only permitted visible bytes and its own action history, never
the selected instance or condition. Compare six separately known
conditions, each uniformly sampled within its finite grid, against a
mixture giving each condition probability 1/6. In the mixture there
are 648 worlds for each of five non-noise conditions and 5,832 worlds
for noise (nine independent decoy pairs per base world). Integer
weights 9 for non-noise and 1 for noise make the total weight of
each condition 5,832, and total mixture weight 34,992. This is not
uniform over the 9,072 physical tuples. This chosen public prior is
not a population estimate. Erasure may reveal some conditions and
noise may not; the policy sees only evidence.

An exact finite belief DP partitions possible worlds by initial
projection and every probe/receive reply. Let B be a belief of
weighted worlds; let V(B,M,R,h) be maximum total successful weight,
with probed set M, receive flag R and h slots remaining. If h<2, or
h=2 with no receive, success is impossible. Otherwise the candidates
are:
- If R is true, finish with the best fixed (send symbol, choice)
  pair maximizing weighted joint success in B; consume two slots
  and pad any remaining slots with no-op.
- If h>2, query any previously unused probe or first receive.
  Partition B by its response, sum V over resulting beliefs with
  one fewer slot and updated flags; choose the best action.

Completeness follows from the v1 transitions: send/choice do not
affect any future observable bytes; only the first valid send and
first valid choice count. Hence their effective decisions can be
deferred to the last two slots without reducing success. At least
one valid receive is mandatory. Repeated probes, duplicate
receive, invalid frames and no-op provide no new information;
no-op can pad a complete strategy. The 11 semantic action
classes suffice for all 65,536 frames. Randomized policies are
mixtures of deterministic policies and cannot improve the optimum
under this fixed prior. DP memoization keys include exact belief,
probe set, receive flag and remaining slots. The constructed
policy does not look up hidden ground truth. This is a finite
task-aware optimal baseline, not proof of unrestricted learning
ability or robustness to other hypothesis classes.

## Exact curves

Counts for known condition, each with denominator 648 except noise
5,832. Mixed row is weighted, denominator 34,992.

| Prior | H0 | H1 | H2 | H3 | H4 | H5 | H6 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Open | 0 | 0 | 0 | 216 | 432 | 648 | 648 |
| Both blocked | 0 | 0 | 0 | 72 | 72 | 72 | 72 |
| Noise | 0 | 0 | 0 | 648 | 648 | 648 | 648 |
| Erased goal | 0 | 0 | 0 | 72 | 216 | 216 | 216 |
| Inbound blocked | 0 | 0 | 0 | 72 | 216 | 216 | 216 |
| Outbound blocked | 0 | 0 | 0 | 72 | 144 | 216 | 216 |
| Condition unknown (weighted) | 0 | 0 | 0 | 5184 | 10368 | 12960 | 12960 |

The six known-condition rows reproduce the review's counterfactual
curves; five actions suffice for guaranteed open success. In this
model the mixture achieves exactly the average of condition-known
optimal rates at each horizon; no condition-disclosure penalty
under the declared mixture. This does not imply disclosure is
irrelevant in other models. Budget 0..2 cannot satisfy the three
mandatory actions; those horizons are negative calibration, not
required-success cases.

## Executable checks

The Python policy is checked against the separate v1 table model
for every world and horizon in all seven priors. A full-history
tree independently enumerates all 11 semantic action classes
(including early send/choice, duplicate and no-op) with no
decision deferral or memoization for 35 bounded belief/horizon
subproblems, including a sampled condition-unknown belief.
This is a cross-check of the reduction on finite subsets, not
exhaustive validation of every DP state by the full tree.

Actual trusted Rust sessions with separate grade invocations:
all 648 open worlds for every horizon (4,536 rows), and all 9,072
physical mixture tuples at H5 (weighted success 12,960/34,992).
The Rust live replies and grades must match the separate Python
table model exactly. Additionally all 648 H6 open cases must match
the v1 wire and grade under identical policy. Archive 13,608
comparison rows; separate v1 regression/boundary comparisons are
not included. Per-toolchain traces and executable hashes logged;
14-day public archive. No authenticated receipts, independent
administration or external participant. Same slot count within
each horizon does not equal matched compute, time, or delivered
bytes. No secret generator or official FC score.

Next: nonisomorphic semantics, action discovery without a supplied
public-family convention, repair and uncertainty, runner isolation,
and independently calibrated human/model trials. Do not expand
same-family baseline variants without an identified measurement gap.
