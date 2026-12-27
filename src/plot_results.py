"""Render portfolio figures from the input CSVs and reproduced event logs."""

from csv import DictReader

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import BoundaryNorm, ListedColormap
from matplotlib.patches import Patch

from .retrieval import BATTERY_RECHARGE_THRESHOLD, LIFT_TIME, ROBOT_COUNT, travel_time
from .storage_assignment import (
    AISLE_COUNT,
    DEPTH_COUNT,
    SIDE_COUNT,
    detect_id_column,
    load_demand,
    read_csv_rows,
)

INK = "#18263b"
MUTED = "#4c5e73"
GRID = "#dce5ec"
TRAVEL = "#285c85"
WAIT = "#e8aa51"
UNLOAD = "#138272"
CHARGE = "#8559a6"
SCENARIOS = ["#5183a7", "#118275", "#785a99"]


def style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "text.color": INK,
        "axes.labelcolor": MUTED,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.edgecolor": GRID,
        "xtick.color": MUTED,
        "ytick.color": MUTED,
        "grid.color": GRID,
        "axes.axisbelow": True,
        "figure.facecolor": "white",
        "savefig.dpi": 180,
    })


def save(fig, directory, filename):
    fig.savefig(directory / filename, bbox_inches="tight", pad_inches=0.21)
    plt.close(fig)


def plot_storage(data_dir, results_dir, figures_dir):
    rows = read_csv_rows(results_dir / "storage_assignment.csv")
    demand_path = data_dir / "demand_probabilities.csv"
    id_column = detect_id_column(read_csv_rows(demand_path)[0])
    demand = load_demand(demand_path, id_column)
    probabilities = sorted(set(demand.values()))
    steps = len(probabilities)
    palette = [plt.colormaps["GnBu"](0.15 + 0.75 * i / max(steps - 1, 1)) for i in range(steps)]
    cmap = ListedColormap(palette)
    norm = BoundaryNorm(range(steps + 1), steps)
    values = [[0] * DEPTH_COUNT for _ in range(AISLE_COUNT * SIDE_COUNT)]
    fig, ax = plt.subplots(figsize=(10, 5.5), layout="constrained")
    for row in rows:
        aisle, depth, side = (int(row[key]) for key in ("Aisle", "Depth", "Side"))
        y = aisle * SIDE_COUNT + side
        sku = row["Pallet_ID"]
        color_index = probabilities.index(demand[sku])
        values[y][depth] = color_index
        ax.text(depth, y, sku, ha="center", va="center", fontsize=8,
                color="white" if color_index >= steps * 0.66 else INK)
    image = ax.imshow(values, cmap=cmap, norm=norm, aspect="auto", interpolation="nearest")
    ax.set_xticks(range(DEPTH_COUNT), range(1, DEPTH_COUNT + 1))
    ax.set_xlabel("Depth from aisle entrance (m)")
    ax.xaxis.tick_top()
    ax.xaxis.set_label_position("top")
    ax.set_yticks(range(AISLE_COUNT * SIDE_COUNT), [
        f"Aisle {aisle} · side {side}"
        for aisle in range(AISLE_COUNT) for side in range(SIDE_COUNT)
    ])
    ax.set_xticks([depth - 0.5 for depth in range(1, DEPTH_COUNT)], minor=True)
    ax.set_yticks([row - 0.5 for row in range(1, AISLE_COUNT * SIDE_COUNT)], minor=True)
    ax.grid(which="minor", color="white", linewidth=0.8)
    ax.tick_params(which="both", length=0)
    for aisle in range(1, AISLE_COUNT):
        ax.axhline(aisle * SIDE_COUNT - 0.5, linewidth=2.7, color="white")
    bar = fig.colorbar(image, ax=ax, ticks=[i + 0.5 for i in range(len(probabilities))])
    bar.ax.set_yticklabels([f"{value:.0%}" for value in probabilities])
    bar.set_label("Demand probability by pallet type")
    fig.suptitle("Warehouse slotting by demand probability", x=0.01, ha="left",
                 fontsize=17, fontweight="bold")
    ax.set_title("Schematic rack faces · I/O at aisle 0 entrance · 100 occupied slots",
                 loc="left", fontsize=10, color=MUTED, pad=15)
    save(fig, figures_dir, "storage_heatmap.png")


