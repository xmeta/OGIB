# Roadmap and gates

Issue #1 is the project umbrella. All stages require exact-head CI, independent review, main regression and synchronized evidence.

| Gate | Deliverable | Acceptance |
|---|---|---|
| P0 public pilot | typed environments, budgets, traces, scoring and tests | four deterministic demos, negative and boundary cases, no certification |
| P1 protocol/runner | language-neutral versioned IPC, manifests and sandbox | adversarial isolation, metering, process cleanup, replay and distinct verifier tested |
| P2 public calibration | 24 varied pilot cases; expand to 64 | reference and alternative solutions, human/random baselines, family split and difficulty |
| P3 full domains | eight families of capabilities, long memory, transfer, coordination | all domain adapters and independent verifiers, learning controls |
| P4 official dataset | 112 families, 336 hidden cases, 3 trials each | separately controlled assets, preregistered statistics, human baseline, blind evaluation |
| P5 validation | external predictive validity, adversarial audit | independent prospective studies, cost and uncertainty reports |
| P-FC first contact | cross-domain grounded communication, active learning, joint goals and transfer ([#11](https://github.com/xmeta/OGIB/issues/11)) | public FC2–FC4/FC7 prototypes, independent verifier, goal and semantic identifiability certificates, residual-uncertainty and leakage controls, human calibration, sealed generator-family holdouts and preregistered strict FC gates for each claimed track/budget (assisted cannot substitute) before official qualification |
| P6 evolution | versioned new families and frontier challenges | preserve comparability, retire contaminated cases without rewriting historical scores |

P-FC starts with [the evaluation specification](first-contact.md); P1/P2 support the public prototype, P3 expands capabilities, and P4/P5 require independently accepted FC evaluation and validation. Existing 112-family/336-case targets exclude any additional FC allocation until calibration; version the final sampling plan and preserve historical comparability.

The repository contains public development pilots, including opaque goal and interface-assisted communication diagnostics. These are partial FC implementation evidence, not calibrated strict FC or official acceptance. See the [dated gate and evidence index](development-status.md) for implemented scope and outstanding conditions, and [development operations](development-operations.md) for scheduling. After independent approval, merge and main regression, synchronize Issue #1 with the mandatory strict FC gate and #11 dependency; keep #11 open until its implementation and acceptance criteria are met. All official gates remain unaccepted. No hidden seed generation or costly model runs in public CI. Numeric design targets provisional. License and governance of public distribution require explicit owner decision.
