# Public Civilization transfer sequence v1

Partial #6/#17; task-aware synthetic sequence, not a structural G4/G5 holdout or strict FC qualification. Uses existing Civilization trials unchanged. No model or human run, external process, unrestricted memory, executable agent code, private assets or cost claim.

## Plan and evidence channel
Source law L in {0,1} and signal mapping M in 0..7. Three target episodes have independently specified ports in {0,1}. The target law/mapping pair is held constant across those three episodes but differs from source according to a declared evaluator-only shift: stable, law bit flipped, mapping's second offset bit flipped, both. This is a law/encoding shift within one public family, not general unseen structure. Reference receives no shift flag or private instance fields for decisions.

Experience uses exactly three actions in a separate source episode: informative experiment (mode 0,A=2,B=1), calibrate 0, calibrate 1. Source is exhausted (not a completed successful Civilization trial) and receives no score. A four-byte memory record [version=1,law,code0,code1] is derived from these visible replies. Codes 0..3 represent pairs of symbols 17/93; code0 xor code1 must be 1 or 2. The complete mapping follows from code2=code1 xor 3 and code3=code0 xor 3. The verifier derives the memory from the verified source transcript, rejects inconsistent/incomplete evidence, and binds it to each subsequent target. Each target starts a new Episode; no simulated stock, port information or terminal grade carries forward. In-process reference discipline only, not process restart or proof of no other memory access. Report peak carried bytes and bytes written, not actual process RAM or storage I/O.

## Conditions and resource accounting
Three scored target episodes, explicit allocated action budgets. All source and target actions, including invalid attempts and submissions, count. No free source training. Compare fixed diagnostic policies, not optimally allocated fresh-agent upper bounds; unused allocations are not reallocated. Total and residual comparisons distinct.
| Condition | Source budget | Target budgets | Total | Memory |
|---|---:|---|---:|---|
| Retain | 3 | 3,3,3 | 12 | reuse source record |
| FreshTotal | 0 | 4,4,4 | 12 | none |
| FreshResidual | 0 | 3,3,3 | 9 | none |
| Refresh | 3 | 6,3,3 | 15 | remeasure first target, then reuse updated record |
| FreshRefreshTotal | 0 | 5,5,5 | 15 | none |
| FreshRefreshResidual | 0 | 6,3,3 | 12 | none |

The three mandatory terminal actions are receive, send, submit. Fresh reference defaults to law 0 and mapping identity; spends available extra actions on law experiment, then calibrate 0, then calibrate 1. With only calibrate 0, assumes unswapped orientation. With two calibrations, obtains exact mapping (review #24's shorter six-action unknown-law strategy). Retain uses source record unchanged. Refresh remeasures all three facts at first target, even if stable, replaces memory only from observed complete evidence, and carries it into the remaining targets. It does not receive notification that the law changed, but rechecks according to a fixed schedule; this is not adaptive discovery of change points. Report bytes written (4 source, 4 additional refresh even when identical) and actual action counts. No free inference/compute budget claims. Fresh controls explicitly discard any acquired knowledge between target episodes.

## Expected finite diagnostic
All 16 source law/map pairs, two alternating target port sequences [0,1,0]/[1,0,1], four shifts and six conditions. 768 sequences, 2,304 scored target trials; 96 target outcomes per shift/condition. Source episodes are separate. Prior JS enumeration of communication and law gates (using already verified feasible reference graph on correct law) predicts:
| Shift | Retain | FreshTotal | FreshResidual | Refresh | FreshRefreshTotal | FreshRefreshResidual |
|---|---:|---:|---:|---:|---:|---:|
| Stable | 96 | 15 | 9 | 96 | 60 | 38 |
| Law / Mapping / Both (each) | 0 | 15 | 9 | 96 | 60 | 38 |

These are expected reference-policy counts, not inherent ceilings or real system measurements. Retain gains when stable and can fail catastrophically on shifts. Refresh restores performance with explicitly charged remeasurement. A more capable fresh or memory policy may allocate actions differently, and the benchmark cannot conclude optimal transfer benefit from these comparisons.

The outer verifier checks the exact sequence plan, source/target membership, subtrial budgets and terminal verification, carry chain and aggregate metrics; it delegates to the existing independent table-based trial verifier and separate token production verifier. Tests cover paired shifts and budgets, six-action reference, malformed memory, incomplete/conflicting observations, missing/reordered targets, corrupted memory or counts, and mutated source/production records. This is a bounded public diagnostic. Future work: actual controlled memory/process reset, same-size random memory and oracle, independently held-out structural law families, persistent facts vs transient corrections, unpredictable changes, interference and long horizons, true external-agent transport and isolation, cost and calibration. No #6/#17/strict FC formal acceptance.
