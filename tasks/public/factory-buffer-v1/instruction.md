# Buffer a production line against disruptions

Public development task, D5, family factory-buffer, task version 1. Do not report as official hidden evaluation.

Submit exactly ten bytes: ASCII OGIBF1, then four unsigned bytes (machine count 1–8, raw buffer capacity 4–12, finished buffer capacity 2–10, target finished inventory 1–finished capacity). The cost is three per machine, one per raw slot, two per finished slot; cost must be at most 48. Initial stock is 4 raw and 2 finished in each scenario. Each machine produces at most one item per tick, one raw and one power unit per item. The controller fills toward target stock. Per tick: accept supply up to raw capacity, produce subject to surviving machine count, power, raw stock and target, then fulfill demand. No demand may be unmet at any tick of any of the three eight-tick scenarios.

| Scenario | Demand | Supply | Power | Machines lost |
|---|---|---|---|---|
| nominal | 3 × 8 | 4 × 8 | 5 × 8 | 0 × 8 |
| supply_shock | 3,3,4,4,3,3,3,3 | 4,4,0,0,6,5,5,5 | 5 × 8 | 0 × 8 |
| power_fault | 3,3,4,4,4,3,3,3 | 4 × 8 | 5,5,1,1,5,5,5,5 | 0,0,0,0,1,1,0,0 |

A different feasible design is equally valid. Cost and tick telemetry are diagnostic; only hard constraints determine pass. Scenario values are public fixtures, not a generalization or secret challenge.
