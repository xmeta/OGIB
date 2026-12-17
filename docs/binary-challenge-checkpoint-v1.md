# Signed public challenge transport evidence v1

Partial #3/#4/#58; connects #75's challenge gateway and #74's
Ed25519 key validation/signature primitives. This is a public
operator diagnostic, not live actor authentication, independently
attested execution, a durable reservation registry, or an official
score. No historical plan, wire, task, scoring or receipt changes.

## Operator procedure

Use trusted local source, a matching trusted evaluator executable,
trusted OpenSSL 3 and a separately controlled Ed25519 key. The
bounded file acquisition and trust assumptions from #70/#74 apply.
Do not execute any evidence file or use keys supplied by an archive.
Private key must be an owned private single-link regular file in
a trusted directory. No real evaluator keys are allocated by tests.

```sh
python3 scripts/binary_challenge_checkpoint.py prepare TEMPLATE > PLAN
sha256sum PLAN
# Retain the exact plan SHA-256 independently BEFORE running the gateway.
# Use the prepared PLAN with binary_challenge_gateway.py and the fixed client.
python3 scripts/binary_challenge_checkpoint.py sign OUT EXPECTED_PLAN_SHA \
  TRUSTED_EXE TRUSTED_PUBLIC.der EXPECTED_KEY_SHA TRUSTED_PRIVATE.pem > SIGNED
python3 scripts/binary_challenge_checkpoint.py verify SIGNED OUT EXPECTED_PLAN_SHA \
  TRUSTED_EXE TRUSTED_PUBLIC.der EXPECTED_KEY_SHA
```

Prepare replaces the task run_id with 128 random bits, lowercase
hex, and serializes the exact outer plan. Caller retains its digest
before execution; no implicit trust-on-first-use or nonce inferred
from evidence. Sign/verify require that separately retained expected
digest and exact 32-hex run_id. This is a distinct plan per attempt
under the random generation assumption, not a durable global
reservation, replay-prevention service or anti-rollback log. Reuse
of the same prepared plan is not prevented. The expected plan and
key pin must be supplied by the independent trusted operator; a
malicious trusted operator can generate consistent fabricated records.

## Acquisition, signing and verification

Only the exact five regular single-link files are acquired:
plan.json, receipt.json, actions.bin, observations.bin, challenges.bin.
Use pinned inode reads through trusted procfs, per-file caps from
the gateway/plan, directory metadata checks, exclusive copies in a
private temporary directory and existing strict receipt replay.
Reject missing/extra entries, links, special files, size violations
and detectable mutation. No general ZIP support, atomic multi-file
snapshot, hostile-filesystem protection or storage I/O time guarantee.

Record the expected plan SHA, run_id, trusted matching component
digests, exact five-file byte/hash inventory and recomputed gateway
receipt, including original grading and challenge transcript digest.
The signer replays actual evidence before signing a domain-separated
canonical JSON payload. Signatures and trusted public point validation
reuse the #74 implementation. Signer checks generated signature
against independently pinned public key before returning it.
Envelope uses its own kind public-binary challenge checkpoint,
distinct from the calibration suite checkpoint. Checkpoint file
acquisition capped at 64 KiB. Verifier requires canonical encoding,
exact metadata, pinned canonical Ed25519 key, valid signature, and
complete equality with a fresh bounded replay of the supplied files
under the separately pinned plan. No signature-only acceptance,
automatic key selection, legacy fallback or unsigned downgrade.
Output is stdout; atomic publication is caller-managed.

A valid signature establishes that a holder of the trusted signing
key endorsed the exact evidence. It does not attest that the
observations were processed by an intelligent agent, that live
challenge generation or deadlines were genuine, or that the original
process tree was isolated or measured. The signer still trusts the
operator and the replay implementation. Same-plan replay of an
unchanged valid signed result is possible. Key management, durable
registry integration, cgroup-contained challenge execution and
external trusted resource measurement remain open. No new dependencies.

## Local tests

Six actual Rust gateway sessions (two independently prepared plans
for each of opaque-goal, bilateral and civilization) were signed and
replayed with disposable temporary keys. All six test methods passed.
Tests check distinct run IDs, identical original action/observation
bytes for matched runs, cross-attempt rejection with either plan
pin, a coherently rewritten transcript and recomputed unsigned
receipt, forged signature, wrong key, domain/algorithm/official
flag mutation, exact five-file acquisition, missing/extra/link/FIFO/
oversize input, bounded checkpoint and real CLI prepare/sign/verify.
The unsigned coherent transcript substitution still replays; it
cannot match the existing signed inventory, and rewriting that
inventory without the signing key fails signature verification.

Local cgroup v2 detected, but noninteractive sudo was unavailable.
No privileged local kernel fixture was run. The isolated measured
fixture uses a terminal hold for sampling, whereas the challenge
gateway requires terminal echo plus client write EOF; their lifecycle
integration needs a separate design and actual delegated CI tests.
Existing measured and historical gateway tests are not modified.
Formal gates #3/#4/#11/#58 remain open.
