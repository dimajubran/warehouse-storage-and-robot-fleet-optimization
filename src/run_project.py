"""Generate the slot assignment, run all order lists and export their results."""

import argparse
import csv
from pathlib import Path
from statistics import mean

from .retrieval import UNLOAD_TIME, load_orders, simulate_retrieval
from .storage_assignment import (
    SLOT_CAPACITY,
    build_assignment,
    distance_to_location,
    load_demand,
    load_inventory,
    validate_assignment,
)

ROOT = Path(__file__).resolve().parents[1]


def write_csv(path, rows, columns=None):
    """Write records in their original sequence, including headers for empty logs."""
    if columns is None:
        columns = list(rows[0])
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def summarize(scenario, retrieval, charging):
    """Calculate retrieval and charging KPIs from the two event logs."""
    makespan = retrieval[-1]["End_Time"]
    io_window = makespan - retrieval[0]["IO_Time"]
    io_busy = len(retrieval) * UNLOAD_TIME
    durations = [row["End_Time"] - row["Start_Time"] for row in retrieval]
    return {
        "Scenario": scenario,
        "Tasks": len(retrieval),
        "Makespan_s": makespan,
        "Throughput_tasks_per_hour": round(len(retrieval) * 3600 / makespan, 4),
        "Mean_task_duration_s": round(mean(durations), 4),
        "Max_task_duration_s": max(durations),
        "Mean_start_battery_pct": round(mean(row["Start_Batt"] for row in retrieval), 4),
        "Min_end_battery_pct": min(row["End_Batt"] for row in retrieval),
        "IO_window_s": io_window,
        "IO_busy_s": io_busy,
        "IO_idle_in_window_s": io_window - io_busy,
        "IO_utilization_window_pct": round(100 * io_busy / io_window, 4),
        "IO_utilization_makespan_pct": round(100 * io_busy / makespan, 4),
        "Charge_cycles": len(charging),
        "Total_robot_charging_s": sum(
            row["End_Charge_Time"] - row["Start_Charge_Time"] for row in charging
        ),
        "Mean_charge_start_battery_pct": (
            round(mean(row["Start_Batt"] for row in charging), 4) if charging else ""
        ),
    }


def run(data_dir, results_dir):
    """Rebuild the storage plan and export the logs for each order file."""
    id_column, inventory = load_inventory(data_dir / "storage_inventory.csv")
    demand = load_demand(data_dir / "demand_probabilities.csv", id_column)
    total_quantity = sum(inventory.values())
    if total_quantity != SLOT_CAPACITY:
        raise ValueError(f"Expected {SLOT_CAPACITY} stored pallets, got {total_quantity}")

    order_files = sorted(data_dir.glob("orders_*.csv"))
    if not order_files:
        raise ValueError(f"No orders_*.csv files found in {data_dir}")

    assignment = build_assignment(inventory, demand, total_quantity)
    validate_assignment(assignment, inventory, total_quantity)
    results_dir.mkdir(parents=True, exist_ok=True)
    write_csv(results_dir / "storage_assignment.csv", [
        {
            "Aisle": aisle,
            "Depth": depth,
            "Side": side,
            "Pallet_ID": sku,
            "Round_trip_m": 2 * distance_to_location((aisle, depth, side)),
        }
        for (aisle, depth, side), sku in assignment.items()
    ])

    metrics = []
    for order_file in order_files:
        scenario = order_file.stem
        retrieval, charging = simulate_retrieval(load_orders(order_file), assignment)
        flat_retrieval = []
        for record in retrieval:
            row = record.copy()
            aisle, depth, side = row.pop("Location")
            flat_retrieval.append({**row, "Aisle": aisle, "Depth": depth, "Side": side})
        write_csv(results_dir / f"{scenario}_retrieval.csv", flat_retrieval)
        write_csv(results_dir / f"{scenario}_charging.csv", charging, columns=(
            "Robot_ID",
            "Charging_Station_ID",
            "Start_Charge_Time",
            "End_Charge_Time",
            "Start_Batt",
            "End_Batt",
        ))
        metrics.append(summarize(scenario, retrieval, charging))
    write_csv(results_dir / "scenario_metrics.csv", metrics)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data")
    parser.add_argument("--results-dir", type=Path, default=ROOT / "results")
    parser.add_argument("--figures-dir", type=Path, default=ROOT / "visualizations")
    parser.add_argument("--skip-figures", action="store_true")
    args = parser.parse_args()
    metrics = run(args.data_dir, args.results_dir)
    for row in metrics:
        print(f"{row['Scenario']}: {row['Tasks']} tasks, "
              f"{row['Makespan_s']:g} s makespan, {row['Charge_cycles']} charges")
    if not args.skip_figures:
        from .plot_results import generate_figures

        generate_figures(args.data_dir, args.results_dir, args.figures_dir, metrics)


if __name__ == "__main__":
    main()
