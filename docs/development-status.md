# Current development evidence index

Snapshot 2026-12-17 JST; source tree a860ca343b6f6f5a11ee6e545e12909c366acd63. This is a dated navigation aid, not a live status service or an acceptance decision. GitHub PR/CI and Issue #1 history remain the evidence record. Update on meaningful gate changes; preserve historical evidence. See [roadmap](roadmap.md), [operations](development-operations.md), [specification](specification.md) and [threat model](threat-model.md).

## Gate inventory

| Gate / tracker | Public development evidence | Missing acceptance evidence / next action |
|---|---|---|
| P0 / #1 | Four native public demos, initial tests and PR #2 integration | Development pilot only; not official qualification |
| P1 / #3 | Bounded text/binary IPC, #43 gateway, #45 separate Python grade comparison to Rust offline replay | All-domain protocol, independently trusted run identity, live grade evidence, complete adversarial boundary checks |
| P1 / #4 | #44 fixed client in DynamicUser/cgroup, 17 probes, cleanup and bound receipts | Arbitrary untrusted agents are NOT authorized; full exceptional-path cleanup, isolation audit, end-to-end resource metering and authenticity |
| P2 / #5/#57 | #55 curated 24 positive cases in seven diagnostic IDs; actual trusted reference/zero sessions | Same cap not same consumption; structural family independence, alternative and stronger controls, shortcut-resistant D2/D5, human/model calibration, raw evidence retention |
| P3 / #6/#16/#17 | Public science/engineering, memory/transfer and Civilization diagnostics, e.g. #19–27 and #48–54 | D4/D6/D7 coverage and integration into evaluation inventory, independent semantic families, process resets, matched total compute and unknown-domain transfer |
| P-FC / #11/#58 | #14 finite identifiability checker, #36 opaque goal, #39 assisted bilateral, #46–47 exact known-family baselines | Strict nonlinguistic joint task with distinct semantic structures, goal identifiability, leakage audit, sealed family holdouts, calibration and acceptance per claimed track/budget |
| Web / #31/#41 | [Public practice](https://xmeta.github.io/OGIB/) via #34/#38/#42; held-out D2 practice UI | Real browser replay and deployment hash evidence, accessible human calibration; UI restrictions are not native evaluator or security boundaries |
| P4 / #7 | Proposed statistics/qualification plan | Independently held assets, calibrated sample size/thresholds, human baseline, costs and preregistration; no official execution |
| P5–P6 / #8 | Prospective comparison design | Independent external-task predictive validity, contamination/attack audit and version evolution |

No official qualification, official scores or benchmark superiority has been established. Public reference feasibility, CI, partial deliverable acceptance and formal gate acceptance are distinct.

## Fixed evidence anchors

| PR | Exact head | Merge commit | PR CI runs | Main push CI runs | Independent approval |
|---|---|---|---|---|---|
| #55 | 8c4108b6d21a2915b56bf8e3b724eb40ee693897 | 9ca46b6a0b70132dea7b7fbff1f2e73b059ab786 | 49893441114 / 49893441101 success | 49895611726 / 49895611495 / 49895936229 success | metasquare-jp, PRR_kwDOWVNgVM8AAAABfEBzZg |
| #59 | 2266fcbe23da44b76f02a0579a99af636c03ddff | a860ca343b6f6f5a11ee6e545e12909c366acd63 | 49894142796 / 49894142889 success | 49897065187 / 49897065293 pending at snapshot | metasquare-jp, PRR_kwDOWVNgVM8AAAABfEB4Pw |

