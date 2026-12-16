# Public repeated-change and noisy-sensor diagnostic v1

Partial #6. New family separate from historical single-change diagnostics.
Six interleaved worlds, 50 visits each. Each world has two candidate change
times in disjoint windows 8–21 and 28–41, derived by fixed domain-separated
public mixing. Stable uses delta0 twice, Low uses XOR1 twice, High uses XOR2
twice (return to initial law), Mixed uses each of the three nonzero XOR
deltas selected by its own salt at each change. Observation is parity XOR
a deterministic pseudo-random flip with configured threshold 0/8,1/8,2/8.
These are generator settings, not measured independent Bernoulli rates;
report actual flips. Paid full-law query is noiseless. Initial six queries
mandatory; 300 submissions; shared recheck cap0–6. No grade, seed, scenario,
true noise setting or future observation informs the fixed policy.

Every policy uses the same approximate four-state Markov filter, assuming
transition XOR weights [28,1,2,1] and emission match:mismatch weights 7:1.
Assumed distribution differs from actual two-window generator and from
noise0/8 or2/8; even noise1/8 does not imply calibrated posterior. Normalize
to integer mass4096 by floor and assign remainder to the largest raw mass
(lowest index tie). Predict maximum mass, lowest index tie. Query replaces
belief with exact one-hot state. First visit uses paid exact query and
records zero pre-query posterior (no prior prediction). All new policies
have same declared 49-byte carry: 6x4 little-endian u16 masses plus global
spent u8. Not measured RAM/CPU or external reset.

Compare inference-only, scheduled checks at visit16/34, and uncertainty
thresholds 50/65/80 percent (query when maximum quantized mass <= threshold).
Shared slots consumed in fixed visit/world order. Threshold policies are
not value-of-information optimization; deliberate matched-filter controls
expose premature spending and model mismatch. Compare same 64 public seeds
and action cap312, report actual actions, noise flips, corrections (pre-query
MAP wrong and query resolves it), error counts by candidate change phase.
Do not infer independent observations or general agent capabilities.

Verifier reconstructs exact events, separately accumulates literal
transition matrix and normalizes, checks grade, budget, carry and summaries,
shares public generator. Tests 8192 filter comparisons plus endpoints,
2016 paired sequences (4 seeds x4 scenarios x3 noise x7 caps x6 policies),
structural record checks and negative mutations. CI prints and verifies
72 rows of 64 sequences each, 1,382,400 predictions per toolchain.
No arbitrary code, private evaluation assets, external model costs,
unknown-family evaluation, statistical calibration, strict FC or official
qualification. Existing v1/hybrid semantics unchanged.
