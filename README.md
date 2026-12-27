# Warehouse Storage and Robot Fleet Optimization

A Facilities Design project from Tel Aviv University that connects warehouse slotting with robot dispatch. The first stage places six pallet types in 100 storage slots using demand and inventory data. The second dispatches five robots to retrieve 40 pallets in FIFO order while sharing aisles, an unloading point, and charging stations.

The three archived order sequences reproduced in **911, 867, and 914 seconds**. The model shows how slot location, order sequence, and resource availability shape completion time and robot workload.

## Warehouse and operating constraints

| Component | Model |
| --- | --- |
| Storage | Five aisles, ten depths per aisle, two rack sides, one pallet per slot. All 100 slots start occupied. |
| Travel | Four meters between aisle entrances, one-meter depth increments, a single I/O point at aisle 0, and 1 m/s robot speed. Rack side does not affect distance. |
| Fleet | Five identical robots, each starting free at the I/O point at time zero with a full battery. |
| Shared resources | One robot can occupy an aisle at a time. One robot can unload at the I/O point at a time. Forklift-style travel conflicts in the cross aisle are outside the model. |
| Handling | Five seconds to lift a pallet and ten seconds to unload. |
| Battery | 0.5 percentage points per meter traveled plus four points per lift and unload combined. Four chargers restore 0.2 points per second. |
| Orders | Three independent lists of 40 requests. Each run resets storage, robot states, and resource calendars. |

## Optimization methodology

### Stage 1 · Demand-weighted storage assignment

For pallet type $i$, let $p_i$ be its demand probability and $q_i$ its quantity. The assignment ranks types by $p_i q_i$, highest first. A slot at zero-indexed aisle $a$ and depth $d$ has a one-way distance of $4a+d+1$ meters. Its round-trip cost proxy is:

$$
c(a,d)=2(4a+d+1).
$$

The algorithm allocates the next $q_i$ closest free locations to each type. It breaks ties by pallet ID for types and by aisle, depth, and side for locations. Every slot receives one pallet and each type receives exactly its inventory quantity. The original report describes this as COI-inspired slotting. It uses a demand-times-quantity score in place of the conventional cube-per-order index.

| Pallet type | Quantity | Demand probability | Priority score | Mean round trip (m) |
| --- | ---: | ---: | ---: | ---: |
| P001 | 35 | 40% | 14.00 | 13.03 |
| P002 | 28 | 25% | 7.00 | 26.57 |
| P003 | 12 | 15% | 1.80 | 34.67 |
| P004 | 12 | 10% | 1.20 | 39.50 |
| P005 | 8 | 6% | 0.48 | 44.75 |
| P006 | 5 | 4% | 0.20 | 50.40 |

![Warehouse rack schematic with 100 slots colored by the demand probability of the assigned pallet type](visualizations/storage_heatmap.png)

### Stage 2 · FIFO retrieval with battery-aware dispatch

1. Read the next request and consume the closest remaining slot for that pallet type.
2. Predict completion for each robot using its availability, battery, and the current reservations for aisles, I/O, and charging stations.
3. If a robot cannot cover the full trip and handling energy, factor in a full recharge before departure. Delaying departure until the target aisle will be free at entry enforces aisle exclusivity.
4. Set unload start to the later of modeled I/O arrival and the previous unload completion. Task end is unload start plus ten seconds. Choose the robot with the earliest predicted end, breaking ties by robot ID.
5. Update the chosen robot and resource calendars. If its battery ends strictly below 20%, reserve a full recharge at the earliest feasible station, breaking ties by station ID.

FIFO governs request processing and unload order. Travel can overlap across aisles, so departure order can differ. The fleet objective is to minimize retrieval makespan, $C_{\max}=\max_j(\mathrm{EndTime}_j)$. Earliest completion is a greedy dispatch rule with no claim of global optimality. It uses a reservation calendar that appends work to each resource's existing timeline.

## Results

