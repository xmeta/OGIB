# OGIB v1.0 — Proposed research specification

Status: PROPOSED. Numerical thresholds are provisional until independent pilot calibration and owner acceptance. No official qualification is claimed.

## Construct
General intelligence is operationalized as goal achievement across diverse, unfamiliar, partially observable environments under stated constraints, with knowledge acquisition, retention, transfer, planning, action and verification. No implementation architecture is required. Separate system-level performance from model-level ability; avoid interpreting success as universal intelligence.

### First-contact principle (OGIB-FC)

Target-specific prior linguistic and environmental knowledge must not be a prerequisite for demonstrated general intelligence. Evaluate grounded acquisition of unknown signals, grammar, concepts and causal laws through observations, active experiments and interaction with unfamiliar simulated intelligences. Require verifiable information exchange, transfer and collaborative goal achievement, including appropriate uncertainty when meanings are not identifiable. General reasoning and inductive biases are allowed; absence of all priors is not claimed.

[OGIB-FC](first-contact.md) is a mandatory cross-domain evaluation component of the proposed qualification, with separate reporting and independently calibrated, preregistered gates. Each T1–T5 qualification is specific to its frozen system, track and budget and requires a separate pass of that track/budget's strict nonlinguistic FC gates; interface-assisted results are diagnostic only and cannot substitute. Missing, invalid, uncalibrated or unaccepted strict FC evidence blocks qualification. Strict interface instructions may describe transport syntax and resource limits but must not provide task-specific goal or action semantics; identifiable goal-discovery cases require independently verified within-budget goal identifiability. The FC specification distinguishes target equivalence classes and all-policy structural equivalence from residual uncertainty on the chosen history. The D1–D8 structure, existing score definitions and historical results are unchanged. FC family allocation and additional sample sizes remain provisional; no official qualification before FC acceptance. Public pilots do not satisfy this requirement.

### Cumulative discovery and transfer principle (research proposal)

