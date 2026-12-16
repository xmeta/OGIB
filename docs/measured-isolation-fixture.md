# Measured restricted public fixture v1

Partial #3/#4. Combines existing fixed DynamicUser service and #30 separate gateway/evaluator lifecycle group. No arbitrary agent execution or real private assets. The measured fixed client repeats all 17 checks (including both stage and sentinel ST_RDONLY), runs the existing public protocol and on terminal emits a Boolean preflight marker then waits for EOF. Operator retains an observation pipe writer, waits for valid gateway completion and samples the still-active worker's actual cgroup (exact dedicated unit, main PID and sole direct process membership, populated state, cpu.max, memory.max, swap/pids limits, CPU usage, peak memory, OOM and pids events), then closes the pipe and checks normal exit, inactive service and absent/empty group. Gateway and evaluator are born in separate delegated cgroup, cleaned with existing two-kill/reap/empty/counter/removal contract. Cleanup steps are attempted independently and sentinel contents checked even on failure. Any execution/cleanup/verification failure prevents combined.json. No unbounded fallback.

Worker resource scope ends at live terminal sample, not exit; includes trusted preflight and wait up to sample, excludes final shutdown and systemd-run/supervisor. Gateway counters include its group through cleanup, not launcher/supervisor. Fixed service quota (one CPU), memory 64 MiB, swap 0, 4 tasks and 5s runtime limit; sample actual kernel control values and zero recorded limit events. No worker cumulative CPU threshold in this variant. Gateway configured controls as #30; declared cumulative CPU/wall fields in Limits are configuration metadata, not separate enforced gateway thresholds. Worker and judge peak memory are not summed because peaks may occur at different times. Total CPU/memory, GPU and external cost are explicitly unknown.

Independent-of-runner offline consistency validator checks original plan and evaluator via gateway.verify, fixed policy against visible transcript, exact sample/cleanup schemas, Boolean checks, types and ranges, group naming, actual worker control readback, zero OOM/pids events, cleanup flags, component hashes, and binds all records to combined.json. Expected policy and launcher supplied independently. Boundary Boolean marker is self-reported by the fixed trusted client; kernel counters sampled by operator. Hashes and consistency cannot authenticate an operator-fabricated coherent bundle or prove absence of side channels. No claims of official security or score. Test all four domains plus valid fail/exhaustion in real systemd/cgroup/kernel, outer and inner record tampering incl rehashed bad inner fields. Existing #32 regression remains. No host arbitrary code, no paid runs, no private generator. Remaining independent audit, fault injection of new supervisor, bounded logs for hostile agents, supervisor sudden death, external isolated host, authenticated evidence and complete resource accounting.

## Version 2 attempt binding

The v1 reader and record format remain available. The v2 operator generates
a fresh 128-bit attempt identifier and expected manifest after allocating the
judge group but before launching either process. The expected manifest is
retained separately in operator memory. It binds original plan bytes, exact
evaluator and components, logical run/repeat, policy, worker unit and judge
group. The derived gateway plan differs only in run_id (attempt identifier);
the offline verifier reconstructs its canonical bytes independently from the
original plan and expected manifest. Each v2 isolation and cleanup envelope
binds the attempt ID and manifest digest and is checked against actual
lifecycle identities and the inner v1 payload. The verifier also checks the
failure record, gateway plan/transcript and inner combined record. Only
attempt.json is v2 completion evidence; an inner combined.json is not enough.
The expected manifest must come from the operator, never be inferred from the
bundle. No fallback, authentication, durable manifest registry or protection
against a fully fabricated coherent bundle is claimed. Existing v1 evidence
is not reinterpreted. Tests run two attempts with identical logical plan,
substitute records and the entire gateway, and rewrap the other attempt's
lifecycle payloads. Real process/kernel test injects supervisor sample failure,
checks independent cleanup, preserves failure details and prohibits completion.
Other fault paths and supervisor sudden death remain open.
