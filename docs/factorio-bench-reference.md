# FactorioBench reference study and OGIB adaptation

Reference: Olam Labs, FactorioBench, snapshot [e7df96ac0753f881580f59c5b1597869f161dd28](https://github.com/olamlabs/factorio-bench/tree/e7df96ac0753f881580f59c5b1597869f161dd28). Examined 2026-12-16: README, dataset.toml, task.toml, representative handoff.py and dst_runner.py, score.py, validate.py, LICENSE. Upstream uses Apache-2.0; Factorio itself requires a separate legitimate license. No upstream code, game content, assets, dependencies or credentials are copied or downloaded for execution. OGIB implementation is original; no project-license change.

| Observed upstream design | OGIB adaptation | State |
|---|---|---|
| Harbor task packages: instructions, environment, tests, declared resources | Versioned task package, separate grader | First D5 task instruction and grader; general catalog/Harbor adapter pending |
| Freeze save and SHA-256 custody before separate headless simulations | Evaluator captures bounded bytes then grades fixed artifact | Public in-process copy and optional trusted local file receipt |
| Replay under demand shifts/outages with physical predicates | Production simulation with explicit supply and power disruptions | Implemented public three-scenario example |
| Binary outcome + telemetry | Hard pass, cost and per-tick stocks/flows | Implemented |
| Pause virtual time during thinking; wall-clock backstop | Separate design time, virtual simulation ticks, verifier time | Design contract only; real-time runner pending |
| Strict task coverage, repeat trials, pinned identities | Fixed plan and repeat IDs; family-balanced stats | Pilot v2 plan already enforced; repeated IDs/official stats pending |
| Unprivileged agent, separate game user, verifier | Evaluator custody outside agent control, offline default | Not a security boundary in this pilot; #4 pending |

Source paths at pinned revision: [task metadata](https://github.com/olamlabs/factorio-bench/blob/e7df96ac0753f881580f59c5b1597869f161dd28/tasks/automate-multi-product-order-fulfillment/task.toml), [handoff](https://github.com/olamlabs/factorio-bench/blob/e7df96ac0753f881580f59c5b1597869f161dd28/tasks/automate-multi-product-order-fulfillment/tests/dst/handoff.py), [runner](https://github.com/olamlabs/factorio-bench/blob/e7df96ac0753f881580f59c5b1597869f161dd28/tasks/automate-multi-product-order-fulfillment/tests/dst/dst_runner.py), [score](https://github.com/olamlabs/factorio-bench/blob/e7df96ac0753f881580f59c5b1597869f161dd28/scripts/score.py), [validation](https://github.com/olamlabs/factorio-bench/blob/e7df96ac0753f881580f59c5b1597869f161dd28/scripts/validate.py).

## Public factory pilot

The agent submits a design, not an answer to a mathematical expression or a claimed score. The evaluator freezes an exact 10-byte versioned artifact, checks constraints and simulates each scenario from an identical initial stock. Grading does not trust any agent-supplied trace. The evaluator is a separate code path from the submission producer, not an independently administered verifier. Scenario data is public, finite, deliberately small; this is a protocol demonstration, not a calibrated difficult task. The controller has a fixed stock target, not arbitrary policy code. No agent or untrusted program is run.

The Rust API validates format/bounds/cost, stores an immutable byte copy, and outputs per-tick metrics. The local wrapper creates a fresh evaluator-owned output directory, writes frozen bytes and SHA-256, invokes a trusted grader executable with the captured bytes, validates the result envelope and exit status, then publishes a receipt. SHA-256 establishes byte identity, not authentication, timestamps, real execution provenance or security against a hostile same-user process. Operator must choose trusted executable and trusted workspace. On infrastructure errors do not synthesize a failed reward. Official handoff requires separately enforced isolation, sealed challenges, signed/versioned run manifests, bounded IPC, process cleanup, real resource accounting and independent review (#3/#4). 

Public scenario parameters, acceptance and artifact schema: [instruction](../tasks/public/factory-buffer-v1/instruction.md). Reference check: a separately written Python exhaustive enumeration of the feasible ranges gives 28 passing designs and minimum build cost 41; nominal-only design (3,4,3,3) has shortage totals (0,7,9). Rust tests check these fixed expectations and inventory conservation on the complete bounded design space. These checks do not imply correctness of all future simulators.
