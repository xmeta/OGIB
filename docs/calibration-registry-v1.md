# Durable public calibration attempt registry v1

Partial #3/#4/#58. Operator-side SQLite registry for a **whole
48-session frozen public calibration suite attempt**, not a generic
agent-run service or official score. The existing manifest, per-case
run IDs, receipts, policies and verification semantics are unchanged.
Uses Python's standard-library SQLite, existing bounded ingestion and
trusted local binaries. No network or untrusted client execution.

## Contract and commands

Use a private operator-owned directory on a trusted ordinary local
filesystem, with trusted Python/SQLite, matching verifier source,
manifest and binaries. Keep the database, its journal and the evidence
directory inaccessible to evaluated agents. The parent path and
concurrent writers with the operator UID are trusted. The database
must be a private owned regular file with a single link. Do not open
a downloaded untrusted database as a registry.

```sh
python3 scripts/calibration_registry.py init REGISTRY
python3 scripts/calibration_registry.py run REGISTRY ATTEMPT_ID REVISION \
  tasks/public/calibration-v1.json NEW_OUTPUT_DIRECTORY \
  TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL TRUSTED_CIV TRUSTED_GRADER
python3 scripts/calibration_registry.py inspect REGISTRY ATTEMPT_ID
```

Init uses exclusive creation, never resets an existing registry.
An attempt ID is 1–64 ASCII letters/digits/underscore/hyphen. Run
validates the frozen manifest and hashes trusted inputs before
reserving the ID. A reservation stores the canonical plan and its
SHA-256, binding the attempt ID, declared revision, frozen manifest,
five binary hashes and local Python verification-path hashes. Source
revision is declared, not independently proven. Only after a committed
reservation does the wrapper run the actual historical suite into a
new output directory, perform bounded ingestion and recompute the
score on the private copy. The component hashes are checked again.
The CLI has no import or arbitrary report submission operation.
Existing direct diagnostic commands remain available but do not
constitute registered runs.

## State and transaction semantics

- Pending: a committed reservation without a terminal outcome.
  Never count as verified. The same ID cannot be reserved again.
- Verified: a matching, freshly verified suite report is committed
  with its plan hash, report hash and canonical snapshot inventory hash.
- Invalid: execution/verification failed or exact snapshot evidence
  already occurs in another verified attempt. Not a failed model score.

Use BEGIN IMMEDIATE, foreign keys, unique ID and evidence constraints,
DELETE journal mode, synchronous FULL and recursive_triggers=ON on
every registry connection (foreign keys and recursive triggers checked). Init
also fsyncs the database parent after creation. Plan and terminal
outcome are separate append-only WITHOUT ROWID tables; update/delete
triggers reject ordinary mutations. BEFORE INSERT guards reject a
conflicting reservation ID, outcome ID or non-null evidence digest
before SQLite conflict resolution, including REPLACE, UPSERT and
INSERT OR IGNORE even on a separate connection with recursive triggers
disabled. WITHOUT ROWID removes the implicit replacement key. The
pre-merge database schema 1 is not accepted by the corrected schema 2
implementation; no automatic migration or reset. The report/plan
format and historical suite manifest are unchanged. A concurrent duplicate reservation or terminal
publication fails rather than overwriting. Commit stores the report and
outcome together. Inspect reconstructs the persisted state and checks
stored hash bindings; it does not execute the suite or reverify the
external evidence files.

Ordinary exceptions during execution/verification record invalid.
Process death, publication failure or an unavailable database can
leave pending records. No automatic resume, deletion, reset, reclamation
or conversion of pending to success. An operator must investigate and
use a new explicitly allocated ID for a fresh trial; pending remains
visible via inspect. Do not infer that a pending trial never ran.
The SQLite transaction test kills a subprocess before commit and
reopens the database; not a proof against disk/controller power loss,
filesystem faults or every crash point. Durable commit is conditional
on SQLite and filesystem guarantees.

Duplicate content means exact canonical inventory of all 242 paths,
sizes and hashes, independent of filesystem location. Reuse of
identical evidence under another ID cannot be counted twice in this
registry. A genuine rerun of this deterministic suite can produce
identical evidence and is conservatively rejected too; the registry
cannot distinguish it from reuse. Different coherent contents or
different databases are not detected as duplicates. Per-case run IDs
are historical fixed IDs; the new ID binds the outer operator attempt,
not an independently authenticated challenge embedded in the old
wire protocol. This is local administrative control, not proof of
execution, signature, independent custody, anti-rollback storage or
global deduplication. An administrator can modify or replace SQLite,
drop triggers, recompute hashes or restore an old backup. No guarantee
against that threat. No timestamps, cost aggregation, retry lineage,
automatic recovery or database-wide audit in v1.

## Tests and CI

The existing public calibration step creates a fresh database, runs
the actual 48-session suite via the registry, reopens and inspects the
attempt, and compares the two JSON reports. It retains the existing
historical replay, mutation and bounded ingestion tests. New tests
exercise actual registered execution, duplicate evidence under
different IDs, reservation binding, failure consuming an ID, component
change, concurrent processes reserving the same ID, abrupt subprocess
death with uncommitted outcome, append-only triggers, private-path and
schema restrictions and detection of inconsistent stored report hashes.
Independent review found that the original UPDATE/DELETE triggers
alone allowed implicit deletions through INSERT OR REPLACE. Regression
tests exercise the actual schema with both recursive trigger settings,
check the original plan/report/evidence bytes and pending state remain
unchanged, reject hidden rowid access, and confirm that normal
reservations and duplicate-evidence invalid outcomes still work.
Database and report are archived alongside the public suite for 14 days.
Archive copies are evidence, not automatically trusted operational DBs.

## Remaining gates

#3/#4/#11/#58 remain open. Next: authenticated attempt-specific
challenge/receipt binding, independently retained registry identity and
signed checkpoint, bounded archive extraction, complete resource
accounting, actual transport causality and abnormal cleanup tests,
and independent evaluator/agent isolation audit. No arbitrary
untrusted clients, official evaluation or sealed assets authorized
by this public increment.
