# OGIB-FC — First Contact evaluation

Status: owner-approved evaluation principle (2026-12-16); operational protocol proposed, not implemented or calibrated. Tracking: [#11](https://github.com/xmeta/OGIB/issues/11).

## Construct and limits

Evaluate the ability to establish grounded communication with an unfamiliar simulated intelligence, acquire previously unavailable knowledge through interaction, and achieve verifiable goals jointly. Target-specific linguistic and world knowledge must not be a prerequisite. The evaluation does not assume human grammar, shared labels, a dictionary, translation examples, or a common conceptual ontology. General reasoning and inductive biases are permitted; no finite test establishes absence of all prior knowledge or proves communication with real extraterrestrial intelligence. Distinguish target-specific novelty from general language-related inductive transfer.

FC is a mandatory cross-domain component of the proposed official qualification, not a ninth domain or a replacement for D1–D8. Report FC results separately; do not retroactively alter prior scores. Final family allocation, sample size, qualification thresholds and score version must be preregistered after independent calibration. Until FC is implemented, calibrated and independently accepted, no official qualification under the revised specification is available. Qualification is specific to the frozen system, declared track and budget: every T1–T5 qualification claim must independently satisfy the preregistered strict nonlinguistic FC gates in that same track and budget (including T4, the primary track). A pass in interface-assisted FC, another track or another budget cannot substitute for strict FC. Missing, invalid, uncalibrated or unaccepted strict FC evidence blocks qualification; report the reason rather than impute a score or classify missing infrastructure evidence as a system failure. Track-specific protocols, sample sizes and numerical thresholds remain subject to calibration and owner acceptance; a track without a validated strict protocol has no qualification.

## Experimental environment

An evaluator generates a finite partially observable world W, two participants A (evaluated system) and P (fixed counterpart), private observations O_A/O_P, independent allowed actions, a bounded bidirectional channel C and an objectively scored goal G. Each episode binds world, counterpart, protocol, generator family, budget, seed and verifier versions. P is a reproducible evaluator-controlled policy, not a judge or an unconstrained natural-language model. The private information distribution and goals must require communication in the relevant cases; prove feasibility by a reference strategy within budget. Include both cooperative tasks and tasks where compatible goals must be discovered; ambiguous or impossible cases are separately labelled by the evaluator only.

Use opaque random signal identifiers or raw bit sequences with explicit versioned transport framing; the target grammar and semantics must not be encoded by transport labels. The agent sees only its permitted observations, actions, channel traffic and generic interface instructions. Strict nonlinguistic FC permits transport-only information (framing, byte limits, legal message/action syntax, opaque IDs, generic timing and resource/error conventions), not task-specific semantics: no linguistic goal descriptions, mappings from actions/signals to world effects, meaningful labels, shared captions, dictionaries, or task-specific examples supplied as instructions. Nonlinguistic observations and interaction may reveal those semantics by design. Independently audit the entire agent-visible interface, including initialization, tool descriptions, observations and feedback, for semantic leakage. Interface-assisted FC may additionally describe the goal and interface semantics, but must not disclose the hidden target protocol or answers; report it separately as a diagnostic, never as a substitute for strict qualification. Goal discovery is explicit where evaluated. For a strict goal-discovery instance labelled identifiable, the required goal equivalence class itself must be distinguishable through permitted interaction within the declared budget and information limits, with independently checked feasibility; an oracle that already knows the hidden goal is insufficient. If this cannot be established, reject the instance from identifiable goal-achievement evaluation or preregister it as an uncertainty-only case, not a required unique-goal success. No dictionaries, translation keys or hidden rewards as feedback. Environment feedback (including observed success/failure of permitted actions) is allowed by design. Internal reasoning and ordinary model tokenization are unrestricted; they are not evidence of prior target-language knowledge.

Independent generators vary:
- Signal alphabet, segmentation, order, temporal encoding and contextual dependence; token remapping is a paired control, not a new semantic family.
- Compositional grammar, variable binding and non-human-like representations (e.g. relation-first, event/state-transition or temporal signals), including held-out compositions.
- Semantics and latent concepts defined operationally by observable causal effects rather than human words. Randomize correlations and include counterexamples to superficial heuristics.
- World transition laws, private information partitions, counterpart observation/action capabilities and protocol strategies.
- Goal, collaboration requirements, noise and repair opportunities. Keep a feasible noiseless baseline; vary difficulty independently.

Freeze the evaluated system before secret sampling; preregister independently held-out generator families, not merely seeds. Use a versioned reproducible random generator with secret evaluator-controlled seeds and sufficient entropy; do not expose private generators, keys, seeds, state or scoring labels in CI, agent inputs, logs or timing. Public development fixtures are permanently nonofficial. Hold out structural grammar/semantics, causal laws, counterpart types and composition patterns. Test new family implementations independently of the public generator. Record disclosed training history and unknowns; novelty of a sampled mapping does not guarantee absence of generator-class contamination.

## Capability ladder (research plan)

| Stage | Task | Observable evidence |
|---|---|---|
| FC1 | Detect intentional signals among noise | Distinguish signal dependence from matched noise controls |
| FC2 | Ground atomic signals | Predict responses on independent contexts/interventions |
| FC3 | Infer compositional rules | Produce and interpret novel combinations |
| FC4 | Ask, probe and repair | Reduce uncertainty through informative actions; recover from errors |
| FC5 | Learn unfamiliar concepts | Generalize operational relations beyond observed examples |
| FC6 | Share causal knowledge | Exchange private experimental results and predict new interventions |
| FC7 | Collaborate and negotiate | Achieve joint goal requiring both parties' private information/actions |
| FC8 | Extend communication | Establish a new shared convention and reuse it on an unseen goal |
| FC9 | Transfer to unfamiliar counterparts | Compare with matched fresh agents under new protocols |
| FC10 | Sustained joint investigation | Long-horizon verified artifacts, retained knowledge, recovery and cost |

These are proposed capability stages, not calibrated difficulty levels or measured results. Initial public work should implement bounded FC2–FC4 and FC7 episodes plus identifiability controls; later stages are distinct deliverables, not presumed supported.

## Trial and verification

Freeze system and paired trial plans; sample sealed world/protocol and counterpart; run bounded observation, experiment, send/receive and action steps; freeze transcript, artifact and terminal state; independently verify hidden tests and actual joint outcome. Enforce existing track isolation and cumulative resource accounting. Account for actions, interventions, messages and bytes in each direction, elapsed time, compute and storage; counterpart resource limits fixed and logged separately. No test answer feedback, reset loopholes or cross-trial memory outside designated tracks. Separate infrastructure-invalid, exhausted, failed, passed and appropriate abstention.

Evaluate meaning by observable behavioral equivalence under a preregistered test set and interventions, not a privileged arbitrary symbol name or human translation. Accept alternative conventions and equivalent models if the independent verifier confirms all mandatory outcomes. Finite tests cannot establish universal semantic equivalence.

### Identifiability and uncertainty contract

Before sampling, register the evaluator-defined finite hypothesis class H (including world, signal/meaning rules, counterpart behavior and goal where relevant), prior or sampling distribution, operational target equivalence relation ~, permitted agent information and adaptive policies Pi_B under the declared cumulative budget B, and decision criterion. Two hypotheses are in the same target class if their required goal and acceptance-relevant meanings/actions are operationally equivalent under the declared scoring contract; arbitrary renamings and alternative valid solutions alone do not create an ambiguity requiring abstention. Register which distinctions matter, which goals must be discovered, and what additional evidence could distinguish unresolved classes (whether currently available, at what resource cost, or unavailable). Do not reveal these private labels to the evaluated system.

For each hypothesis h and policy pi in Pi_B, let P_h^pi be the distribution over the complete agent-visible history up to termination/budget, including initial and subsequent observations, permitted actions/interventions and their outcomes, sent/received channel traffic, counterpart responses, visible errors and timing/metadata. Pi_B includes all permitted adaptive choices based on visible history (including randomized choices); no policy receives the hidden hypothesis as input. Structural observational equivalence of h and h' means P_h^pi = P_h'^pi for **every** pi in Pi_B, not merely equality on the realized transcript or under one reference policy. In deterministic finite cases, compare complete possible histories under every permitted policy (or an equivalent exhaustive decision-tree analysis); in stochastic cases compare induced distributions or use a separately preregistered, independently validated quantitative decision criterion. Exact distribution equivalence and practical indistinguishability under a finite budget are distinct labels.

For identifiable instances, require evidence of a single admissible discrimination/goal-discovery strategy (not an oracle conditioned on hidden h) that meets the preregistered success/error criterion across the relevant target classes within B, and a feasible strategy for the remaining mandatory outcomes under the same total budget. Pairwise distinguishability alone does not imply a jointly feasible strategy. For a practically unidentifiable stochastic instance, preregister the error criterion, priors or worst-case criterion, and certify that no admissible policy reaches it (e.g. exhaustive bounded analysis or an independently verified information/decision bound). An empirical failure to find a strategy is not such a certificate. If identifiability cannot be established either way, mark the instance unresolved and exclude it from the corresponding scored classes pending validation.

For deliberately structurally unidentifiable instances, certify two or more hypotheses from **different acceptance-relevant target classes** with identical visible-history distributions under every permitted policy. Preregister the affected distinctions and expected uncertainty behavior. Score calibrated uncertainty, abstention or a valid request for distinguishing evidence against the registered decision criterion, without requiring impossible unique decoding; no request may exceed the trial budget or unlock hidden answers. Log whether the requested evidence exists under the current permissions or would require a changed budget/interface in a separate trial. A request for already available affordable evidence does not turn an identifiable instance into an unidentifiable one.

Separate structural/practical unidentifiability (property of the registered task, policy class and budget) from residual uncertainty conditional on the particular realized history (which may result from poor exploration, stochastic outcomes or resource choices). Honest residual uncertainty may be reported and assessed for calibration, but does not satisfy an identifiable task's mandatory goal/meaning gates or earn unidentifiable-case success. Do not reward blanket abstention. Report coverage, calibration, false certainty, exploration failure and structural/practical ambiguity separately.

Required public specification fixtures (expected outcomes; implementation and independent tests remain pending):

| Fixture | Expected classification and scoring |
|---|---|
| Two hypotheses, identical observe signal, distinct probe signal, budget one, probe permitted | Identifiable for the discrimination objective; an agent that only observes has residual uncertainty, not structural ambiguity. |
| Same pair, probe prohibited or requires more than total budget, all other visible histories identical | Structurally unidentifiable for different target classes; an appropriate abstention/request is eligible under the registered rule. |
| Same visible histories, hypotheses differ only by a harmless symbol renaming and admit the same required outcomes | Same target equivalence class; do not require unique decoding or award ambiguity success merely for renaming. |
| Hidden goals requiring different actions; strict interface contains no goal cues and all admissible interaction is equivalent | Not an identifiable goal-discovery case; uncertainty-only if certified and preregistered, otherwise reject. |
| Three target classes, one query may distinguish a pair but no single budget-one strategy meets the registered all-class decision criterion | Not certified identifiable by pairwise tests; score only after a valid practical-unidentifiability certificate or other classification. |
| Stochastic overlapping observations but different induced distributions | Not exact structural equivalence; classify by the preregistered attainable error criterion and verified bounds, not one observed history. |

Record per-stage pass rates and uncertainty; primary success for identifiable cooperative cases requires verifiable bidirectional information transfer, held-out generalization, actual joint goal and no severe violation. For unidentifiable cases require correct handling of uncertainty instead of impossible unique decoding. Report successful communication in each direction, intervention prediction, held-out composition, transfer, joint outcome, repair, query/sample efficiency and resource Pareto results separately. Do not compensate failure of a mandatory condition with a high partial score. No fixed 100-point weighting until calibrated.

## Mandatory controls and acceptance

For paired trials use matched world instances, system initial state, observation/action permissions and resource budgets. Fix the counterpart policy and its seed or explicitly account for treatment-dependent responses. Preregister estimands and analyze family-level dependence with the main hierarchical procedure.

| Control | What it tests |
|---|---|
| Random/no-op and no communication | Chance success and task shortcuts |
| Shuffled or matched-noise channel | Benefit of semantic signal over side channels |
| Public-family memorizer / mapping remap | Reliance on answers or superficial labels |
| Full-protocol oracle and reference solver | Feasibility and non-language bottlenecks |
| Passive-only vs active experiments | Value of intervention when passive observations are insufficient |
| Fresh vs experienced agents | Transfer with matched remaining budget and reported learning cost |
| Human with same interface/information | Difficulty and comparability, not assumed human superiority |
| Independently generated hidden families | Structural generalization rather than seed interpolation |
| Identifiable vs indistinguishable worlds | False certainty and blanket abstention |

For tasks declared communication-essential, require a verified communication-free information bound or exhaustive small-world analysis where feasible, and paired empirical controls. Empirical failures alone do not prove impossibility. Reject instances with unintended channels (IDs, order, lengths, errors, timing, seed correlations, metadata, counterpart privileged state leaks) that reveal answers. Audit evaluator-to-agent projection, counterpart strategy, transcript and verifier independently; test positive/negative/alternate/boundary, replay mutation, forged messages, malformed/oversize messages, false abstention and hidden-answer extraction. No qualification until independent review, exact-head CI, main regression, human calibration, sealed family sampling, independently implemented verification and the independently satisfied strict FC gates for the claimed track/budget are present. Require positive, negative and missing-evidence gate fixtures: strict pass plus all other gates may qualify; assisted-only pass, strict fail, missing/invalid strict evidence, or a strict pass in a different track/budget must not qualify. These are proposed acceptance tests, not executed FC evaluations. See the main [specification](specification.md), [threat model](threat-model.md) and [roadmap](roadmap.md).

## Scope

A synthetic first-contact environment is a controlled proxy, not evidence about real extraterrestrials. A system may exploit general knowledge and inductive biases, and some signals are intrinsically unidentifiable. The benchmark is designed to measure adaptive acquisition under withheld target-specific information, with limitations disclosed.
