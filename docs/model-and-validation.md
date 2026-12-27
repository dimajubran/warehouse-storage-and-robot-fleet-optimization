# Model and validation notes

The supplied group report, Python scripts, five input CSVs, and seven serialized outputs formed the reference for this portfolio edition. The system and submission requirements below come from the group's report and implementation. The archive did not include a separate instructor brief.

## Inputs and model assumptions

- `storage_inventory.csv` contains pallet type and stocked quantity. `demand_probabilities.csv` contains one demand probability per type. Each order file holds one request per row in FIFO order, with repeated identifiers representing separate requests for the same type.
- A slot is `(Aisle, Depth, Side)` with zero-based coordinates. Depth 0 lies one meter from the aisle entrance. Pallets are removed from the initial stock without replenishment during a run.
- The model excludes cross-aisle traffic conflicts, acceleration, charging-station travel, and idle energy draw. Aisle blocking delays departure when needed. Task duration starts at the recorded departure, so any earlier delay is outside the task-duration KPI.
- Reservation calendars retain only the latest release time for each resource. The dispatcher evaluates current tasks in order and does not insert later tasks into earlier gaps. This rule can generate waiting even when another feasible schedule might finish sooner.
- The battery state is recorded at task start and task end. Charging segments use the model's constant charging rate. There are no measured in-transit battery samples.

## Output schema

| Output | Contents |
| --- | --- |
| `storage_assignment.csv` | One row per occupied slot, in assignment order, with pallet type and round-trip distance in meters. |
| `orders_*_retrieval.csv` | One row per request, in FIFO order. Includes pallet type, robot ID, departure, unload start and completion in seconds, start and end battery percentages, and the three slot coordinates. |
| `orders_*_charging.csv` | One row per reserved full recharge. Includes robot and station IDs, start and end times in seconds, and start and end battery percentages. Rows follow reservation order. |
| `scenario_metrics.csv` | Makespan, hourly-equivalent throughput, task duration, I/O utilization under both time windows, battery, and charging KPIs derived from the logs. |

The archived fleet workload was also reproduced. The counts by robot ID 0 through 4 were `11, 9, 8, 7, 5` for Run 1, `13, 10, 7, 5, 5` for Run 2, and `9, 10, 9, 7, 5` for Run 3.

## Portfolio implementation changes

- Consolidated the overlapping batch entry points in `retrieval.py` and `charging_log.py` into `python -m src.run_project`. Default paths resolve from the repository root.
- Passed the assignment directly into the simulator and replaced pickle output with readable CSV. The archived retrieval location field is split into aisle, depth, and side. The alternate unused direct-pallet pickle loader was retired with the pickle interface.
- Kept the original priority scores, travel and energy constants, slot and robot tie-breaks, FIFO policy, charging behavior, and resource reservations.
- Added automated feasibility checks, KPI export, and plot generation. The academic PDF, original pickle binaries, and OS-generated files are omitted. This document and the README preserve the report's methodology, results, and team credit.

## Reproduction checks

The local archive comparison matched all 100 storage mappings in assignment order, 120 retrieval records, and 15 charging records, including their timestamps and battery fields. The comparison translated only the storage coordinates into the new CSV shape. The reference binaries remain with the original project archive.

The checked-in suite exercises slot counts and ordering, FIFO and unique slot consumption, aisle and unloading exclusivity, robot and charger booking, battery accounting, the pre-task recharge path, and the batch KPIs. Reproduce the checks with `python -m unittest discover -s tests -v`.

The original report measures I/O utilization over the interval from the first unload to the final unload completion. The original script divides busy time by makespan from time zero. The portfolio exports both under distinct names.