def plot_schedule(retrieval, charging, makespan, scenario, figures_dir):
    fig, ax = plt.subplots(figsize=(10, 4.3), layout="constrained")
    for row in retrieval:
        robot = int(row["Robot_ID"])
        start, unload, end = (float(row[k]) for k in ("Start_Time", "IO_Time", "End_Time"))
        loc = tuple(int(row[key]) for key in ("Aisle", "Depth", "Side"))
        arrival = start + travel_time(loc) + LIFT_TIME
        for left, right, color in (
            (start, arrival, TRAVEL), (arrival, unload, WAIT), (unload, end, UNLOAD)
        ):
            if right > left:
                ax.barh(robot, right - left, left=left, color=color, height=0.64)
    for row in charging:
        start = float(row["Start_Charge_Time"])
        end = float(row["End_Charge_Time"])
        ax.barh(int(row["Robot_ID"]), end - start, left=start, color=CHARGE, height=0.64)
    ax.axvline(makespan, color=INK, linestyle="--", linewidth=1.2)
    ax.set_yticks(range(ROBOT_COUNT), [f"Robot {i}" for i in range(ROBOT_COUNT)])
    ax.invert_yaxis()
    ax.set_xlim(left=0)
    ax.set_xlabel("Simulation time (s)")
    ax.grid(axis="x")
    ax.legend(handles=[
        Patch(color=TRAVEL, label="Travel and lift"),
        Patch(color=WAIT, label="Wait for I/O"),
        Patch(color=UNLOAD, label="Unload"),
        Patch(color=CHARGE, label="Charge"),
    ], loc="upper center", bbox_to_anchor=(0.5, -0.22), frameon=False, ncol=4)
    ax.set_title(f"{scenario} · Robot task and charging schedule", loc="left", fontsize=16, pad=24)
    ax.text(0, 1.022, f"Dashed line marks final unload at {makespan:g} s",
            transform=ax.transAxes, color=MUTED)
    save(fig, figures_dir, "robot_schedule.png")


def plot_battery(retrieval, charging, makespan, scenario, figures_dir):
    fig, axes = plt.subplots(ROBOT_COUNT, 1, figsize=(10, 7.2), sharex=True,
                             sharey=True, layout="constrained")
    for robot, ax in enumerate(axes):
        ax.axhline(BATTERY_RECHARGE_THRESHOLD, color=MUTED, linewidth=0.9, linestyle=":")
        ax.axvline(makespan, color=INK, linewidth=1, linestyle="--")
        for row in retrieval:
            if int(row["Robot_ID"]) == robot:
                ax.scatter(float(row["Start_Time"]), float(row["Start_Batt"]),
                           color=TRAVEL, marker="o", s=12, zorder=3)
                ax.scatter(float(row["End_Time"]), float(row["End_Batt"]),
                           color=UNLOAD, marker="x", s=29, linewidths=1.15, zorder=3)
        for row in charging:
            if int(row["Robot_ID"]) == robot:
                ax.plot([float(row["Start_Charge_Time"]), float(row["End_Charge_Time"])],
                        [float(row["Start_Batt"]), float(row["End_Batt"])],
                        color=CHARGE, linewidth=2.2)
        ax.set_ylabel(f"Robot {robot}", rotation=0, ha="right", va="center")
        ax.set_yticks([20, 100])
        ax.set_ylim(-3, 109)
        ax.set_xlim(left=0)
        ax.grid(axis="x")
    axes[-1].set_xlabel("Simulation time (s)")
    fig.supylabel("Battery (%)", color=MUTED)
    fig.suptitle(f"{scenario} · Battery observations and full recharges",
                 x=0.01, ha="left", fontsize=16, fontweight="bold")
    axes[0].set_title("Blue dots = task start    Green crosses = task end    Purple lines = charging",
                      loc="left", fontsize=10, color=MUTED)
    save(fig, figures_dir, "battery_cycles.png")


def plot_comparison(metrics, figures_dir):
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), layout="constrained")
    chart_specs = [
        ("Makespan_s", "Makespan", "seconds", "{:.0f}"),
        ("Mean_task_duration_s", "Mean task duration", "seconds", "{:.3f}"),
        ("IO_utilization_window_pct", "Unloading utilization", "% of active window", "{:.1f}%"),
    ]
    colors = [SCENARIOS[i % len(SCENARIOS)] for i in range(len(metrics))]
    labels = [f"Run {row['Scenario'].removeprefix('orders_')}" for row in metrics]
    for ax, (key, title, unit, label_format) in zip(axes, chart_specs):
        values = [row[key] for row in metrics]
        bars = ax.bar(labels, values, color=colors, width=0.55)
        ax.bar_label(bars, labels=[label_format.format(value) for value in values], padding=4)
        upper = 100 if key.endswith("_pct") else max(values) * 1.21
        ax.set_ylim(0, upper)
        ax.set_title(title, loc="left")
        ax.set_ylabel(unit)
        ax.grid(axis="y")
    fig.suptitle("Retrieval performance across order sequences",
                 x=0.01, ha="left", fontsize=17, fontweight="bold")
    save(fig, figures_dir, "scenario_comparison.png")


def generate_figures(data_dir, results_dir, figures_dir, metrics):
    """Plot the slotting policy, compare scenarios and detail the longest run."""
    style()
    figures_dir.mkdir(parents=True, exist_ok=True)
    plot_storage(data_dir, results_dir, figures_dir)
    plot_comparison(metrics, figures_dir)
    longest = max(metrics, key=lambda row: row["Makespan_s"])
    name = longest["Scenario"]
    label = f"Run {name.removeprefix('orders_')}"
    retrieval = read_csv_rows(results_dir / f"{name}_retrieval.csv")
    charge_file = results_dir / f"{name}_charging.csv"
    # The CSV parser used for inputs rejects empty files, while a charge log can be empty.
    with charge_file.open(encoding="utf-8") as file:
        charging = list(DictReader(file))
    plot_schedule(retrieval, charging, longest["Makespan_s"], label, figures_dir)
    plot_battery(retrieval, charging, longest["Makespan_s"], label, figures_dir)