Beyond reproduction of prior knowledge, measure acquisition of previously unavailable world-specific knowledge, its predictive validity, abstraction, application to new goals, and reuse in subsequent discovery. This is a cross-domain research component, not a ninth domain or a replacement qualification gate. See [Issue #79](https://github.com/xmeta/OGIB/issues/79) for the detailed implementation and acceptance plan; coordinate with #6, #16, #17, #11 and #77.

Use budgeted observation and intervention, then freeze a knowledge artifact (e.g. executable model, symbolic rules or program) before independent held-out prediction and application. Separate discovery data, application goals and subsequent evaluation; no hidden-score feedback. Distinguish parameter shifts, structural/law shifts and unfamiliar composition/domain transfer. Evaluate observationally equivalent laws by admissible equivalence classes and appropriate abstention, not arbitrary hidden labels. Require independently checked non-oracle feasibility under the budget. No claim of absence of general priors or of human-novel scientific discoveries.

Report the following research diagnostics separately, with preregistered loss, sampling, missingness and coverage rules:

- Discovery D = 1 - E_test[loss(prediction, target)], with bounded loss in [0,1], frozen predictions and separate intervention/counterfactual tests. Predictive accuracy alone does not establish unique causal identification.
- Application A = E[hard pass] on unseen goals using independent artifact verification; joint success J = P(discovery meets calibrated criterion AND application passes) on the same sequence.
- Signed transfer delta = E[Y(K) - Y(K0)], Y in [0,1], paired frozen initial systems. Compare experience versus no experience at equal total budget (including acquisition), and retained versus removed knowledge after matched experience at equal remaining budget as distinct estimands. Include irrelevant/shuffled memory, oracle knowledge, random and fixed-policy controls. Limit causal claims when complete reset or ablation is unavailable.
- Cumulative gain C = (1/m) sum_t (S_carry,t - S_reset,t) over matched independent held-out tasks at m checkpoints. Report learning curves and cost-axis area under the curve, retention, interference and negative transfer; never feed evaluation results into subsequent learning.
- Revision: prediction-loss recovery after a law shift, recovery cost, unchanged-law retention and false revision, with no-change controls.
- Efficiency: report experiment count and all measured resources, matched-budget performance and Pareto fronts; unknown usage remains unknown.

Use evaluator-owned traces, artifact hashes and independent verification. Include direct-answer leakage, memorization, lucky success, false knowledge, selective missingness and statistical manipulation as adversarial controls. Sample and resample at semantic-family level under the existing hierarchical analysis; calibrate sample sizes, effect thresholds and simultaneous uncertainty before formal use. Existing hard pass, D1–D8, G/W, G5, strict FC and track/budget qualification remain unchanged. No new composite score or qualification is established by this proposal.

## Domains and dataset plan
Each domain targets 12 independent families with 3 instances per family (288 instances total). Four additional held-out domain types, 16 families total, 3 instances each, add 48 G5 cases. Total 112 families / 336 cases; separate public development set of 64. Three fresh trials per official case (1,008 runs per system/track/budget). Initial difficulty mix: 15% basic, 25% general adult, 25% advanced, 25% expert, 10% expert team/frontier. Calibrate with humans and reference agents, not model self-ratings.

| Domain | Example | Observable acceptance |
|---|---|---|
| D1 abstraction and logic | infer unfamiliar symbolic operators | unseen inputs and valid alternate solutions |
| D2 causal world models | identify hidden machine dynamics | intervention predictions and counterfactual holdout |
| D3 memory and continual learning | 300 episodes with corrections and process resets | temporal accuracy, transfer, bytes, retention |
| D4 scientific discovery | infer synthetic reaction law | held-out predictions plus resource-bounded synthesis |
| D5 engineering | construct resilient production system | output, capacity, fault injection, recovery |
| D6 practical work | investigate documents and fix a tool | runnable artifacts, independent tests and source fidelity |
| D7 planning and coordination | resource-constrained project | deadlines, dependencies, total resources, no violations |
| D8 integrated problem solving | unknown computer/city/research workflow | composite hard acceptance, long-horizon robustness |

G1 parameter/initial state shift; G2 structural shift; G3 law shift; G4 unfamiliar composition; G5 held-out domain. Split by semantic family, not only seed. Hold out whole generators/domain families; assess procedural diversity and solvability, avoid trivial renaming. Generate with reproducible versioned seeds; seal secrets independently before evaluation. Reference solver demonstrates feasibility, not a required solution.

## Environment contract
Partially observable state S, actions A, observations O, transitions T, observation function Z, objectives R, constraints C, budgets B. Goal and acceptance disclosed unless goal discovery is explicitly evaluated. Protocol methods reset, observe, act, query, experiment, checkpoint, submit. Version schemas, explicit errors, monotonic metering, terminal states, no reset loophole, deterministic replay given seed and actions where applicable. Agent gets public views only; evaluator owns world and hidden scoring. Public pilot uses typed in-process Rust actions and a separate [public session transport v1](session-protocol.md) with bounded ASCII requests, JSONL responses and a trusted fixture runner. Official authenticated cross-language protocol and isolation remain future work. Pilot protocol 2 returns observation/error together with post-call status; traces bind both. The public descriptive aggregation requires a fixed externally supplied set of unique (domain, seed) trials and common action budget, rejecting missing, duplicate, unplanned, running or replay-inconsistent reports. Identical-seed repeats require a future explicit repetition identity. Plan authenticity and independent scoring remain official-harness responsibilities.

Official harness will use authenticated bounded IPC, per-run isolated workspaces, no host secrets, allowlisted/snapshotted information, bounded bytes/time/processes, untrusted artifact validation. Independent verifier consumes immutable submitted artifacts and sealed challenge state, never the agent's claimed success. Pre/post hidden tests and alternate valid solutions; verification errors invalidate the run rather than imply a model failure. No private score feedback within a trial.

## Tracks and budgets
T1 Core fixed harness single model; T2 Agent code/tools/search; T3 Memory persistent across designated episodes; T4 System architecture-neutral arbitrary components (primary); T5 Adaptive sandboxed strategy/code/weight improvement. Record model/weights, harness version, tools, connectivity, previous experience and pretraining disclosure where available. Offline primary, network-enabled separate. T3/T5 reset controls prevent inter-trial leakage; carry only permitted memory within a designated sequence. Keep evaluation and learning holdouts disjoint.

| Budget | Time | Compute cost | CPU | RAM | Local VRAM | Persistent storage | T4/5 agents |
|---|---:|---:|---:|---:|---:|---:|---:|
| B1 | 15 min | $1 | 4 | 8 GB | 8 GB | 100 MB | 2 |
| B2 | 2 h | $10 | 8 | 32 GB | 24 GB | 1 GB | 8 |
| B3 | 24 h | $100 | 32 | 128 GB | 80 GB | 10 GB | 32 |

Provisional budgets. Sum all parallel agents, retries and tool execution; no free external calls. Version cost conversion; report physical resources separately and mark unavailable provider-side usage unknown. Distinguish elapsed time, cumulative compute and simulated time. Enforce limits outside agent control; keep cost caps distinct from measured cost.

## Scoring and uncertainty
Hard pass iff all predeclared mandatory conditions are satisfied and no severe constraint violation. Record partial metrics separately, never substitute for pass. Distinguish completed pass/fail, budget exhaustion, invalid infrastructure and missing runs. No dropping failed trials; invalid infrastructure requires documented policy and replacement.
For each domain average trial success within instance, instances within family, families within domain. Report all 8 S_d, arithmetic mean, G = 100 * geometric mean(S_d), W = 100 * min(S_d). No smoothing away zero. G5 and FC separately reported and mandatory for qualification; never silently impute missing domains. Report cost/time/memory, pass@1 and empirical all-3 success; Pareto front not single cost-weighted ranking. Paired hierarchical bootstrap (10,000 draws) over families, instances and trials as appropriate; report intervals and multiple comparison policy. Publish per-family results when safe. Avoid claiming independence of derived instances.
Calibrated probabilistic claims: Brier score with coverage and error, abstentions explicit. Transfer: paired identical initial agents with experience vs no experience and matched resources; measure held-out delta and learning cost. Human horizon: measure human completion-time distribution and estimate 50/80/95% success horizons with uncertainty, no unsupported extrapolation.

## Human comparison and candidate qualification
Proposed gates: macro success >=90%, each domain >=80%, G5 >=80%, general adult noninferiority in every domain, positive statistically verified transfer, >=80% success on one human-day tasks, >=80% empirical all-three success, zero observed major violations, standard budget, independent audit, and all preregistered strict nonlinguistic FC gates for the claimed track and budget (including grounded communication, collaboration, novel-family transfer and appropriate uncertainty). Interface-assisted FC or a pass from another track/budget cannot compensate; missing or invalid strict evidence prevents qualification. Preregister thresholds, simultaneous confidence bounds/noninferiority margins and sample size after pilot; no zero-risk inference from zero incidents. Expert and team results separately. Qualification only describes performance on this protocol, not proof of AGI. No qualification from public pilots.

## Evidence
Immutable manifest binds exact system, track, budget, world/generator and verifier versions, seeds (sealed until release), raw event records, artifact digests, status, measured resources and results. Separate observation, inference and verification. Publish complete attempts and uncertainty; redact secrets and release retired sets after review.
Validate benchmark itself: human calibration, random and reference baselines, ablations, alternate solvers, verifier mutation, contamination and adversarial testing, independent prospective external-task predictive validity. No claim of superiority without data.

## Research references
- Chollet, On the Measure of Intelligence (2019): https://arxiv.org/abs/1911.01547
- Kapoor et al., AI Agents That Matter (2024): https://arxiv.org/abs/2407.01502
- RE-Bench: https://arxiv.org/abs/2411.15114
- Factorio Learning Environment: https://arxiv.org/abs/2503.09617
- ARC-AGI-3: https://arcprize.org/arc-agi/3
- FactorioBench: https://olamlabs.ai/research/factorio-bench
- METR: https://metr.org/time-horizons/
- Terminal-Bench: https://www.tbench.ai/

- Jansen et al., DiscoveryWorld (NeurIPS 2024): https://arxiv.org/abs/2406.06769 — discovery cycles and separate completion/procedure/knowledge metrics.
- Wang et al., FIRE-Bench (ICML 2026): https://proceedings.mlr.press/v306/wang26d.html — verifiable rediscovery; public prior-knowledge contamination remains a concern.
- petri-bench (project report; peer-review status unverified): https://petri-labs.org/bench/report — controlled causal experiments and process-integrity diagnostics.
