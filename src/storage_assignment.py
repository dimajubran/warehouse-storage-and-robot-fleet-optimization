"""Demand-weighted greedy storage assignment for the course warehouse."""

import csv
from collections import Counter


AISLE_COUNT = 5
DEPTH_COUNT = 10
SIDE_COUNT = 2
AISLE_SPACING_M = 4
SLOT_CAPACITY = AISLE_COUNT * DEPTH_COUNT * SIDE_COUNT


def read_csv_rows(path):
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not rows:
        raise ValueError(f"No data rows found in {path}")
    return rows


def detect_id_column(fieldnames):
    if "Pallet_ID" in fieldnames:
        return "Pallet_ID"
    if "ID_Pallet" in fieldnames:
        return "ID_Pallet"
    raise ValueError("Identifier column not found. Expected 'Pallet_ID' or 'ID_Pallet'.")


def load_inventory(path):
    rows = read_csv_rows(path)
    id_col = detect_id_column(rows[0].keys())
    inventory = {}
    for row in rows:
        item_id = row[id_col]
        qty = int(row["Quantity"])
        inventory[item_id] = qty
    return id_col, inventory


def load_demand(path, id_col):
    rows = read_csv_rows(path)
    if id_col not in rows[0]:
        raise ValueError(f"Demand file missing id column {id_col}")
    demand = {}
    for row in rows:
        item_id = row[id_col]
        demand[item_id] = float(row["Demand_Probability"])
    return demand


def distance_to_location(location):
    """Return the one-way distance in meters from I/O to a slot."""
    aisle, depth, _side = location
    return AISLE_SPACING_M * aisle + depth + 1


def generate_locations():
    """Enumerate slots in round-trip distance order, breaking ties by coordinates."""
    locations = [
        (aisle, depth, side)
        for aisle in range(AISLE_COUNT)
        for depth in range(DEPTH_COUNT)
        for side in range(SIDE_COUNT)
    ]
    return sorted(locations, key=lambda location: (distance_to_location(location), location))


def build_assignment(inventory, demand, total_qty):
    """Allocate the closest remaining slots by descending demand × quantity."""
    for item_id in inventory:
        if item_id not in demand:
            raise ValueError(f"Missing demand probability for item {item_id}")
    item_scores = []
    for item_id, qty in inventory.items():
        score = demand[item_id] * qty
        item_scores.append((score, item_id))
    item_scores.sort(key=lambda x: (-x[0], x[1]))

    locations = generate_locations()
    if len(locations) < total_qty:
        raise ValueError(
            f"Not enough locations ({len(locations)}) for total quantity {total_qty}"
        )
    locations = locations[:total_qty]

    assignment = {}
    loc_idx = 0
    for _, item_id in item_scores:
        qty = inventory[item_id]
        for _ in range(qty):
            assignment[locations[loc_idx]] = item_id
            loc_idx += 1

    return assignment


def validate_assignment(assignment, inventory, total_qty):
    if len(assignment) != total_qty:
        raise ValueError(f"Assignment does not include {total_qty} locations")
    if not set(assignment).issubset(generate_locations()):
        raise ValueError("Assignment contains a location outside the warehouse")

    counts = Counter(assignment.values())
    for item_id, qty in inventory.items():
        if counts[item_id] != qty:
            raise ValueError(
                f"Quantity mismatch for {item_id}: expected {qty}, got {counts[item_id]}"
            )
    return counts
