# Evidence-gated development operations

Operational implementation of #56; work packages #57 and #58. This document governs development scheduling, not qualification. Existing specification, roadmap, threat model, strict FC gates, and owner permissions take precedence. Never weaken historical tests or change official criteria through this process.

## Current priorities

| Queue | Work | Exit evidence |
|---|---|---|
| 0 | Resolve active PR review/rework and integration before new work | Exact-head CI, independent review, main regression and Issue synchronization; see [dated evidence index](development-status.md) |
| 1A | #57 / #5 / #31 / #41: public case calibration | Case matrix; observation-only feasibility; matched controls; browser replay; calibration plan |
| 1B | #58 / #3 / #4 / #11: formal runner residuals and minimal strict FC pilot | Residual matrix, bounded public vertical slice, independent grade and leakage controls |
| 2 | #6 / #16 / #17: coverage gaps and capability controls | Extend only against identified measurement gaps; preserve existing diagnostics |
| 3 | #7 / #8: statistical and external validity plans | Preregistered sampling, costs, comparison, independent asset custody; execution after relevant dependencies and permission |

Public human/agent practice may proceed before formal isolation only under the existing trusted public protocol and appropriate permissions. Do not run arbitrary untrusted agents. Standalone D6/D7 acceptance and independent family diversity remain explicit coverage gaps; check the dated evidence index and current PRs rather than treating this as an immutable implementation count. Existing D8 and memory results remain useful, but additional variants require a stated unanswered question, comparison and stopping criterion.

## Task readiness and status

Use an Issue or a linked work package with objective, dependency, exact base, scope, capability/construct, hypothesis or defect, alternatives and negative controls, expected evidence, cost/permission, acceptance and owner. Avoid creating separate Issues for individual mechanical steps.

- PENDING: defined, not started. Ready only if dependencies and permissions are satisfied.
- IN_PROGRESS: named executor, branch/experiment identity, next concrete action.
- BLOCKED: reason, evidence, responsible role, unblock condition; choose other ready work.
- IMPLEMENTED: artifacts exist at an exact revision; no assertion of verification.
- VERIFIED: tests and relevant research/negative checks passed for that revision; independent acceptance may still be pending.
- ACCEPTED: applicable pre-existing acceptance conditions, exact-head CI, independent approval, merge, main regression and Issue evidence synchronization all satisfied.
- FAILED/CANCELLED: retain evidence, reason and successor if any. Do not erase historical failures.

A PR can be accepted as a partial development deliverable while its parent gate remains open. Missing or stale evidence is not a pass. Examples: merged with main regression pending = not ACCEPTED; CI green with no independent review = not ACCEPTED; verified public assisted FC = not strict FC qualification; reference solver success = not generalization or human feasibility.

## Scheduling and review

Start with a provisional WIP limit of three execution packages (two implementation, one research validation); independent review is separately queued. Adjust downward if capacity is unavailable, or after recording a justified trial; never claim agents are running without observation. Resolve ready review/rework and blocked dependencies before starting another feature. Keep PRs coherent by independently testable functionality or research hypothesis; neither minimum nor maximum line count is a gate. Group related implementation, test, verifier and documentation changes. Separate unrelated risks.

Implementation, Issues and PR operations use xmeta. Genuine independent review and review submission use metasquare-jp by a reviewer uninvolved in implementation. For measurement-changing work, additionally inspect construct validity, alternative solutions, confounds, observation-only feasibility, matched controls, leakage and invalid-run classification. For protocol/security changes inspect adversarial boundaries and fail-closed behavior. Record the evidence and reviewer scope; do not label developer self-checks independent. No merges before required checks and approval.

## Evidence and experiment record

Each accepted increment links Issue, PR, exact HEAD, CI runs/results, review identity/revision, merge SHA, main runs, artifacts or trace/receipt hashes, tested range, negative cases, remaining gaps, and next action. Preserve append-only historical evidence; maintain a concise current index. Record OBSERVED/REPORTED/VERIFIED/INFERRED/HYPOTHESIS/UNKNOWN where distinction matters. No secrets, hidden evaluation assets or credentials in public records.

For research record generator/seed split, task information, policy knowledge, action/compute/time limits, controls, denominators, invalid/missing cases, verification method and version, effect and limitations. A known public generator reference is not an unseen family solver. Distinguish exhaustive, sampled, simulated and actual wire execution. Separate exploratory results from confirmatory tests. Freeze the comparison before confirmatory data; publish negative results; stop repeating public parameter searches when they do not address a new validity gap.

For each successful-required public case record feasibility under allowed observations, budget, alternate solutions, oracle versus non-oracle, no-op/random/search, shortcut and independent grader results; distinguish structural nonidentifiability, insufficient budget and UNKNOWN. A missing check is not a failed agent trial. Human data requires consent and appropriate privacy handling; paid external execution and private evaluation assets require separate authorization.

## Progress and cost

Snapshot on handoff/merge: ready/active/blocked tasks, latest evidence and missing gate conditions. Track accepted capability/gate coverage, case-level feasibility, grader disagreements, unresolved shortcut defects, human/model calibration coverage, supported/refuted hypotheses, PR lead time, first-review outcomes, rework, CI duration and actual resource cost where available. UNKNOWN rather than zero when not measured. Review the next ten completed PRs against the initial snapshot (#56); compare similar task types and record overhead/defects before changing PR granularity. Do not optimize throughput at the expense of validity.

Public pilot, research comparisons and official qualification are separate reporting strata. No official score, certification, hidden holdout or superiority claim follows from this operational document.
