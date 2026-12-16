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
| P6 evolution | versioned new families and frontier challenges | preserve comparability, retire contaminated cases without rewriting historical scores |

Current PR implements only P0 components. All official gates remain unaccepted. No hidden seed generation or costly model runs in public CI. Numeric design targets provisional. License and governance of public distribution require explicit owner decision.