| KPI | Run 1 | Run 2 | Run 3 |
| --- | ---: | ---: | ---: |
| Retrieval tasks | 40 | 40 | 40 |
| **Makespan (s)** | **911** | **867** | **914** |
| Equivalent throughput (tasks/h) | 158.1 | 166.1 | 157.5 |
| Mean task duration (s) | 54.250 | 49.925 | 61.875 |
| Maximum task duration (s) | 174 | 85 | 447 |
| I/O utilization during unload window | 46.6% | 47.5% | 46.5% |
| I/O utilization from time zero | 43.9% | 46.1% | 43.8% |
| Minimum battery at task end | 5% | 12% | 1% |
| Charging cycles | 5 | 5 | 5 |
| Total robot charging time (robot-s) | 2,205 | 2,100 | 2,140 |

Unloading occupies 400 seconds in each run. The unload window runs from the first unload start through the last unload completion. Throughput scales the observed 40-task run to an hourly rate using its makespan. Charging time sums robot-level durations, so it includes overlapping cycles and charges continuing after the final unload.

Run 2 had the shortest makespan across the three order sequences under the same policy. The comparison measures differences between order inputs. A policy improvement would require testing a baseline on the same inputs.

![Bar charts comparing makespan, mean task duration, and unloading utilization across the three order sequences](visualizations/scenario_comparison.png)

In Run 3, the longest task lasted 447 seconds. Robot 0 departed at 301 s, reached the I/O point at 316 s under the travel model, began unloading at 738 s, and finished at 748 s. **Waiting at I/O accounted for 422 seconds** of that task. Its subsequent recharge continued past the final unload.

![Run 3 Gantt chart showing travel, I/O waits, unloading and charging for each robot](visualizations/robot_schedule.png)

The [Run 3 battery chart](visualizations/battery_cycles.png) shows recorded task-start and task-end battery levels and the modeled recharge intervals. The [scenario metrics CSV](results/scenario_metrics.csv) includes full-precision KPIs. The [technical notes](docs/model-and-validation.md) document the output fields, archive comparison, and assumptions.

## Run locally

Tested with Python 3.11.0 on macOS. The assignment and simulation use the Python standard library. Matplotlib renders the figures.

From the repository root, create a virtual environment, install dependencies, run the project, and run the tests.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m src.run_project
python -m unittest discover -s tests -v
```

Expected console summary:

```text
orders_1: 40 tasks, 911 s makespan, 5 charges
orders_2: 40 tasks, 867 s makespan, 5 charges
orders_3: 40 tasks, 914 s makespan, 5 charges
```

The default command refreshes the CSVs and PNGs in the repository. Use `--results-dir` and `--figures-dir` to write to other locations, `--data-dir` to select a compatible input folder, or `--skip-figures` to run the CSV pipeline without Matplotlib.

## Repository structure

```text
.
├── README.md
├── requirements.txt
├── .gitignore
├── data/                  # Inventory, demand probabilities and three FIFO order lists
├── docs/
│   └── model-and-validation.md
├── results/               # Slot map, per-run retrieval and charging logs, and KPIs
├── src/
│   ├── storage_assignment.py
│   ├── retrieval.py
│   ├── run_project.py
│   └── plot_results.py
├── tests/
│   └── test_project.py
└── visualizations/        # Slotting heatmap, scenario comparison, Gantt and battery chart
```

## Applications and skills

- **Warehouse and supply chain engineering.** Translate SKU demand, inventory, and travel distances into a slotting policy for a goods-to-person system.
- **Logistics and operations planning.** Use task, queue, and utilization data to examine shared-resource congestion and evaluate fleet or work-sequencing policies on matched workloads.
- **Production and material flow.** Model equipment availability, exclusive resources, handling time, and energy constraints when estimating material movement capacity.
- **Technical skills.** Operations research, greedy heuristics, resource-constrained scheduling, deterministic simulation, Python, CSV workflows, regression testing, KPI analysis, and Matplotlib.

The course report also explored a hypothetical mixed fleet where only heavy-duty robots can serve heavy pallets. Closer slots for heavy items and reservation of eligible robots were proposed as design responses. That extension is qualitative. The reproduced results use identical robots.

## Academic context and credits

**Facilities Design**, Industrial Engineering and Management, Tel Aviv University. Original academic project by **Dima Jubran and Saja Bakria**, January 2026. This portfolio edition documents and reproduces the team's assignment and dispatch logic in a standalone Python workflow.
