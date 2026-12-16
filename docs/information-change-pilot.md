# Public one-query information value diagnostic v1

Partial #6. Same public hybrid worlds; old scores unchanged. Fixed marginal
prior per world: stable weight 30, each of 30 low-bit and 30 high-bit
single-change times weight 1. No scenario, true seed, other-world labels,
grade or future observations provided to policy. This is an assumed
independent marginal model, not the joint distribution of the balanced
mixed generator. Initial full query reveals the initial law; thereafter
each observed parity eliminates inconsistent hypotheses. Query reveals
current full law and filters again. Current submission maximizes marginal
posterior correctness, ties choose smallest delta relative to initial.
Unlike previous reference policies, free parity is used directly to
predict the low bit; compare InferOnly using identical inference but no
rechecks to separate inference from paid-query effects.

For a belief B and current visit v, partition by current query answer,
then for each remaining visit t including v compute the expected number
of correct predictions under MAP with the free parity at t, both with
and without the current query. Value is the sum of integer improvements
divided by total belief weight. **This is a single-query lookahead with
future individual parity observations only**, not a globally optimal
Bayesian policy or full sequential future history planning. Gain policy
queries when this value reaches a predeclared integer threshold and a
shared recheck slot is available; cap 0–6. Threshold is not optimized
online and does not compare competing worlds globally. A common 55-byte
serialized carry (6 initial laws, 6 little-endian 61-bit masks in u64
slots, one spent count) is used for all new conditions. This is declared
carry only, not actual peak memory or computation cost.

Separate literal hypothesis-list verifier checks all episode data,
query value, exact selection and budget; shares world generator.
Tests compare bitset value with literal calculation, verify 448 paired
sequences across four seeds, four scenarios, seven caps and four
policies, plus negative mutations. Example prints all 28 public
64-seed summary rows (fast bitset policy; full literal verification
is exercised in tests, not on every summary row). No private data,
external reset, human/model evaluation, statistical independence,
unknown-distribution optimality, strict FC or official acceptance.
Compare old 7/13-byte methods separately when discussing resource
Pareto tradeoffs. Public threshold comparisons are exploratory.
