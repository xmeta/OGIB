# Attempt-bound public calibration evidence v1

Partial #3/#4/#58. This opt-in execution mode remedies the fixed
per-case IDs of the historical public suite. It is identity binding,
not authentication or a proof that an evaluator actually ran. No
change to the frozen 24-case manifest, policies, action budgets,
task/wire semantics or scoring. All official gates remain open.

## Operator workflow

Use the trusted operator-controlled SQLite registry from #71,
matching trusted local Python source and five independently trusted
local binaries. No external report submission, arbitrary executable
or downloaded registry database. Historical schema-2 summaries and
schema-1 registry plans remain supported by the legacy commands
with matching historical source/builds. The new mode explicitly
selects a schema-2 reservation plan and schema-3 suite summary;
SQLite storage schema stays 2. No migration or rewriting of prior
records. Component hashes change when source changes, so older
archives still require their own matching verifier checkout.

```sh
python3 scripts/calibration_registry.py init REGISTRY
python3 scripts/calibration_registry.py run-bound REGISTRY ATTEMPT_ID REVISION \
  tasks/public/calibration-v1.json NEW_OUTPUT_DIRECTORY \
  TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL TRUSTED_CIV TRUSTED_GRADER
python3 scripts/calibration_registry.py reverify-bound REGISTRY ATTEMPT_ID \
  OUTPUT_DIRECTORY TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL \
  TRUSTED_CIV TRUSTED_GRADER
```

The run-bound command generates a fresh 128-bit random nonce via
Python secrets.token_hex(16) before durable reservation. It is a
public identifier, not a cryptographic secret. The canonical
reservation includes this nonce, operator attempt ID, declared
revision, manifest digest, evaluator and local helper hashes. The
SHA-256 of that canonical plan is the expected binding. Derive each
64-character case run_id using SHA-256 of the canonical JSON array
["ogib-public-calibration-case-v1", binding, case ID, policy mode].
The outer filename and directory layout remain the original fixed
242-file tree. All task plans and receipts carry the derived run_id;
summary schema 3 includes the expected binding. It is not transmitted
to the evaluated policy or added to the Rust task observations.
The actual legacy Rust task executions and independent verifier are
reused without score changes.

The bound run re-verifies the suite via bounded ingestion, checks
the reservation/component identity, and commits a matching report
only through the existing transactional publication path. A legacy
summary cannot be accepted for a bound reservation, and a bound
summary cannot be accepted for a legacy reservation. reverify-bound
obtains the expected binding from an already verified trusted
registry record, not from the evidence supplied by the caller.
It checks matching current components before and after acquisition,
replays all cases from the private snapshot, and compares the entire
result against the stored report. Pending/invalid/legacy records
are not eligible. No fallback from bound to legacy verification.

This mode can distinguish fresh deterministic reruns whose raw
actions and observations are identical: their plans/receipts have
different IDs. Cross-attempt intact evidence substitution, wrong
binding, plan/receipt swap and summary downgrade/relabel are rejected.
A malicious trusted producer can still fabricate coherent traces and
recompute public hashes for a new binding. The nonce is not a secret
MAC key, the run_id is not echoed by the Rust executable itself, and
the result is not a signature. Neither the SQLite administrator nor
a restored backup is independently authenticated. Separate identity
and key custody, authenticated live wire, signed checkpoints, actual
resource accounting and isolation remain open. Existing ZIP verifier
supports only the historical unbound summary; use the directory
reverification command for bound evidence, not automatic schema
detection from untrusted content.

## Tests and evidence

CI keeps the historical calibration/registry/ingestion tests and
legacy archive unchanged. A separate artifact contains the bound
suite, trusted-operator registry copy and reports; the five binaries
for the same CI job remain in the historical calibration artifact.
The artifact is not a trusted registry source. Reverify using a
separately retained trusted registry and matching trusted build.

The six new test methods compare real legacy and bound executions
across all 48 cases (identical raw actions/observations, budgets,
status and scores; different plan/receipt IDs). A second actual
bound execution in another registry with the same attempt name
has a different nonce, binding, evidence digest and 48 case IDs.
Both verify individually, both cross-replays fail. Tests also
exercise stale intact suite substitution during execution (invalid
outcome), direct report mismatch at publication, per-family case
receipt and plan swaps, summary relabel, downgrade, malformed
nonce/binding and legacy fallback rejection. Actual registry-based
reverification is used; the substitution is a synthetic injected
mixup, not an external hostile process. No independent review or
production key provisioning is claimed by this increment.
