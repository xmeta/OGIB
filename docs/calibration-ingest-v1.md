# Bounded public calibration evidence ingestion (Linux)

Partial #3/#4/#58/#62. The existing schema-2 calibration verifier
expects trusted local paths. A file named receipt.json could instead
be a symlink, hardlink, FIFO or oversized object. Do not directly
feed downloaded evidence paths to that verifier. This additional
operator entry point copies exactly the registered suite into a
fresh private directory, then invokes the unchanged historical
verifier on the copied data. It does not execute files supplied by
the evidence tree, change scoring, or change frozen calibration-v1.

## Operator contract

Linux with trusted procfs, ordinary local filesystem, Python standard
library. The named suite directory's **parent path**, temp directory,
current verifier source and explicitly supplied five matching binaries
must be trusted by the operator. Use separately trusted matching
builds, never execute an arbitrary downloaded grader. For historical
evidence the verifier and its component hashes must match that revision.
Do not run this on an adversarial filesystem or as root to bypass file
permissions. No archive extraction, arbitrary agent execution, hidden
assets, network access, signature or independent custody is provided.

```sh
python3 scripts/calibration_ingest.py REVISION SUITE_DIRECTORY \
  TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL TRUSTED_CIV TRUSTED_GRADER
```

Input is the suite subtree, not the enclosing archive/bin. The operator
may place downloaded public data under a trusted parent first, without
executing it. Successful stdout is JSON with source snapshot inventory
(path-relative byte count and SHA-256 per file), total count/bytes and
the fully recomputed historical summary. Invalid input produces no
successful report. The CLI catches ordinary file, data and runtime
errors (exit 2); unexpected exceptions also cannot publish a success.
This is consistency evidence, not proof of how bytes were produced.

## Acquisition

Open directories using O_DIRECTORY/O_NOFOLLOW, then resolve fixed
child names relative to held directory descriptors. The root's final
name is not followed if it is a symlink (including trailing slash
normalization); earlier path components are trusted, not audited.
Require the exact root and per-attempt entries derived from the
hash-frozen manifest, no arbitrary recursive traversal. Use bounded
scandir accumulation and reject unexpected names immediately.
There are 242 files and 48 child directories, with a 400-file and
20 MiB aggregate cap and existing per-file limits.

Pin each entry with Linux O_PATH/O_NOFOLLOW, fstat it, and reject
nonregular or multiply linked objects before opening for data I/O.
Reopen only the pinned regular inode through trusted /proc/self/fd;
no path-based read after this check. Use nonblocking and close-on-exec
flags. Verify descriptor identity, metadata and size before/after
read and compare the current relative name. Limit actual bytes read,
not only the stated size. Compare directory metadata before/after
acquisition. Missing procfs, failed metadata checks, or I/O errors
invalidate acquisition. Temporary private copy is removed on return
or exception. All scoring reads use that copy, not original paths.

These are per-file pinning and ordinary mutation checks, NOT an atomic
source-tree snapshot: an already copied file can be modified later,
and a coherent replacement before acquisition can pass. The report
binds the bytes actually copied and scored, not a statement that the
source remains unchanged. Concurrent same-UID writers of the private
temp directory, hostile mounts/procfs, inaccessible or blocking
filesystems, system-wide resource exhaustion, and privileged races
are outside the contract. No wall-clock bound for arbitrary storage
I/O or host compromise is claimed. The historical verifier still
uses trusted executable paths and subprocesses; the ingestion step
does not attest these or sandbox them.

## Verification evidence

Run the actual 48 calibration sessions on trusted Rust binaries;
test clean ingestion against direct historical verification, exact
242-file inventory, and the existing reference/zero results. Then
exercise symlink file/root/directory, hardlink, FIFO without writer
(subprocess timeout), oversized sparse file, extra root/child entry,
missing file, aggregate byte bound, change during read, inode
replacement after pin (with FIFO), snapshot isolation from subsequent
source mutation, and modified summary. Mutation timing is injected
in the Python harness; not a kernel-race proof. All malformed fixture
data is synthetic/public. No executing downloaded or adversarial code.

CI runs these tests after existing calibration and mutation checks,
and archives the bounded ingestion result alongside the original
suite for both toolchains. The original schema, scores, receipt
components and manifest are unchanged; older archives are not rewritten.

## Formal runner residuals (current public scope)

| Area | Evidence / present improvement | Remaining formal gate |
|---|---|---|
| Independent grade | #45 differential grade and #62 per-case verification; #65–69 public separate table comparisons | Authenticated live grade, independent administrator, all-domain coverage |
| Evidence input | This wrapper: bounded exact tree, link/special-file rejection, private copy | Archive extraction, trusted mount/parent, immutable independent custody, signature/registry |
| Protocol causality | #43 binary gateway pending-byte rejection, quotas, prefix verification | Atomic causal boundary and timing/size/error side-channel audit; newer FC tasks not integrated into external gateway |
| Isolation and cleanup | #44 fixed DynamicUser/cgroup clients, 17 probes, cleanup records | Supervisor death/all exceptional paths, arbitrary agent security audit, no official execution |
| Resources | #44 worker/judge separated controls and samples | Full system cumulative CPU/GPU/time/API/storage/subagent/retry accounting and external enforcement |
| FC validity | #65–69 public joint, grammar, repair, uncertainty diagnostics and independent reviews | Unknown action/goal conventions, sealed independent families, non-task-aware calibration, independent counterpart |
| Acceptance | exact-head CI, independent review, main regression, Issue sync for increments | #3/#4/#11/#58 remain open; no official scores |

Next prioritize a bounded causality/transport fault test and a durable
attempt registry with explicit trust assumptions, followed by
independent isolation audit. Do not mistake additional public fixture
counts for formal acceptance.
