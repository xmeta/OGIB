# Public challenge-bound binary gateway v1

Partial #3/#4/#58, separate opt-in public transport profile. It
extends the existing binary gateway's best-effort pending-byte checks
with a fresh 128-bit challenge for every released observation and a
terminal acknowledgement. Existing gateway/task plans, Rust wire
protocols, scoring, receipts, and frozen public calibration remain
unchanged. No arbitrary agent execution, hidden assets, official
evaluation, or cryptographic actor authentication.

## Operator contract

Linux/Python standard library, trusted source, trusted explicitly
selected local evaluator executable and private operator-controlled
plan/output directories. Only distinct FIFO pipe inodes; no named
pipe provenance or sandbox claim. The operator provides an external
trusted test client. The program does not launch a client. Plan
is the exact JSON object:

```json
{"schema":1,"kind":"public-binary-challenge","gateway":{...}}
```

gateway is the complete original schema-1 binary gateway plan,
including task, family, wall_ms, action and observation byte caps.
The outer envelope is not a replacement historical plan.
Invocation: python3 scripts/binary_challenge_gateway.py EXE PLAN OUT
with the client pipes on stdin/stdout. Successful exit 0, transport
failure 2 and no successful receipt. OUT must not already exist.
The final receipt is operator-only, not sent to the client.

## Framing and sequencing

For each original observation (initial or subsequent), verify the
evaluator's bytes against the separately implemented prefix predictor.
Only then generate a fresh random 16-byte token using secrets.token_bytes.
Abort on any token repetition within this exchange or more than nine
rounds. Send original observation bytes, one byte (0 = action follows,
1 = terminal acknowledgement), and token in that order. Initial
and subsequent observation lengths are the original family-specific
transport lengths. The control byte is transport metadata, but its
possible semantic leakage is not audited; this is public diagnostic
evidence, not strict-FC qualification.

For a nonterminal observation require exactly its token followed by
one original action frame (including the original variable-length
prefix for civilization). Reject wrong/stale token, truncation,
premature EOF, detectable queued data, invalid prefix and quota
violation. Only then forward the original action to the trusted Rust
process. No challenge or extra control byte is forwarded to Rust.
A terminal observation is released only after the evaluator closes
stdout and exits successfully. Client must echo its terminal token
and close its write pipe; trailing data, missing echo or missing EOF
within the deadline invalidate the attempt. No further task action
is executed. Original action/observation caps and exchange deadline
remain in force. The original deadline now includes challenge
round trips and terminal acknowledgement; do not compare its measured
time directly to the old transport. Direct child kill/wait on normal
exception paths, fd restoration; no descendant cleanup or supervisor
crash guarantee.

This protocol prevents intact stale-token reuse and requires possession
of the current token before an action is accepted. Under assumptions of
unpredictable generation and no token disclosure, a prechosen echo
guesses the 128-bit token with probability 2^-128. This does not prove
the client actually inspected or understood the observation; precomputed
actions sent with the current token remain possible. It also does not
remove evaluator-side races or side channels, attest token generation
or timing offline, authenticate an evaluator or client identity,
protect a compromised host, or prove all causal ordering. Best-effort
pending-byte detection is retained. Tokens are public after release;
they are not signing keys or long-lived secrets.

## Evidence and accounting

The operator output consists of plan.json, actions.bin, observations.bin,
challenges.bin (sent-token/echo pairs in order) and receipt.json.
The receipt includes the exact original gateway receipt constructed
from original bytes and canonical inner plan, outer raw plan hash,
component and challenge transcript hashes, and separate transport byte
counts. Each round adds 17 outgoing bytes and 16 incoming bytes,
including terminal echo. At most nine rounds, 288 transcript bytes,
153 outgoing overhead bytes and 144 incoming overhead bytes. Thus
the largest original civilization exchange (1,504 action and 54
observation bytes) has 1,648 client and 207 evaluator-to-client bytes.
Task budget and scores exclude this transport overhead; report the
two counts separately. All other resource limitations of gateway v1
remain. No metering claim for CPU, GPU, memory or external API cost.

Offline verify(out, plan, exe) assumes trusted local regular evidence
files and matching trusted builds; no arbitrary archive ingestion.
Reconstruct the original task receipt, check transcript length,
unique tokens and matching echoes, exact counts, component hashes
and outer receipt. This is integrity/consistency evidence, not
cryptographic proof of live execution. A producer able to rewrite
all bytes can fabricate a coherent transcript. The #74 signature
path covers public calibration records, not this new gateway receipt;
integration and independently administered authenticated live runner
are residual work.

## Tests

Ten local test methods passed on real trusted Rust binaries and fixed
synthetic faulty evaluator processes, and the original five gateway
methods passed unchanged. Positive three-family sessions with grade
and original byte equality, zero budgets, maximum eight actions and
maximal civilization payloads with exact transport accounting. Fault
cases: wrong/stale/partial echo, disconnect, missing or incorrect
terminal acknowledgement, trailing bytes and missing EOF, pipeline,
caps and oversized action, wrong/truncated/premature/extra evaluator
output, timeout and nonzero evaluator exit, deterministic duplicate
nonce injection, malformed plan, aliased FIFO, receipt and challenge
trace mutation. Direct sleeping evaluator PID is absent after timeout
and the gateway exits 2 without receipt. No untrusted program executed.
CI adds the new test beside the unchanged original gateway tests.

Next: authenticated independently controlled evaluator/agent identity,
bind signed live receipts to registered attempts, fault-test descendant
cleanup and actual externally enforced cumulative resources, and audit
metadata/timing/error leakage. #3/#4/#11/#58 remain open.
