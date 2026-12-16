# Public dynamic resource-flow network v1

Tracks #16/#17, partial only. This is an abstract finite logistics simulator (D5), not a real factory, arbitrary physical process, open-ended production or strict FC environment. Public development scenarios, not sealed holdouts. No external agent code is executed.

## Artifact and constraints

Binary format: ASCII OGPN1 (5 bytes), node count n (1 byte, 3–8), edge count m (1 byte, 1–16), n storage capacities (1–12), then m ordered triples (from, to, rate; 1 byte each). Exact length 7+n+3m. Node 0 is source, node n-1 sink; other nodes are buffers. Edges point from a smaller to a larger index; no duplicate edge or direct source-to-sink shortcut. Rate 1–4 units/tick. Unused nodes and disconnected valid graphs are allowed, but are graded on actual performance. Cost = sum(storage capacities) + 2*sum(edge rates), at most 64. The validated artifact is copied into immutable evaluator-owned bytes. The model does not convert material types or model manufacturing recipes.

## Dynamics and scoring

Each scenario resets every node's inventory to zero. At each of eight ticks:
1. Inject as much offered supply into node 0 as its available storage allows; unaccepted supply stays outside the network.
2. Snapshot all inventories and free capacities after injection. Visit edges in submitted order (a fixed priority controller); reserve up to edge rate, unreserved snapshot source stock, and unreserved snapshot destination space. Disabled edges reserve zero. Apply transfers, but incoming stock cannot move again until next tick, and outgoing stock does not release snapshot destination capacity within the current tick. No future-supply or demand oracle.
3. Deliver up to the current demand from the sink's resulting inventory. Record per-tick offered/accepted supply, flows in artifact order, demand, delivered, unmet, ending stock. No demand backlogging; unmet demand is counted permanently.

Demand for ticks 0..7: [0,0,2,3,3,3,3,3]. Supply modes: nominal [4,4,4,4,4,4,4,4]; shock [4,4,0,0,6,6,4,4]. Each mode runs one no-fault scenario and one scenario for each individual edge disabled at ticks 3 and 4, restored at tick 5. Thus 2*(m+1) scenarios in fixed order. Joint shock/fault is included. Pass iff every scenario has zero unmet demand; cost reported separately. There is no minimum throughput beyond the disclosed demand, no required use of every edge, no proof of optimality or generalized recovery guarantee.

## Feasible alternatives and counterexamples

Two independent parallel paths, capacities [8,4,4,8], ordered edges (0,1,3),(0,2,3),(1,3,3),(2,3,3), cost 48, pass all ten scenarios. Three parallel paths, capacities [8,4,4,4,8], ordered edges (0,1,2),(0,2,2),(0,3,2),(1,4,2),(2,4,2),(3,4,2), cost 52, pass all fourteen. These are distinct active topologies. Single chain capacities [8,6,8], edges (0,1,4),(1,2,4), cost 38: unmet totals [0,1,2,0,3,2] in scenario order, hence nominal success is insufficient. No optimal or Pareto-frontier claim. Independent JS arithmetic during development reproduced these feasibility results; actual Rust CI is the integration test.

## Verification and limits

Primary simulator uses batched integer reservations; separate reference implementation moves individual units out of old inventory into staged arrivals and validates all scenario/tick values and the verdict. Test 864 small chain/capacity/priority configurations, full per-node stock accounting, storage and rate limits, no same-tick forwarding, priority differences, distinct viable networks, failure counterexample, malformed/overbudget/topology rejection and tampered results. The reference shares the validated binary format; consistency is not independent administrative control, signed provenance or isolation. No arbitrary code, dynamic rerouting controller language, actual resource metering, unseen law family, external agents or human calibration. The fixed-priority controller automatically skips failed edges but does not learn a new policy. More expressive controllers and material transformations, structural family variation, resource-cost/quality Pareto analysis, hidden scenario control and independent evaluator deployment remain future work. No formal #16/#17 completion.

## Additional independently reviewed reference
PR #20 review 6364813068 identified a cost-44 dual-path design: capacities [4,4,4,8], same four edges and rates as the cost-48 reference. Added as a positive Rust regression; no optimality claim and no change to task semantics.
