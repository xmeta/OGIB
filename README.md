# OGIB — Open General Intelligence Benchmark

**Status: research prototype (v0.1 development). Not an AGI certification or official leaderboard.**

OGIB evaluates architecture-neutral goal achievement under unknown environments, limited resources and verifiable constraints. The v1 design covers eight domains, five generalization levels, five tracks and multi-objective evaluation. See [specification](docs/specification.md), [roadmap](docs/roadmap.md) and [threat model](docs/threat-model.md).

## First-contact evaluation principle

OGIB-FC tests adaptive acquisition of unknown communication rules and world knowledge, grounded bidirectional interaction, collaboration and transfer without target-language dictionaries or shared task semantics in the strict condition. A separate strict nonlinguistic FC pass is mandatory for qualification of each claimed track and budget; interface-assisted evidence cannot substitute, and missing strict evidence blocks qualification. It is a cross-domain component of the proposed qualification, not a claim of real extraterrestrial communication or absence of all inductive biases. See [First Contact specification](docs/first-contact.md) and [Issue #11](https://github.com/xmeta/OGIB/issues/11). Public opaque-goal and interface-assisted bilateral communication pilots exist; neither establishes strict nonlinguistic FC. Strict FC is not yet calibrated or independently accepted.

## Run the public pilot

Requires Rust 1.85+ and Cargo; no third-party crates or network access required.

    cargo test --locked --offline
    cargo run --locked --offline -- demo 42
    cargo run --locked --offline -- demo 42 0

The demo runs a trusted reference policy in four small generated environments: abstraction, causal discovery, memory, and engineering. The optional final argument limits actions per episode (default 32). A zero budget must fail. Public seeds, generators and answers are **not** hidden evaluation assets. These scores only demonstrate the protocol; they do not measure AGI.

Public pilot protocol 2: every `act` call returns both its observation/error and post-call status. A final probe or advance can return a useful observation with `Exhausted`; subsequent calls are rejected without changing the trace. The demo fixes the `(domain, seed)` trial plan and common action budget before execution. `pilot_mean` requires exactly one terminal replay-consistent report per planned trial and all four domains; missing, duplicate, unexpected, mixed-budget and tampered reports are rejected. Same-seed repetitions are unsupported. This checks consistency against the supplied plan, not its authenticity or preregistration. CLI exit codes: 0 all passed, 1 valid but not all passed, 2 invalid arguments/results. Protocol 2 changes action/report and aggregation APIs; protocol 1 results must not be treated as protocol 2 evidence.

The basic pilot verifier checks a frozen action trace via replay; this is a development consistency check, not an independent security boundary. Separate Python verifiers, public binary grade comparisons, memory/transfer diagnostics and measured fixed-client fixtures also exist. Arbitrary untrusted agent execution, hidden holdouts, official metering and human calibration remain unaccepted. Do not submit private test material to this repository.

## Dynamic factory handoff pilot (public D5)

Inspired by [FactorioBench](docs/factorio-bench-reference.md), without copying its implementation or requiring the game. See the [task](tasks/public/factory-buffer-v1/instruction.md). Build a trusted grader, freeze the submitted 10 bytes and simulate three public scenarios:

    cargo build --locked --offline --example factory_grade
    python3 scripts/factory_handoff.py target/debug/examples/factory_grade 4f474942463105080909 /tmp/ogib-factory-example
    cargo run --locked --offline --example factory_grade -- 4f474942463103040303

The first design passes all scenarios; the second passes nominal but fails fault tests (exit 1). The wrapper checks the complete grader result against a separate unit-by-unit Python reference calculation, including exact JSON types, all three scenarios, every tick, aggregate values, rejection reason and exit code. It rejects duplicate JSON keys, extra fields and non-finite constants. Only then does it atomically publish receipt schema 2 (grader schema remains 1) with a SHA-256 binding to the frozen bytes. A missing receipt denotes an incomplete/invalid invocation, not a failed benchmark score. Schema 1 receipts do not establish this stronger contract. Use a trusted evaluator workspace and binary; this does not provide hostile-process isolation. Python 3 standard library only for the optional wrapper; Rust grader remains dependency-free. Public stress tests are not a hidden holdout or an official AGI score.

## Public session protocol

Connect a trusted client written in any language through standard input/output. See [wire protocol and fixture runner](docs/session-protocol.md).

    cargo build --locked --offline --example pilot_session
    printf '1 probe 0\n2 probe 1\n3 submit 30\n' | target/debug/examples/pilot_session 1 causal 42 3
    python3 scripts/test_pilot_session.py target/debug/examples/pilot_session

This transport uses bounded ASCII requests and JSONL responses. A separate Python fixture runner validates complete transcripts and binds trial identity, declared revision, executable and transcript hashes in an atomic receipt. This basic fixture is not an authenticated or isolated execution environment. Later trusted live policies, [binary gateway](docs/binary-gateway.md), [grade differential](docs/grade-differential.md), and [measured fixed-client fixtures](docs/measured-binary-fixture.md) are separate public diagnostics.

## Public calibration and development

The [24-case public inventory](docs/public-calibration-v1.md) is for reference feasibility and regression, not seven independent semantic families or an official score. The [browser practice game](https://xmeta.github.io/OGIB/) is an assisted interface, not a secure evaluator.

See [current development evidence](docs/development-status.md), [development operations](docs/development-operations.md), and [AGENTS.md](AGENTS.md). Development is tracked in [Issue #1](https://github.com/xmeta/OGIB/issues/1).
