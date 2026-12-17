# Bounded public calibration ZIP verification v1

Partial #3/#4/#58. Verify the suite subtree from a public calibration
CI ZIP without extracting or executing the surrounding binaries.
The historical schema-2 suite verifier and frozen manifest are
unchanged. This is a restrictive Linux operator input profile,
not a general ZIP extractor or proof of execution.

## Contract

Use trusted local verifier source and five separately trusted matching
binaries, a trusted local filesystem/procfs, and an operator-controlled
parent directory. Do not execute binaries from downloaded archives.
The archive is an untrusted single-link regular file; the existing
bounded acquisition helper pins it and copies at most 20 MiB into a
private temporary directory. No network or arbitrary agent execution.

```sh
python3 scripts/calibration_archive.py REVISION ARCHIVE.zip \
  TRUSTED_TEXT TRUSTED_OPAQUE TRUSTED_BILATERAL TRUSTED_CIV TRUSTED_GRADER
```

Archive member names use the CI layout: suite/manifest.json,
suite/summary.json, and the exact 48 registered attempt subtrees
and plan files (242 required files). Optional directory markers
and known surrounding files (five bin executables, bounded-ingest
report, registry database and registered/reopened reports) are
allowed. The surrounding files are ignored: their contents are
never decompressed, verified as executable/database data, or
copied to the extracted suite. Other names fail closed. Output
is a JSON report with the SHA-256/size of the acquired ZIP,
ignored member names, and the recomputed bounded-ingestion report.
No success report on invalid input.

## ZIP input profile and resource bounds

- Single disk, ordinary end-of-central-directory record, no
  archive comment or trailing bytes; 20 MiB input, 256 KiB central
  directory and 400 members. Before ZipFile parsing, walk and count
  actual central records, bound names/extra fields and reject control
  or non-ASCII names. This deliberately excludes many valid general
  ZIP archives, including ZIP64 end records. Reject the locator
  signature at exactly 20 bytes before the ordinary EOCD before
  constructing ZipFile, even inside a central member comment.
  Otherwise Python can reinterpret the previously checked directory.
  After parsing also compare its directory start and member count
  with preflight (defense in depth, not the allocation bound).
- Unique exact ASCII names, no absolute/traversal/ambiguous paths,
  symlinks, special types or unexpected entries. Fixed layout only.
  Stored and deflated members; limited flags, no encryption.
- Compare local headers with central names, flags, compression,
  CRC and size fields (allow zero fields when the data-descriptor
  flag is set). Reject aliased/overlapping local headers and data.
  Data descriptors and inter-member gaps are not parsed or used as
  extraction instructions. No general structural ZIP certification.
- Before reading suite contents enforce historical per-file limits
  and 20 MiB cumulative uncompressed size. For required files,
  read bounded compressed data and use bounded raw deflate with
  maximum output cap+1; require completed stream, no unused data,
  exact actual length and CRC. Do not trust only declared length.
- Write only allowlisted data files to a fresh private directory
  with exclusive creation. No extractall, permissions restoration,
  executable bit, link creation, or arbitrary destination path.
  Run existing bounded suite ingestion and historical verification
  against this copy. Private files are removed on normal return
  or exceptions.

The archive hash identifies the bytes actually acquired; it is not
a trusted reference digest or signature. Ignored files and directory
marker payloads are not CRC/inflate validated. This verifies only
the suite, not the whole archive's contents or registry records.
A coherent fabricated suite can still verify; independent custody,
attempt-specific authenticated inner receipts, anti-rollback,
trusted source/build provenance and signatures remain open. Trusted
filesystem and private temporary-directory assumptions of #70 apply;
not a wall-clock bound on storage I/O or a sandbox.

## Tests

CI creates local ZIP fixtures from the real 48-session public
calibration suite. Stored/deflate and streaming data-descriptor
variants reverify all 242 files and match the direct ingestion result.
Tests reject traversal, absolute paths, duplicates, missing/extra
members, special types, size/count limits, malformed central counts,
NUL names, local header mismatches, overlapping members, corrupt CRC,
underreported inflate length, symlink/FIFO sources and invalid score
summary. The FIFO CLI test has a subprocess timeout. The surrounding
binary and database names can contain inert non-executable test bytes
without being interpreted as such. This is not a downloaded GitHub
archive replay or an independent source checkout test.

Local additional CLI replay used a real locally built ZIP containing
all five trusted executable files as ignored members: 11,463,041
bytes compressed, 242 suite files/89,794 bytes and 48 verified
rows. No archived executable was selected by the verifier. The
seven initial test methods passed. After merging #71, repeated the
actual registry-run suite and packed all nine surrounding entries,
including the registry database and both registry reports.
ZIP 11,507,207 bytes, SHA-256
`1da089c04df03342304f995e333d9f40a3a30e25f4ec37845088fab2fcc36572`;
all 242 files/89,794 bytes, 48 rows, and exact equality with the
direct bounded-ingestion report. All seven initial methods passed again. The mandatory independent
review subsequently identified the alternate ZIP64 directory
interpretation. A regression fixture with 6,001 entries and a
central directory larger than 256 KiB hidden behind a one-entry
ordinary directory confirms rejection before invoking ZipFile;
a malformed locator with the same signature is also rejected.
Existing #70 and #71 evidence/registry contracts remain unchanged.

Next: verify an exact downloaded artifact digest and compatible
source/build in an independently controlled environment; authenticated
attempt receipts, causal transport fault tests and complete resource
accounting remain open. #3/#4/#11/#58 formal acceptance unchanged.
