# Public interactive communication repair candidate v1

Partial #11/#58. Adds a causal counterpart response and a convention
change to a separate public diagnostic, preserving earlier FC tasks,
calibration-v1 and formal acceptance conditions. Client instructions
are only [transport](../tasks/public/fc-repair-v1/transport.md).
This document, reference policies, generator and operator arguments
are evaluator-facing. Not accepted strict FC.

## World and two interaction phases

Three values, three opaque symbols (23,107,211), all six bijective
codebooks. Old and new codebooks are independently uniform, so the
convention may stay unchanged. Agent has private L, partner has
independent early E and later R, all uniform on {0,1,2}. The initial
15 bytes are three (one-hot value frame, old code symbol) pairs and
the agent's one-hot L frame. These are environmental demonstrations,
not natural-language task instructions. The reference nevertheless
knows their convention, the action roles and the phase boundary.

Slots 1 and 2 use the old codebook and E. At slot 3, the counterpart
uses the new codebook and R without an explicit change notification.
Early exchanges are preparatory only; no early-phase joint score
or persistence of the early partner selection. The target is the
later exchange: A chooses R and P selects L, both must attempt
communication in the later phase. P does not use L when selecting,
only the decoded most recent delivered send. The partner selection
can be changed by another send; the agent's first valid later choice
is binding. No reward for deliberate error or extra actions.

For each legal send, the partner's interpreted value is returned
as a one-hot observation (echo) in the open condition. This is
a causal consequence of the message, not a verdict on whether
it equals L. The echo does not reveal R, the hidden target, or
terminal pass/fail. In the no-echo condition sends still update
the counterpart but return zeros. In blocked, no private message
is delivered and no echo is produced; P defaults to zero on an
attempted send. In no-echo, first-error grading is operator-only;
in blocked it is absent because no message was interpreted.

## Wire

Trusted operator invokes `fc_repair_session 1 OLD NEW LOCAL EARLY REMOTE CONDITION`.
All canonical unsigned decimals: OLD/NEW 0..5, values 0..2,
condition 0 open, 1 no echo, 2 blocked. Initial 15 bytes, seven
two-byte actions, seven four-byte replies (14 input and 43
observation bytes). Operator-side meaning:

| Frame | Effect |
|---|---|
| (37,0) | Receive active counterpart's encoded private value; repeat permitted |
| (83,s), s in the three-symbol alphabet | Send; open echo is the interpreted value frame and zero byte |
| (149,v), v=0..2 | First later choice; early choice ignored |
| Other | No effect, all-zero response |

All frames consume one slot. No grade on live wire. Extra queued
bytes are not executed. Complete transport exits 0 independent
of outcome; incomplete frame or invalid operator invocation
exits 2. Separate `fc_repair_session grade 1 ...` requires exactly
14 action bytes, rejects extra/truncated input and emits the
replayed component grades. The trusted Python fixture uses the
existing bounded Wire helper with shared five-second I/O deadline
and direct-child cleanup, and separate five-second replay timeout.
Not authenticated live custody, security isolation or independent
counterpart execution. Do not expose argv, code, scoring or
operator metadata to a client. Timing leakage not certified.

## Reference, repair and controls

The reference sends the old encoding of L at the first later
slot, observes what the counterpart actually selects, sends a
different symbol, and observes the second interpretation. Two
distinct echoes determine the entire new bijection (six possible
ordered pairs). It receives the later private symbol, sends the
correct new encoding of L, then chooses R using the learned map.
An alternate uses a different second symbol. Both finish within
seven slots; no claim of minimality or naive goal discovery.
The third later send overwrites the previous partner selection.
The first later send may be correct even when the map changes.
Record first_wrong only for a delivered first later send, repaired
when a previously wrong selection becomes correct by terminal
time, and successful repair separately (repair plus joint pass).

The stale control uses the old map for final send and decode,
despite observing changes. The ignore-echo control has the same
physical open channel and receives the same kinds of feedback
but deliberately ignores echo content. Both use the same slots
and action roles as the reference. If feedback is unavailable or
ignored, the policy sends the received later symbol and guesses
R=L (or zero in blocked). This does not require a map estimate.
Random uses seed 5803 and the same communication/choice slots;
no-op consumes seven slots. All have the same action count, not
matched computation or actual messages. The change is a remapping
of the same semantics, not a nonisomorphic grammar change.

## Information bound

With no echo, the early phase is independent of the later map
and R conditional on the old map and L. Even granting E and
the later incoming symbol s, six equally likely (new map,R)
pairs remain: one R per map with new_map(R)=s. Any policy has
a terminal send t and choice v based only on this information
and independent randomization. If t=s and v=L, two of six
pairs succeed; if t differs and v differs from L, one of six
succeeds; otherwise none. Thus joint success at most 1/3,
including adaptive repeated receive or send policies: no later
reply depends on send content and repeated receive is identical.
The same-symbol policy attains it. The argument applies to the
full uniform old/new grid, not a prior conditioned on change.
The ignore-echo policy has the same information restriction by
definition, not a bound on unrestricted open-channel agents.

In blocked, all visible histories conditional on L and old map
are independent of R: all action replies zero. P can only
select zero, so L=0 required, with probability 1/3; the agent
can only guess R with probability 1/3. Joint <=1/9, attained.
These are abstract interface proofs, not claims about OS or
other channels. Finite tests enumerate all terminal send/choice
pairs under each no-echo posterior, check two-echo identification,
and compare fixed traces across equivalent worlds. The stale
baseline has 2/9 success on the full uniform grid, because
the relative permutation must fix both L and R: 1/3 times
1/3 for equal values plus 2/3 times 1/6 for distinct values.
It passes all unchanged maps but only 1/15 of changed maps.

## Results

Full grid 6 old x 6 new x 3 L x 3 E x 3 R = 972 worlds
(162 stable, 810 changed). Eight policies, each on the full
grid, actual trusted live wire and separate Rust replay grade
compared to a separate Python table model. The total is 7,776
archive rows, excluding extra projection and boundary tests.

| Policy | All passes / 972 | Changed passes / 810 |
|---|---:|---:|
| Adaptive | 972 | 810 |
| Alternate | 972 | 810 |
| Stale | 216 | 54 |
| Ignore echo | 324 | 270 |
| No echo | 324 | 270 |
| Blocked | 108 | 90 |
| Random | 92 | 71 |
| No-op | 0 | 0 |

Adaptive and alternate each have 648 first-later-send errors,
all in changed worlds, and repair plus joint pass on all 648.
Stale also has 648 errors and no successful repair. Ignore
echo and no echo each have 216 repaired-and-passed cases by
coincidence under the same-symbol guess; do not equate the
repair indicator with causal learning. The matched ablations
and decoded-observation dependency distinguish the reference.
Random is a descriptive sample, not a measured human/model rate.

Archive exact worlds, actions, observations and component
grades with logged hashes and 14-day CI retention. Independent
review pending. The current task-aware reference knows the
finite family, old demonstration convention, timing and
semantics of actions/echo; counterpart is a fixed evaluator
policy, not a second independently running intelligence.
No non-task-aware participant, independently sealed families,
authenticated provenance, uncertainty scoring, or official
qualification. Next: unknown action structures, goal
convention and ambiguity/abstention, independently controlled
counterpart and runner residuals. #11/#58 remain open.
