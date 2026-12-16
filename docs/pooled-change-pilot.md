# Public pooled change detection diagnostic v1

Partial #6. Existing hybrid v1 generator and historical results remain
unchanged. Same six worlds, 50 visits each, one possible change per world,
parity sensor, initial full query for each world, mandatory submission on
each visit. New shared recheck budget 0–6 (total cap 306–312), same 13-byte
declared carry for all new conditions: six laws, six per-world recheck
counts, one global count. Local(q) restricts each world to one recheck
and requires cap6, reproducing hybrid(q). Pool(early,reserve) queries on
a visible residual if any shared slot remains, or audits an unchecked
world at early if total spent < cap-reserve, or at visit39 if a slot
remains. The reserve constrains early scheduled audits, not residuals.
All decisions use only current view, counts, and the fixed policy
parameters. Sequential world order resolves simultaneous requests; no
global optimization, no hidden truth, grade, or scenario used for
decisions. In particular a previously checked world may receive a
second query at the expense of a different world.

Compare paired 64 public seeds, same 312-action cap. Report prediction
accuracy, actual actions, repeated rechecks, correction and error
counts by kind. Explicit comparison with local37 (best within the
prior reviewer’s exploratory 64-seed sweep) prevents claiming pooling
is always better. Neither this sweep nor the fixed known late audit
at 39 establishes out-of-distribution optimality. Pool parameters
chosen for diagnostics, not tuned on hidden data. Seed correlation
precludes treating predictions as independent statistical samples.

The separate verifier checks byte carry, exact policy schedule,
episode membership, grade, logical writes and resource counts, using
the shared public world generator. Tests all four scenarios, 65 seeds,
five local schedules and four early schedules across every legal
cap/reserve combination; checks prior local equivalence, endpoint
equivalence, repeated checks, malformed records and trace mutations.
CI prints 40 paired summary rows. No claim of actual external process
reset, arbitrary agent isolation, compute fairness, multiple changes,
stochastic sensors, unknown-family generalization, strict FC or
official qualification.
