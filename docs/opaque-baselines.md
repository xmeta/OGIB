# Public opaque-goal baseline calibration v1

Partial #5/#11. A finite, known-family diagnostic over all 96 equally
weighted worlds per demonstration/erased condition. This is not a new
generator family, strict FC, human calibration, or official score.
The only real task budget remains four actions. Horizons 0–3 evaluate
hypothetical final-state success after a prefix; they do not alter the task
or imply a validated shorter protocol. All rates are exact rational numbers
over the specified prior, not estimated model accuracy or confidence intervals.

Peer strategies: invalid-byte no-op; independent uniform random over the
three known IDs; independent uniform over all 256 bytes (253 invalid IDs
are equivalent to no-op); greedy one-step expected success; optimal adaptive
belief-state search; existing task-aware reference at the actual four-step
budget. The random strategies are exact open-loop weighted enumeration, not
sampled runs. All deterministic peers see only observation history and past
actions. Greedy and belief search know the public family and uniform prior,
including the goal demonstration convention; they are not prior-free agents.
Search enumerates the possible permutation, goal and current state consistent
with each visible history. Equal-weight hypothesis counts give the integer
Bellman recurrence V(B,0)=number already at goal; V(B,h)=max over actions of
sum V(B',h-1) over disjoint observation branches. One policy must serve every
world in a belief. Deterministic tie order is invalid 0,17,93,201. This is
optimal for this finite model: all 256 actions collapse to four equivalent
transitions, and randomizing cannot improve the maximum. Full-information
oracle is a separately labeled privileged ceiling (not a peer).

CI verifies the recurrence against a separate exhaustive history-tree search
using the existing literal Python wire verifier, all 100 initial-belief/
horizon combinations. Real Rust sessions exercise 768 four-step trials
(192 worlds × four deterministic policies), verify receipts and compare
each actual action stream with the Rust replay grader. Exact rates for the
random baselines are mathematical calculations, not real process trials.
No CPU/wall-time fairness, model/human skill, hidden-family generalization
or comparative AGI conclusion. Search computation is not charged against
action budgets; report computational resources separately in later work.
Existing protocols, scores and private-asset restrictions unchanged.