For other evidence see [#57 case audit](https://github.com/xmeta/OGIB/issues/57#issuecomment-7784457261), [#58 residual audit](https://github.com/xmeta/OGIB/issues/58#issuecomment-7784458199) and [#56 baseline](https://github.com/xmeta/OGIB/issues/56#issuecomment-7784459146). Do not substitute a later successful run for an unverified exact revision. CI logs record tests reported by CI, not new local executions by the PM.

## Post-snapshot integration evidence (2026-12-17 JST)

| PR | Exact HEAD | Merge | PR CI (Rust / Web) | Main CI (Rust / Web) | Independent approval |
|---|---|---|---|---|---|
| #59 | 2266fcbe23da44b76f02a0579a99af636c03ddff | a860ca343b6f6f5a11ee6e545e12909c366acd63 | 49894142796 / 49894142889 success | 49897065187 / 49897065293 success | 6379567167 |
| #60 | 1634b6dc9a95d8f2ce2fa228257a07a1cb5c0d85 | 178c573ba0954a5c49fdd7bd44e84a897348702d | 49896019590 / 49896019615 success | 49897730401 / 49897730598 success | 6379735631 |
| #61 | a18c746d648288a25dc56be86272d3c8b5679e58 | 354f5e58d8754824b04b071ddcf1cfb1bdab4cca | 49897450756 / 49897450773 success | 49928565145 / 49928565112 success | 6380192626 |
| #62 | 23b51ae1d3aafce9e76e95f34cb4c677a4b497bb | e6951780dd022209e2e02ed27ba3c41bba459996 | 49898166424 / 49898166310 success | 49928588507 / 49928589192 success | 6380193803 |
| #63 | cc521e665f85eb9c3306432ccc5483e3f9635df8 | 10e3d445279034d0d8d4ba88f8bde9d087d11c1e | 49929443354 / 49929443331 success | 49993761176 / 49993761227 success | 6386275894 |
| #64 | f310e7313b89c81b0f63562733e9903721a7c321 | c12e33bc71191502fcf8e4c27c4b52e417d59a29 | 49994708624 / 49994708340 success | 50019724719 / 50019724879 success | 6387557557 |
| #65 | 50bb1260b5ebdeea6bbd7bdc98720309cba038c9 | f1b767a771bbb11c0a29464a47c56c742c292d73 | 50021192935 / 50021192835 success | 50024586806 / 50024586623 success | 6388759412 |
| #66 | 4189f1922916e8f65b616ab44c4f179b4c6af5c9 | 40ef11ffe81d7f94a772b749a94a1fbe3e4f3d05 | 50025928654 / 50025928623 success | 50027281284 / 50027281369 success | 6388990338 |
| #67 | 401b18a59cd0f7d9695918e61fd7eb6aa9e3ff21 | de76d5442686ded0622a8afebb756359cc36f341 | 50028507646 / 50028507665 success | 50031552154 / 50031552226 success | 6389170501 |
| #68 | 28ef6b1e4d06591fbe3355e7d0de2fbc09a77e00 | d3729af7678a567e714c5240158f788fa04cfb3a | 50032670016 / 50032670006 success | 50044046632 / 50044046735 success | 6389937635 |
| #69 | f3435e4b14c472955e87ce19c1c35cc3f52c6eb0 | 301f1529a1602197ebb1915985cd5adfe1a730e5 | 50045146611 / 50045146869 success | 50049774005 / 50049773986 success | 6390884596 |
| #70 | 20fd428075dea28a5d6e70cd6ba22296d7342e7b | 4eb8593ccdc376c0c3cdb53822e924f7df95d748 | 50050786793 / 50050786836 success | 50053759731 / 50053759665 success | 6391235098 |
| #71 | 3897955ba148365073a1fd85845462b459ac5a44 | 8afdf2e8531400088ff1f4ebd54b1c3d45458cb2 | 50056851142 / 50056851145 success | 50061127661 / 50061127666 success | 6391873595 |
| #72 | 5fdf26fcd174ea096f605e25d8013feb54ba6b00 | c4ed07ba5ea5d90452cdd3e7006b53e2b895965e | 50064413921 / 50064413851 success | 50069306694 / 50069307098 success | 6392597755 |
| #73 | c5ce8ae00f82ed49b2c2cf14be902834bb8c0291 | 92246272ed3116cbedea15db9fea20bd0ab17b1b | 50069595567 / 50069595641 success | 50070840261 / 50070840185 success | 6392628412 |
| #74 | f6a2f0a3bebf394e7772ca15d7e6f542638aa71e | 0787e20cbc4bdc1880eb10e0d059120e453506ec | 50075088227 / 50075088217 success | 50161722026 / 50161722231 success | 6393440838 |

All listed approvals are by metasquare-jp. #60 adds a standalone public D6
diagnostic, not full practical work. #62 implements frozen v1 manifest,
policy/receipt replay and 14-day evidence archives. Its independent review
recorded the following PR archive API metadata (not independently downloaded
or re-executed):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17045796916 | d019e7c17def42d7eb44744b852c821766b26eae297854c2c14d6fc414d5a820 |
| stable | 17045494507 | ade09e4457b509132d54e13e4d5495b60e75552f6bc3a504b20f497ab3eb97f4 |

#63 integrated the separate evaluator-side [D2 held-out diagnostic](causal-heldout-v1.md).
Its review records 455 matching trace rows per toolchain, public reference
and alternate 65/65, direct-target and constant 1/65, random 0/65,
two-probe 6/65. The same review reports 1,031,730 independent mathematical
prediction recoveries with no discrepancy; this is not a separate Rust
execution. Its PR archive API metadata (not independently downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17059469767 | 377462bdba3d69c1723f4445dead9f66f619c0c7107a5646df5a352d96c7fa9f |
| stable | 17059457529 | fdd3abb16f3a9311d22c1aa61b081633c59ec5860af94b13f7e02f422290b3a2 |

#64 integrated the separate [D5 constrained-site diagnostic](engineering-sites-v1.md).
Review reports 8,064 candidate evaluations, 80,730 scenario comparisons
and 645,840 ticks with no disagreement; this is an independent numerical
model, not independent Rust execution. CI records 456 differential
artifact grades per toolchain. Reference/alternate 6/6, fixed-artifact
cross-test 6/36; public relabel/load template remains possible.
PR archive API metadata (not independently downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17087644856 | 294d4647273210ef2c2425786cf04a38e2982ea5d00f688b383ce173a39ff016 |
| stable | 17089140496 | 038eac2c3ba94203a840c22e6bc27343700db33ea263b27ddc1beb26dd72e3c4 |

#65 integrated the [opaque joint FC candidate](fc-joint-opaque-v1.md).
Review reports a separate 25,284-state belief DP with a five-action
open optimum; the v1 live kernel is six fixed slots. Each CI toolchain
records 12,312 wire/grade comparisons. Task-aware reference, not
strict qualification. PR archive API metadata (not downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17101090330 | 825705652c42b7d41d90b33e20a4b587f6e118b7cebb4c645239679ca8733303 |
| stable | 17100990421 | c430d1672dcd98d632eef5064131602bcad7dbc4e8814e747b1a367417b324c1 |

#66 integrated [variable action budgets and optimal baselines](fc-joint-budget-v2.md).
CI records 13,608 v2 comparison rows, 648 additional v1/v2 parity
comparisons, unchanged 12,312-row v1 regression. Review independently
reports a constructive observation-only, condition-unknown policy
evaluated on 63,504 finite-model sessions, attaining all six
condition-specific optima simultaneously. Therefore the equality
with the condition-known average extends to arbitrary mixture weights
if within-condition priors remain uniform. This is a reported
independent model result, not independent Rust wire execution or an
implemented constructive-policy replacement in the repository.
Avoid further redundant DP variants; prioritize structural grammar,
repair, uncertainty and runner work. PR archive API metadata (not
independently downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17101498482 | 395420046064d58c6ed4a3a98b9591bea6a4bb30647f167c10415634d2298c20 |
| stable | 17101623357 | 7ccb0a1575d46572eb91718e8fccdba02313b6d0a2756e3b9eb27dafe04be33d |

#67 integrated [nonisomorphic context grammars](fc-context-grammar-v1.md).
CI records 9,984 actual wire/grade comparisons; adaptive384/384,
fixed grammar192/384 each, unseen-received-word subset288/288.
Review reports a separate 7,560-state belief DP, two probes (1,2)
identify all 12 registered codebooks, five slots suffice for open
success, four slots give360/384. These shorter horizons are
counterfactual for the fixed six-slot wire, not new live results.
Public known-family references, not independent held-out families
or naive language acquisition. PR archive API metadata, retrieved
after merge (not independently downloaded or replayed):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17103707675 | c25229596d1e932cb653830aecded25d29729c0acda346fa574a1b4a2dd2826d |
| stable | 17103102782 | 30cf4f7820a9cccb2b3623ff02cdbdabced6a0186b1174b85057456f43b6f780 |

#68 integrated [interactive repair](fc-interactive-repair-v1.md).
CI records 7,776 actual wire/grade comparisons; adaptive and alternate
972/972, changed810/810, first-error648/648 repair+pass. Review reports
6,804 independent model sessions and 3,216 belief DP states; five
later slots suffice for perfect open success, four slots attain 2/3
under full uniform prior. Shorter horizons are counterfactual, not live
wire results. The known phase boundary and independent later map make
the early exchange unnecessary for later success; this is not evidence
of autonomous change-point detection or transfer. PR archive API
metadata reported by reviewer (not independently downloaded or replayed):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17103539821 | ee9f73ced6b13eb48411873bfa9bd0dde20ba427c4b1ee7a2f02be109c6d3c98 |
| stable | 17105606704 | d17515b476543e903d510cd4185f43d255b677e17cc29da6ced30006dd963a62 |

#69 integrated [finite uncertainty scoring](fc-uncertainty-v1.md).
CI records 1,024 matched wire/grade rows plus 1,440 additional
canonical report/sequence comparisons. Review reports 47,104
independent mathematical report/policy cases with no disagreement.
Adaptive128/128, warranted resolution64, appropriate abstention64.
Standalone deterministic known-family diagnostic, not probabilistic
confidence calibration or joint strict FC. PR archive API metadata
reported by reviewer (not independently downloaded or replayed):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17110628223 | 55a3f90e26f765ccd11e900b9a46e039cd8837f8bb6ea4a0dcd0e6f0c7c6fc85 |
| stable | 17110678020 | 147b7fadda1183101c9010259effde9c07bc416ea0770f76c160527e01025c18 |

#70 integrated [bounded calibration evidence ingestion](calibration-ingest-v1.md).
CI verifies 48 public sessions and 242 files via the private snapshot;
13 new tests and 7 historical mutation tests pass per toolchain.
Review reports 28 additional synthetic acquisition tests, not a
separate full-suite or Rust execution. No authenticated provenance,
atomic source-tree snapshot or hostile-filesystem guarantee.
PR archive API metadata reported by reviewer (not independently
downloaded or replayed):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17116161470 | ec0b7a053785da064aa32ddddcbc6be19df1d8c3c77ee3d17cd56d4ff48ab339 |
| stable | 17114247945 | 2512aabe6b70bab958e502e164da88532479ce6d9bc6c314c2bf95e1b1ffe9b4 |

#71 integrated [durable public attempt registry](calibration-registry-v1.md).
Independent review reports 62/62 conflict operations rejected
after correcting implicit SQLite REPLACE; CI 11 registry tests,
13 ingest and 7 historical mutation tests per toolchain.
No independent custody or execution authentication. PR artifact
API metadata retrieved from exact run (ZIP not downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17117173329 | 7372f11f664b73489ad42bbfe26ee78ea3699717b19073dcd2cc88aa52a25d3c |
| stable | 17117582660 | 3c79106144045add514465dde3550ec0a0f6eed1bb67349f97a503ee289bd607 |

#72 integrated [bounded ZIP verification](calibration-archive-v1.md).
Independent review reports 31 metadata cases, including 13 pre-parser
rejections and 18 normal/boundary agreements; eight archive test
methods per CI toolchain. ZIP64 parser ambiguity corrected. No whole
archive authentication or independent download/replay. PR artifact API
metadata (ZIP not downloaded):

| Toolchain | Artifact ID | SHA-256 (ZIP, API metadata) |
|---|---|---|
| 1.85.0 | 17121003613 | 73ebff851a2eaa2e5684fb2f5c5c8e860644caef98d22bd8fa09e1c729be2011 |
| stable | 17121512733 | a9c0827dc5a78558aafa621960b1c4fa4e89969e8796ad9f0ac9c893b12cb253 |

#73 integrated [attempt-bound calibration](calibration-binding-v1.md)
after incorporating #72. Exact final HEAD approval 6392628412
by metasquare-jp was submitted 2026-12-17 13:53:18 UTC, before
merge at 14:03:36 UTC (GitHub review ID endpoint and PR metadata
rechecked; no retrospective approval). Both CI variants succeeded.
Public nonce/receipt binding, not authenticated live execution.

#65/#66/#67/#68/#69/#70/#71/#72 archives expire 2026-12-31 UTC. Earlier #62/#63 archives expire 2026-12-30 UTC; #64 retention is 14 days. Expired evidence is unavailable, not a pass.
No official gate has closed. Historical snapshot above and below retained.

## Immediate work packages

- #57: Keep calibration-v1 unchanged. Direct target probing solves native causal v1; constant submit16 solves native engineering v1. Treat them as regression diagnostics, not evidence of causal discovery or design. Prioritize a versioned evaluator-side held-out causal task and a constrained artifact engineering calibration. Retain #55 reviewer follow-ups: freeze manifest version, archive raw traces and receipt/grade bindings, independent suite verification, publication atomicity.
- #58: Develop a minimal public strict-FC candidate and independently check observability, communication necessity and semantic leakage. Do not label assisted or fixed public-family results strict qualification. Continue runner residuals with safe trusted fixtures.
- #56: Maintain evidence index and measure PR wait reasons. Baseline #45–54 median lead 19.12 min, first review 5.25 min, 9/10 first approvals; no proof of excessive PR granularity. Next ten merged PRs are a comparison cohort, not a target.
- #7: Preserve existing proposed caps and sample sizes pending calibration; actual costs are not caps. Use actual cumulative input/cache/output/retries/tools and model-specific versioned tariff. See [cost correction](https://github.com/xmeta/OGIB/issues/7#issuecomment-7784318001). Do not reduce sample size merely because a hypothetical cap total is large.

Snapshot exception: #60 standalone D6 source reconciliation (HEAD 1634b6dc9a95d8f2ce2fa228257a07a1cb5c0d85) has exact-head CI success and independent approval, but was open at observation. Not in the snapshot tree; do not count as integrated. Review notes a fixed field-role layout that needs a template-shortcut control. Keep work on structural diversity distinct from natural-language or official D6 claims.

Human participation, paid external runs and private assets require applicable permission; no secrets or hidden samples in this index.
