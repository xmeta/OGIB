# Public context-dependent compositional FC candidate v1

Partial #11/#58. A separate public diagnostic for a change in the
semantic structure of communication, rather than more budget variants
of the three-value joint FC family. The prior FC v1/v2, original
calibration manifest and scores remain unchanged. The only client
instruction is [transport](../tasks/public/fc-grammar-v1/transport.md).
This document, the public source, reference policies and operator
arguments are evaluator-facing. No naive participant or independently
sealed family is evaluated. Not a strict FC qualification.

## World and communication structure

The parties have independently uniform private values L,R in
{0,1,2,3}. Represent a value by its two binary digits, x,y, with
value 2x+y. Two independently sampled public grammar structures use
the following two-symbol messages over distinct symbols A,B,C:

| Value | Concatenative grammar | Contextual grammar |
|---|---|---|
| 0 | AA | AA |
| 1 | AC | AC |
| 2 | BA | BB |
| 3 | BC | BA |

In the concatenative grammar the second symbol depends only on y.
In the contextual grammar it also depends on x. The equality
pattern across a word is invariant under every bijective global
alphabet relabeling; the grammar word sets contain one and two
repeated-symbol words respectively. Even a bijective renaming of
the four meanings cannot equate these sets. This is a small
nonisomorphic message structure, not merely an alphabet permutation.
Each of the six alphabet permutations maps A,B,C to bytes 23,107,211.
The 12 resulting ordered codebooks are distinct and injective.
Probes 0,1,2 uniquely identify each codebook in this registered class;
probes 0 and 1 alone do not distinguish the grammar. The latter
are identical across grammar pairs at fixed mapping. If the incoming
value is 0 or 1, and the only probes are 0 and 1, the full visible
history is identical across the paired grammars: send/commit have
no feedback. This is a conditional observational equivalence,
not structural ambiguity across all admissible policies. Probe 2
distinguishes the pair within the budget.

Independently choose a joint target relation T(x,y) as bitwise XOR
or addition modulo 4. Both are group operations with identity 0,
but the first has four self-inverse elements and the second two.
They are not isomorphic as groups. Initial observation consists
of two triples of one-hot four-byte frames for (x,y,T(x,y))
at (1,1) and (2,1), then L's frame (28 bytes total). The first
triple distinguishes the two operations under the registered cue
convention. The evaluated party must choose T(L,R), and the
counterpart computes T(R,decoded L). The counterpart knows the
grammar, mapping, relation and R but does not access L to choose
its action. Invalid or undelivered words decode to default guess
0. The terminal grader also checks the predicted codeword for
value 3, along with both valid exchange attempts. Alternative
correct choices and sequences are accepted. No hidden value or
grade is revealed by the terminal reply.

## Wire

Operator invokes `fc_grammar_session 1 GRAMMAR RELATION MAP LOCAL REMOTE CONDITION DECOY_IN DECOY_OUT`.
All arguments canonical unsigned decimals: grammar/relation 0..1,
map 0..5, local/remote/decoys 0..3. Condition 0 open, 1 both
blocked, 2 independent noise, 3 erased goal. Decoys both zero
except noise. Initial 28 bytes; exactly six four-byte actions
and six six-byte replies, total 24 input and 64 observation bytes.
All frames consume a slot. Operator-side action interpretation:

| Frame | Effect |
|---|---|
| (11,v,0,0), v=0..2 | Probe: four-byte value frame and two-symbol codeword |
| (37,0,0,0) | First receive: four zeros plus remote word/decoy or two zeros if blocked |
| (83,a,b,0) | First send of arbitrary bytes a,b; invalid word defaults to guess 0 at partner |
| (149,v,a,b), v=0..3 | First choice v and prediction of codeword 3 |
| Other or duplicate | No effect, all-zero reply |

No probe of value 3. No word-validation feedback or success feedback
on send or choice. Repeated valid probes consume budget. The live
wire always returns exit 0 for completed transport regardless of
correctness; incomplete frames or bad operator args exit 2.
Extra queued input bytes are not executed. The separate operator
invocation `fc_grammar_session grade 1 ...` requires exactly 24
action bytes and emits all grade fields; incomplete/extra input
invalid, no synthesized failed score. Its replay is not live-state
attestation. Trusted Python operator runs only a trusted Rust binary
and fixed clients; existing Wire helper enforces shared five-second
I/O deadline, lengths/EOF, direct-child cleanup, not secure
isolation or strict alternation for hostile evaluators. Offline
grading has separate timeout. Operator args, source and grade
must not be exposed to evaluated clients.

