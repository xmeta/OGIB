# Live public pilot harness v1

Scope: #3/#4 partial progress. This is a trusted local POSIX (Linux/WSL) harness for the existing numeric pilot. Unlike fixture replay, a trial plan contains no commands: the selected built-in policy receives only validated observations and chooses each action after the preceding response. It is not a general untrusted-agent launcher, not an official benchmark, and not OGIB-FC (the current pilot intentionally uses task-specific semantic labels and policies).

## Run
```sh
cargo build --locked --offline --example pilot_session
python3 scripts/live_pilot.py target/debug/examples/pilot_session plan.json new-output-directory
```
Plan (replace the declared revision with the real revision):
```json
{"schema":1,"run_id":"live","repeat":0,"domain":"causal","seed":"42","budget":3,"source_revision":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa","policy":"reference-v1"}
```
Supported policies: reference-v1 (task-aware, observation-driven) and zero-v1 (submit zero). Both are trusted in-process Python code, not arbitrary external agents. Plan identity is operator-authored; global repetition uniqueness and attestation remain pending. No commands or seed are passed as policy arguments. This interface separation is not access control: trusted policy code executes in the evaluator process. Public seeds, generator and answers are not hidden.

The evaluator launches a fresh trusted Rust process per trial. It validates the initial response and each subsequent response against a separate Python reference (including strict UTF-8, exact types, fields, status and action count) before exposing them to the policy. The reference can now validate a running prefix; the fixture runner still requires a terminal transcript by default. Responses are consumed via nonblocking POSIX pipes with a single monotonic I/O deadline (15 s), a 1,024-byte response-frame cap, 524,288 total response bytes, 1,024 requests and 128 bytes per request. Extra buffered frames, already queued stdout bytes or EOF before a complete next request is sent, and any bytes after terminal are rejected. The nonblocking pre-write checks and readiness monitoring detect observable premature output across read-chunk boundaries. They are not atomic with the write: a child can emit output between the final check and the write, so this is best-effort regression detection for trusted evaluators, not proof of causal request/response ordering. A future protocol should bind responses to fresh per-request challenges/nonces and authenticated sessions, with separate validation; that is not implemented here. Direct child is killed/reaped on error; stderr is discarded rather than accumulated. Timeout excludes plan reading, file hashing, receipt publication, and is not a preemptive limit on trusted Python policy execution. No process-tree, CPU, memory, network or filesystem isolation claim. No untrusted executable or policy should be supplied.

A valid terminal session atomically publishes receipt.json (kind live-public-pilot, schema 1), binding run/repetition, declared revision, policy name, executable and source-component SHA-256, plan and actual request/response bytes, final status and action count. Source hashes are observed local file identities, not signed provenance. Missing receipt is invalid/incomplete, not scored failure. Terminal pass/fail/exhaustion all return exit 0; invocation/infrastructure failure returns 2. Source plan and output must be in a trusted workspace. No measured token, cost or CPU-time claims.

## Verification
`python3 scripts/test_live_pilot.py target/debug/examples/pilot_session` executes the actual Rust evaluator on all four domains with known pass/fail/exhaustion and observation-dependent commands, validates receipt bindings, and exercises malformed plans, invalid encodings, oversized/truncated/unsolicited output, synchronized separate-chunk premature valid/partial responses and premature EOF (no receipt publication), stall, nonzero evaluator exit, atomic publication failure. Fault executables are trusted test fixtures only. This is a different code path from the evaluator, not independent administrative control.

Next gates: external agent adapter with bounded IPC and separate privileges, process-tree cleanup and metering, preregistered global dataset manifest, hidden family management, and strict nonlinguistic FC interface. All require separate design, testing and review before any official evaluation.
