# Matched four-byte Civilization memory controls v1

Partial #6/#17. Separate diagnostic; historical transfer v1, wire and
scores unchanged. Same source/target worlds and shifts. Every run spends
three source actions (informative law experiment and two calibrations),
then three actions per target (receive/send/submit) for three targets,
total 12. The only manipulated input to the fixed target policy is its
four-byte carry record. Learned uses source observation-derived record;
Random discards it and injects one of all sixteen valid law/mapping
records uniformly, independent of source/target; Oracle injects exact
target knowledge using operator-only truth. Oracle is privileged, not
a peer learner. Injection is an intervention, not an action available
to evaluated agents. All carry records have identical format, size and
logical publication cost (four bytes), frozen throughout targets. This
counts the one carried record, not temporary storage or actual memory
traffic. Source experience cost is charged in every condition even when
discarded. The fixed policy is identical and does not receive a mode flag.
No target grade feeds back; there is no adaptive correction in this
experiment. Source/target execution is in-process, not external reset.

Each shift uses 32 alternating-port sequences in learned/oracle and
512 sequence-draw pairs in random (exact Cartesian enumeration, not
sampled randomness or independent observations). Report target pass
counts and all-three-pass sequence counts separately, plus science,
composition, routing and production stages. The 16 random records are
all semantically valid; uniform raw bytes would confound useful content
with invalid serialization. Same source observation and total budget
are used even when content is replaced. A random record can coincide
with correct knowledge, so it is not necessarily wrong. The separate
verifier checks actual source and target reports with existing Rust
report verification, exact fixed-policy actions, literal mapping table,
injected record identity, sequence membership and accounting. It is
not authentication and cannot prove the actual history of a record
when interventions produce identical bytes.

Expected exact random results per shift: 120/1536 target successes
(7.8125%), 32/512 all-three successes (6.25%). Learned stable 96/96
targets and 32/32 sequences; other shifts zero. Oracle always 96/96
and 32/32. With law zero, a wrong orientation can coincidentally satisfy
the composition, send and port-zero conditions; the alternating port
sequence prevents this from passing all three. Strong fresh optimal
control in #49 (64/96 under total12, allowing zero-budget targets) is
a separate control without carry; random memory is not an optimal
fresh baseline. No claim of general memory benefit, equal computation,
unknown-family transfer, human/model calibration, official evaluation,
or authenticated process isolation. All public known-family diagnostics.

CI: all 2304 sequence/condition/draw combinations (6912 targets) per
toolchain, stage predicate checks using literal table, complete
reports, malformed input/record/membership/summary mutations; example
prints deterministic full counts. No external model calls or private
evaluation assets.
