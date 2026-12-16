# D6 public source reconciliation pilot v1

Partial #5/#6/#57. First standalone D6 synthetic document task. Reconcile
four fields in a bounded set of source records, produce a machine-readable
report with evidence references. This is structured evidence reconciliation,
not natural-language research, software repair or full practical-work
coverage. All source rows are visible; no query/action budget, hidden
knowledge or external source access is claimed. Artifact size is fixed.
No new dependencies, no private cases, no external model calls.

Input: TSV rows (document ID 1..16, field 0..3, authority 0..2, revision
0..7, value 0..9). IDs unique; order is not evidence priority. Larger
authority wins, then larger revision within that authority. At maximal
rank, unanimous values resolve the field; divergent values require
conflict, not arbitrary selection. No rows means unknown. Lower-rank
records never resolve a higher-rank conflict. This is a declared
synthetic precedence rule, not a universal real-world rule.

Artifact: 16 bytes, magic OGD1 then four triples (value, first citation,
second citation) in field order. Resolved: value and any matching
highest-rank source, second=0. Conflict: value254 and two distinct
highest-rank witnesses with unequal values, either order. Unknown:
255,0,0 only. All four claims must pass. Partial flags are diagnostic.
Wrong, missing, cross-field, stale, or contradictory citations fail.
Alternative valid evidence is accepted, not exact reference bytes.

Public generator: three structural variants (resolved/conflict,
missing field, superseded conflict), 64 sequential seeds and u64 max.
All have stale high-revision lower-authority distractors and equivalent
top-ranked citations. Public reference sees document rows only. CI
exports actual Rust documents, independently solves them in Python,
checks alternative citations, latest-revision-only and zero controls,
one-field witness corruptions, malformed artifacts and bounds.
195 cases, 390 positive artifact executions, 780 negative witness
mutations and 390 weak-control executions per toolchain. Generator
parameters are operator input, not provided to the reference.
The operator CLI exits0 pass,1 valid-format failure,2 invalid invocation
or artifact encoding; no code from artifacts is executed. No secure
isolation, provenance attestation, hidden families, human/AI calibration,
formal D6 acceptance or official score. Existing calibration-v1 frozen.

Run: cargo build --locked --offline --example source_reconciliation
then python3 scripts/test_source_reconciliation.py target/debug/examples/source_reconciliation.
The next D6 step is a realistic multi-document workflow with bounded
retrieval and independent evidence verification, including misleading
text and tool-generated artifacts. D7 standalone remains open.
