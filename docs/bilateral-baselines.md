# Public bilateral baseline calibration v1

Partial #5/#11. The known interface-assisted family has 128 equiprobable
worlds (eight mappings, four local and four remote values). Existing wire
supports open and fully blocked channels. Inbound-only and outbound-only
are counterfactual model controls, not new live task conditions. Channel
condition is known to each policy as an experimental configuration, not
instance-specific hidden information. The policy otherwise uses visible
local value, budget and wire history only. The model knows the public
encoding family and prior. No claim of prior-free induction or strict FC.

Exact finite adaptive optimization: maintain equally weighted (mapping,
remote) hypotheses, observed local value, receive-attempt flag and sent
symbol. For each nonterminal action partition by visible response; sum
optimal continuation wins over disjoint groups. A commit scores only if
both choices, composition and exchange attempts are correct. Budget is
at most h, not necessarily all spent. Invalid actions, repeat receive/send,
and probes with constant response and no state change can be omitted
because they cost one and reveal nothing. Success requires receive,
send and commit; fewer than three available actions cannot succeed
unless some requirements already fulfilled. Every raw frame is equivalent
to a canonical action or an invalid no-op. Randomization cannot improve
the finite maximum. The deterministic tie rule retains the first strictly
better candidate (no-op if no positive action; commits before probes,
receive and sends). Zero strategy never commits. Uniform random samples
one of the 24 canonical actions each step (three probes, receive, four
sends, sixteen commits), including invalid repeats. Exact integer count
pads early terminal outcomes with arbitrary random draws. Not uniform
over all 2^32 byte frames. Random rates are calculated, not sampled.

For open, inbound-only, outbound-only and blocked, information ceilings
are respectively 1, 1/4, 1/4 and 1/16: an undelivered outgoing message
forces partner choice zero; an absent incoming message leaves remote
value uniform independent of every visible history. Two probes identify
the mapping, then receive/send/commit attain ceilings at five actions.
These bounds assume the specified uniform independent distribution and
absence of extra channels. One-way controls retain attempted exchange as
a scoring requirement. They isolate directions in this model, not causal
effects measured on humans or LLMs. Computation is not equalized.

CI compares exact optimum with unpruned separate wire-history enumeration
for budgets 0–3, checks all open/blocked optimal policy traces for all
nine budgets against the existing table verifier, and runs 768 actual
Rust sessions (two existing conditions, three budgets, 128 worlds),
with receipts and separate Rust/Python replay grade comparison. The
four-action optimum is computed by the Bellman recurrence; all-world
execution verifies attainment, not a second independent upper-bound
proof. One-way controls are simulation only. No change to protocol,
existing scores or resource/strict FC/official acceptance. Public
known-family diagnostics only; human/model calibration and independent
generator holdouts remain necessary.
