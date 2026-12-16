# D2 public held-out causal prediction v1

Partial #57/#5/#6; existing native causal pilot and calibration-v1 remain
unchanged. The old pilot allows directly probing the target and copying its
value. This separate diagnostic forbids that path at the Rust evaluator,
not only at the UI. It is interface-assisted, public and family-aware;
not an unknown-family or official qualification result.

The machine evaluates an unknown degree-at-most-two polynomial over the
finite field GF(17), with all 17^3 = 4,913 coefficient triples allowed
(including constant and linear laws). Agent-visible instructions describe
this public hypothesis class, the residue range, allowed probes 0..6,
and the ordered pair of distinct prediction targets selected from 7..10.
The actual coefficients are operator-only. Goal: submit both target outputs
in order. No target feedback or score until terminal. Three distinct
probes and one submission fit four actions. Invalid domain actions consume
budget without revealing a value; observe uses only the request quota.
A valid submission ends the run even if incorrect. This is interpolation
in a known finite family, not proof of open-ended causal discovery.

## Contract

Trusted operator launch:
`causal_holdout_session 1 A B C TARGET1 TARGET2 BUDGET`.
Coefficients 0..16, 7 <= TARGET1 < TARGET2 <= 10, budget 0..8. The
operator must not expose process arguments to a client. No arbitrary
client executable is launched. Same bounded ASCII/JSONL conventions as
[session transport v1](session-protocol.md), except commands are only
`ID observe`, `ID probe X`, `ID submit Y Z`; initial observation has
kind causal-heldout-v1, targets, probe_max, modulus. Values are canonical
decimal u32. Targets and all x>6 are rejected without value; submitted
residues >16 are invalid. Initial exhausted budget is terminal. Malformed
frames, running EOF and request quota exhaustion are invalid (exit 2),
not scored failures. Terminal exit 0 is not necessarily pass. Requests
after terminal are never executed. 128 byte frames, 1,024 requests.

## Feasibility and information bounds

For any three distinct inputs the evaluation map is bijective (Vandermonde
determinant nonzero mod 17), so interpolation identifies the law. With a
uniform prior over all coefficient triples, for a fixed distinct target pair,
zero or one distinct probe leaves 289 equally likely output pairs; two
distinct probes leave 17 equally likely output pairs. For adaptive queries
chosen solely from allowed observations, conditioning on the resulting
history fixes the query sequence; the same argument holds. Repeated or
invalid queries reveal no additional information. Thus the optimal success
probability with at most two distinct observations is at most 1/17,
and with at most one is 1/289. These are bounds for the stated uniform
finite prior, not the sampled empirical controls or a hidden population.
A 3-action cap cannot guarantee success for all worlds; some guesses pass.
A 4-action cap admits a non-oracle solution.

Python independently enumerates all 4,913 worlds for all 35 triples of
allowed probes, and verifies the conditional target-pair possibilities
for all six target pairs and all subsets of zero, one and two probes.
It independently scores actual Rust wire replies using direct polynomial
evaluation, while both reference policies use only observation history
and Lagrange interpolation (different probe triples). No hidden
coefficients enter those policies.

## Matched public diagnostics

65 deterministic sampled worlds, including four boundary worlds, paired
with six target pairs cyclically. Six policies consume exactly four
actions each: two interpolation policies, direct target probes (three
invalid calls plus zero submission), constant zero after repeat probing,
seeded random probes and guesses, and a two-distinct-probe linear
hypothesis with a repeated probe. Separate budget-3 reference sessions
exhaust without submitting. All observations/status/errors are compared
to the independent Python model. Tests cover malformed wire/arguments,
zero budget, invalid residues, request quota, terminal pipelining and
all 4,913 Rust worlds at one target pair. The sampled controls are
descriptive, not an estimate under the uniform prior or a human baseline.

CI preserves 455 raw request/response trace records (390 matched plus 65
budget-3), with digest and executable hash in logs, per-toolchain archive
for 14 days. The diagnostic is public operator-only; never supply traces
or coefficients to a test subject. These are not authenticated run
receipts and do not independently attest provenance. No secret assets,
human/model calibration, formal isolation, structural generator holdout,
Web parity or official D2 acceptance is claimed. Next: independent
structural law families and integration into a new calibration manifest
without altering calibration-v1; #41 real browser validation remains separate.
