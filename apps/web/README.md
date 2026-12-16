# OGIB World — public pilot (W0/W1, partial)

This is the browser frontend for the existing four numeric public environments, not the planned integrated world, an official benchmark, or strict FC. It uses the same Rust Episode transitions and scoring. The page intentionally gives goal/action descriptions and a visible history; D3 is assisted practice, not a controlled memory study. All state is public, editable by the player, and non-authoritative. No telemetry, application server, registration or private data is included. GitHub Pages serves only the public practice HTML and WASM.

## Run locally

From the repository root, with Rust >=1.85, the wasm32-unknown-unknown standard library installed, and Python 3:

    cargo test --locked --offline --manifest-path apps/web/wasm/Cargo.toml
    cargo build --locked --offline --manifest-path apps/web/wasm/Cargo.toml --target wasm32-unknown-unknown --release
    cp apps/web/wasm/target/wasm32-unknown-unknown/release/ogib_web.wasm apps/web/ogib_web.wasm
    python3 -m http.server 8000 --bind 127.0.0.1 --directory apps/web

Open http://127.0.0.1:8000/ in a modern browser. If using Windows PowerShell, use Copy-Item instead of cp and python instead of python3 as appropriate. Stop the local server with Ctrl+C. Do not expose this development server publicly. If CARGO_TARGET_DIR is customized, copy from that directory instead. Install the Rust target separately if missing (rustup target add wasm32-unknown-unknown, requires access to the Rust distribution). No npm, third-party Rust crates, hosted inference or external runtime resources.

The page has four missions, selectable public u64 seeds, action budgets up to 256 with domain-specific practice minima, observation/action history and explicit terminal states. Starting a new public practice session discards previous state. This would be an impermissible reset loophole in formal evaluation; do not use this client for that purpose.

## Practice solvability (#37)

Admission minima: D1 = 1 (submit), D2 = 3 (probe two distinct non-target inputs, submit), D3 = 5 (advance four times, submit), D5 = 1 (submit demand + 1). These are constructive upper bounds on the actions required by a guaranteed solution strategy; no claims about empirical human difficulty. The D1 affine rule family is explained in this assisted mode. The core generates a in 1..8, b in 0..19, target in 3..10; the affine output fits u32 and the two given points determine a,b uniquely within the stated family. For D2 public practice the UI now states the affine family and holds the target out from experiments. It requires two distinct non-target probes before submission, rejects repeated/target/out-of-range probes without spending budget, and reserves one remaining action for submission. Since target is 3..10, probes at 0 and 1 determine the two coefficients for every seed. The native core and Web ABI retain their original semantics (including direct target probes); this is an assisted browser rule, not a secure benchmark protocol. D3 has exactly four transitions to the end; D5 demand + 1 is at most 11, below capacity 16. Thus each admitted initial practice configuration has an observable solution strategy for every u64 seed. Players can still exhaust budget or submit wrong answers. No guarantee applies after arbitrary actions. Budget rejection preserves the active session; D3 controls prevent premature submission and extra advances. Research core/ABI retain low-budget and invalid-action behavior unchanged.

The UI regression test executes the actual page script against a minimal DOM substitute with real built WASM, including 258 seeds × 4 domains at their minimum budgets. It is not a real browser E2E or human calibration. The initial #37 report did not identify its exact trace. The later #41 report identifies D2 seed 42, budget 8: target 5, observed output 30, submitted 5 and failed. The regression reproduces the non-target observations, rejects a target probe, checks the incorrect submitted input and correct predicted output separately, and verifies independent fields, fresh-session reset, and budget reservation.

## D2 prediction exercise (#41)

The experiment field contains the input sent to the machine; the separate answer field contains the predicted output for the displayed target. The target stays visible while experimenting; logs distinguish experiment inputs from submitted outputs. The affine family is given in this assisted practice mode, so this is a small held-out prediction exercise, not evidence of discovering arbitrary laws or general intelligence. The core, scoring, ABI and native research protocol remain unchanged. Official held-out experiments require a separately specified and enforced environment and independent verification.

## GitHub Pages

Owner authorized public demo hosting on 2026-12-16. The configured site is https://xmeta.github.io/OGIB/ . This URL is not evidence of a successful deployment.

The Public web pilot workflow runs tests and stages only index.html and ogib_web.wasm. The Pages artifact and deploy job are restricted to xmeta/OGIB main (push or manual dispatch); pull requests cannot deploy. The deploy job receives Pages and OIDC permissions only after build/tests pass, then verifies the public HTML/WASM SHA-256 digests against the staged bytes. Do not deploy unreviewed changes or private evaluation material. The first publication requires exact-head CI, genuine independent review, merge, and successful main deployment/verification. No license change is implied.

## Boundary / ABI

The nested, independent Cargo package depends on the existing root package by path. It exports ogib_abi=1, ogib_start(domain, seed_low, seed_high, budget), ogib_act(kind,value), ogib_read(field). All ABI arguments/returns are u32. JS uses BigInt to preserve full u64 seed range and unsigned conversions on reads. The adapter reports the last action response even if the action exhausted the budget; later observe returns terminal. Malformed transport requests return 0 without changing the session. A valid but domain-invalid action is delegated to Episode and consumes budget while running. Terminal calls follow Episode semantics. The adapter has no evaluation authority.

Source of truth: root src/lib.rs. See #31, #3, #4, #11, #16, #17. A future server must enforce budgets, reset restrictions, authentication, and observation projection outside the browser; separate secret assets and independent verification. Native/WASM equality is regression evidence, not independent scoring.

## Verification

    cargo test --locked --offline
    cargo test --locked --offline --manifest-path apps/web/wasm/Cargo.toml
    cargo build --locked --offline --example pilot_session
    node apps/web/test-parity.mjs apps/web/wasm/target/wasm32-unknown-unknown/release/ogib_web.wasm target/debug/examples/pilot_session

On Windows use the .exe native binary. The parity script compares full decoded responses and terminal status with the existing public stdio transport, including edge cases. It is not a browser E2E test or an independent oracle. Browser accessibility, actual browser E2E, security audit and official human calibration remain open. No claim of W0/W1 acceptance; #31 stays open.

## Next

Add browser E2E and build artifacts after review; visual world, FC, integrated domains, research data and official server are separate later work. Keep dependency-minimal design unless measured needs justify additional libraries. Project license remains subject to owner decision. Public demo hosting is authorized; formal evaluation hosting remains separate.
