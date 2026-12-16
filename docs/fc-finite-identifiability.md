# Public FC finite-world identifiability checker v1

Partial implementation of #11, specifically the deterministic discrimination criterion in [first-contact.md](first-contact.md). No FC trial score, qualification, hidden assets, semantic grounding or communication-essential collaboration is claimed.

## Model and algorithm
Each registered hypothesis has a target equivalence class, initial finite state and total deterministic transition table for the same opaque action indices. Each transition returns an opaque u16 signal and a next state. Positive action costs are identical across hypotheses. Inputs are conditioned on an identical initial visible history; distinct initial histories must be analyzed as separate initial belief partitions. All agent-visible feedback, including any information from the counterpart, must be represented in signals by the task author. This component cannot certify missing channels or whether the registered target classes are scientifically correct.

A belief contains one current state for each still-possible hypothesis. A terminal decision succeeds if all possible hypotheses belong to one target class, not necessarily one hypothesis. At each belief the checker enumerates affordable actions; the selected action must admit success in every resulting signal branch within the remaining budget. Positive costs ensure termination. Memoization shares identical subproblems. This is exact for the declared deterministic finite model and a worst-case certainty objective. Randomized policies cannot improve certainty because each supported choice must succeed. No statistical/noisy-world or approximate identifiability result is implied.

- Identifiable: one admissible adaptive decision strategy exists across all target classes.
- StructuralAmbiguity: a cross-class pair admits no distinguishing policy within budget (all possible histories under identical policies coincide); pair indices are returned.
- BudgetLimited: all cross-class pairs are distinguishable, but no single strategy meets the all-class certainty objective.
- Unknown: search expansion allowance exhausted before proof; never a successful abstention or a classification as structurally ambiguous.

Classification tests the joint strategy first, then cross-class pairs when the joint result is negative. An ambiguity certificate takes precedence over budget-limited classification; if pair checks cannot finish and no ambiguity has been certified, report Unknown. No separate serialized proof tree is emitted yet. The result is recomputable from the finite registered model. Limits: 8 hypotheses, 64 states per hypothesis, 4 actions, budget at most 8, at most 100,000 expanded nontrivial subproblems across the entire classification; terminal/no-affordable-action checks require no expansion. Invalid shapes/costs/limits are rejected separately.

## Verification
Tests implement the permitted/prohibited/costly probe fixture, goal-equivalence and hidden-goal ambiguity, all-class versus pairwise discrimination, stateful interactions, adaptive branching, explicit resource-limit and malformed-model cases. A separately structured direct policy enumeration checks all 64 static binary response matrices with three hypotheses and two actions at budgets 0, 1 and 2 (192 cases), including structural pair witnesses. This is a finite exhaustive comparison, not an independent administrative review or a complete proof of the implementation.

Next: independently checked strategy/proof artifacts, a concrete FC2–FC4/FC7 interactive task family, communication-free control bounds, opaque bidirectional transport and separate counterpart policy. A discrimination result alone does not prove joint-goal feasibility or cover the remaining mandatory FC stages. Stochastic/approximate criteria, real resource limits, leakage audits, independently generated holdouts and calibration remain separate gates.
