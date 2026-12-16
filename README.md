# OGIB — Open General Intelligence Benchmark

**Status: research prototype (v0.1 development). Not an AGI certification or official leaderboard.**

OGIB evaluates architecture-neutral goal achievement under unknown environments, limited resources and verifiable constraints. The v1 design covers eight domains, five generalization levels, five tracks and multi-objective evaluation. See [specification](docs/specification.md), [roadmap](docs/roadmap.md) and [threat model](docs/threat-model.md).

## Run the public pilot

Requires Rust 1.85+ and Cargo; no third-party crates or network access required.

    cargo test --locked --offline
    cargo run --locked --offline -- demo 42
    cargo run --locked --offline -- demo 42 0

The demo runs a trusted reference policy in four small generated environments: abstraction, causal discovery, memory, and engineering. The optional final argument limits actions per episode (default 32). A zero budget must fail. Public seeds, generators and answers are **not** hidden evaluation assets. These scores only demonstrate the protocol; they do not measure AGI.

The current verifier checks a frozen action trace via replay; this is a development consistency check, not an independent security boundary. Arbitrary untrusted agent code, hidden holdouts, metered external inference, persistent learning and human calibration are not yet supported. Do not submit private test material to this repository.

## Development

See [AGENTS.md](AGENTS.md). Development is tracked in [Issue #1](https://github.com/xmeta/OGIB/issues/1).
