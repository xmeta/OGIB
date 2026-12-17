# Signed public calibration checkpoint v1

Partial #3/#4/#58. Ed25519 signatures over an exact, reverified
public calibration registry entry. This authenticates a checkpoint
relative to a separately trusted public key; it is NOT authenticated
live execution, independent custody, a trusted timestamp, or official
evaluation. No manifest, scoring, registry storage schema, policy,
or wire semantics change.

## Trust and operation

Use Linux with the existing bounded-ingestion filesystem/procfs
assumptions, trusted Python/SQLite and a trusted OpenSSL 3 CLI on
PATH (including its configuration/providers). No new Python or Rust
dependencies. The operator owns a trusted registry and matching local
verifier/executable builds. The signing authority must keep its
private Ed25519 PEM key in separately controlled private storage
and explicitly authorize signing; the signing code does not provision,
search, export or archive keys. Private key path and parent, including
concurrent same-UID writers, are trusted. An unencrypted private PEM
in a private single-link owned regular file is required for this
noninteractive operator tool. Do not use this prototype as a
production key management service.

The verifier must obtain the **SHA-256 of the trusted public DER key**
and the **expected reservation plan SHA-256** through trusted separate
channels, not from the checkpoint or the archive that contains it.
The public key file is an explicitly supplied trusted local file,
exactly the 44-byte Ed25519 SubjectPublicKeyInfo DER form. A matching
pin alone is not sufficient: require canonical curve-point decoding,
reject negative-zero encodings, and require a nonidentity point of
exact prime order L (compute [L]A and check identity). The public
arithmetic follows RFC 8032 sections 5.1/5.1.3; signing and signature
verification remain OpenSSL operations. This rejects all small-order
and mixed-order public keys; normal trusted key generation and custody
are still mandatory. OpenSSL pubcheck alone is not sufficient for
this profile. No embedded
or automatically selected keys, certificate trust-on-first-use,
unsigned fallback, or algorithm negotiation.

```sh
python3 scripts/calibration_checkpoint.py sign DB ID SUITE \
  TRUSTED_PUBLIC.der EXPECTED_KEY_SHA EXPECTED_PLAN_SHA TRUSTED_PRIVATE.pem \
  TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL TRUSTED_CIV TRUSTED_GRADER \
  > checkpoint.json

python3 scripts/calibration_checkpoint.py verify checkpoint.json \
  TRUSTED_PUBLIC.der EXPECTED_KEY_SHA EXPECTED_PLAN_SHA
```

Before signing, the registry entry must be verified, match the
expected plan hash and public calibration schema, and have consistent
canonical plan/report/inventory hashes. Reverify the actual suite
using the separately supplied matching binaries and private bounded
snapshot; compare the entire result with the registry's stored report
and confirm component and entry consistency. For the optional bound
schema, require the #73 registry's reverify_bound path. Do not infer the binding from input evidence or fall
back to legacy. The signer verifies its own generated signature
against the pinned public key before emitting an envelope. A wrong
private key or algorithm therefore cannot publish a signed result.

## Format

Canonical JSON uses the historical suite's sorted ASCII JSON encoding,
newline included, and strict duplicate-key rejection. Envelope:
payload plus lowercase 128-hex-digit signature. Payload schema 1:
kind ogib-public-calibration-checkpoint-v1, algorithm Ed25519,
public_key_sha256, and the complete registry inspect entry.
The signature covers the exact canonical payload bytes, including
the domain, algorithm, key pin, plan, attempt identity, component
hashes, complete ingest report and evidence/report hashes.
The reservation and report schemas are checked separately, including
bound summary binding if applicable. Verify uses the externally
provided key pin and expected plan digest, verifies the signature,
then checks the entry's internal identities and canonical hashes.
Successful verification emits the authenticated payload only.

Untrusted checkpoint acquisition reuses pinned single-link regular
file ingestion with a 512 KiB limit and private temp directory.
Canonical encoding is required; unexpected fields, wrong domains,
wrong keys, malformed signatures, oversized input and inconsistent
identities fail closed. OpenSSL invocations are bounded to 10 seconds,
with no shell or interactive stdin. No private key bytes are copied
into the checkpoint or printed. Output files are caller-managed
(stdout redirection is not atomic or durable publication).

Verification authenticates the signed checkpoint, not the external
files or a live process; compare/reverify the underlying evidence
separately to establish that the supplied data matches the checkpoint.
The trusted signer and registry could collude or produce fabricated
but consistent evidence. A valid signature on an old checkpoint is
still valid for the same expected reservation; this is not anti-rollback
storage, freshness, trusted time, revocation, certificate authority,
global deduplication, or authenticated inner wire. Key custody,
rotation/revocation and independent expected-plan retention are
operational prerequisites, not established by public CI. No official
key generation or secret allocation has occurred.

## Tests and evidence

Test methods create disposable Ed25519 keys in a private temporary
directory, delete them on cleanup, never publish private keys or
treat them as evaluator authority. Test real registered 48-session
suite signing and CLI verification, wrong key/plan, coherent hash
recalculation without the signing key, a valid signature under a
different untrusted key, changed fields/signature, malformed or
noncanonical data, oversized/symlink inputs, invalid/missing
evidence, wrong private key, pending/invalid record, schema mismatch
and timeout. Tests do not create production trust anchors.

Independent review found that a pinned identity public key could
pass OpenSSL verification with a degenerate signature for unrelated
messages. Regression tests require rejection before signature
verification even with the correct key pin; canonical RFC vectors,
normal generated keys, noncanonical and noncurve encodings, pure
torsion and mixed-order translations are also checked.

Local OpenSSL 3.5.7/Python 3.14.6: nine initial methods passed on the
actual legacy registered suite (48 rows/242 files); nine passed
again with #73's integrated-branch registry code and actual bound
suite. After #73 merged, regenerated both real suites on main
92246272ed3116cbedea15db9fea20bd0ab17b1b and ran all nine methods
against each (18/18, including CLI sign/verify). CI runs the tests against both the legacy registered suite and the
bound suite. No downloaded ZIP or production evaluator key used.
The same test file works with either schema and checks actual
registered re-verification, not just synthetic signature bytes.
After the mandatory key-validation correction, all 11 methods
passed against each real suite (22/22). Local differential
comparison against the installed libsodium 1.0.21 (not a runtime
dependency) agreed for 3,084 points: 512 prime-order positives,
512 mixed-order 2L negatives, 2,048 deterministic arbitrary
encodings (135 accepted, 1,913 rejected), and 12 boundary
negatives. Reproduce with python3 scripts/compare_ed25519_points.py
on a trusted libsodium >=1.0.21 environment. Older versions have
documented mixed-order validation issues:
https://github.com/jedisct1/libsodium-doc/blob/master/advanced/point-arithmetic.md
The exact old implementation also accepted two coherent variants
of a real bound report with the pinned identity key, while the
corrected implementation rejected both before signature verification.
Differential agreement is not a formal proof or independent review.
Independent re-review pending. Formal #3/#4/#11/#58 acceptance remains open.