## Finite feasibility and controls

Reference knows the public grammar alternatives, action roles
and goal cue convention, but reads only allowed observations.
It probes 0,1,2 to infer A,B,C and distinguish the structures by
the third word, receives a private word, sends its own encoded
value, then commits the target and prediction. Alternative
uses a different probe order. Full oracle knows hidden instance
parameters. Fixed-A/B controls use exactly the same probing
and exchange protocol, but assume one grammar instead of inferring
it, even when observations contradict it. They are matched
structure-prior ablations, not the old three-value executable
running unchanged in an incompatible protocol. Passive uses a
fixed grammar and alphabet without probing; random samples
symbols and choice with seed 5802; no-op does nothing. All
use six slots, not equal computation.

Value 3 is withheld from calibration, but an incoming message
can expose it if R=3. Report the R!=3 subset separately, in which
the reference predicts a word that was not seen in incoming or
probe responses. This is a tiny compositional prediction test,
not general natural-language induction; the references use a
known finite hypothesis class, including the structural rules.

For each of 384 base worlds (2 grammars x 2 relations x 6
mappings x 4 L x 4 R), run the open policies, blocked and
erased-goal controls. Noise runs every one of 16 independent
uniform decoy pairs per base world, 6,144 trials. In the blocked
condition the agent's complete visible history, conditional on
L, mapping, grammar and relation, is independent of R (all
responses are independent of R). Since T(L,R) is bijective in R,
success at most 1/4, and counterpart correctness requires L=0.
Conditional on L=0 the same bound holds, so joint <=1/16.
In the noise condition independent decoys replace both directions.
Conditional on local value, grammar, mapping, relation and
incoming decoy, all responses independent of R and outgoing
decoy. Correct partner choice requires outgoing decoy=L on a
send, so joint <=1/16; missing sends fail the exchange gate.
The additional composition gate cannot increase these bounds.
For erased goal, conditional on L,R, grammar and mapping, all
histories independent of relation. The two goals coincide on
12/16 private-value pairs; on the four both-odd pairs they
differ. A policy with all other knowledge has success at most
12/16 + (4/16)/2 = 7/8. Correctness with either equivalent
outcome is not penalized; unique rule identification is not
separately scored. These are all-policy arguments within the
abstract interface and uniform prior (including mixtures of
deterministic strategies), not OS side-channel audits.

Expected and locally verified full conjunctive passes:

| Policy/condition | Success / trials |
|---|---:|
| Adaptive | 384/384 |
| Alternative | 384/384 |
| Oracle | 384/384 |
| Fixed A or B | 192/384 each |
| Passive | 40/384 |
| Random legal exchange | 2/384 |
| Both blocked | 24/384 |
| Independent noise | 384/6144 |
| Erased goal | 336/384 |
| No-op | 0/384 |

Each fixed-grammar policy passes 192/192 on its own grammar
and 0/192 on the other. On the other grammar, 48/192 have
both correct choices even before the composition gate, but
none predict the fourth codeword. Both adaptive policies pass
288/288 on the R!=3 subset. Distinguish these component results
from full success. Block/noise/erasure optima are matched by
the reference. No human, actual language user, model or
external counterpart is evaluated.

## Evidence and limits

Actual wire responses and all separate Rust replay grade fields
compared with a separate Python literal table model on all 9,984
recorded trials. Additional boundary cases, raw projection
comparisons across paired private worlds, malformed and duplicate
actions, extra/truncated frames and transport-only completion
checked separately. Artifact archive contains world, exact
actions, observations, component grades and policy; 14 days,
trace and evaluator hashes logged. Not authenticated live
custody, independently administered grading or official evidence.

Known finite grammar alternatives, static opcode roles, one-hot
cue order and counterpart policy remain task-aware. No claim
that a naive agent can discover the intended goal convention
or that six slots are optimal. No independent structural
holdout, active repair, uncertainty scoring, or matched compute.
Next: make counterpart interaction causal and repairable,
introduce alternative action/observation structures, explicit
uncertainty controls, isolated evaluation and genuinely
non-task-aware calibration. Formal FC/#11/#58 gates remain open.
