"""FIFO robot dispatch with aisle, unloading and charging reservations."""

from dataclasses import dataclass
from pathlib import Path

from .storage_assignment import (
    AISLE_COUNT,
    AISLE_SPACING_M,
    distance_to_location,
    read_csv_rows,
)

ROBOT_COUNT = 5
CHARGING_STATIONS = 4
SPEED = 1.0
LIFT_TIME = 5.0
UNLOAD_TIME = 10.0
BATTERY_TRAVEL_COST = 0.5
BATTERY_LIFT_DROP_COST = 4.0
CHARGE_RATE_PER_10S = 2.0
CHARGE_RATE_PER_SEC = CHARGE_RATE_PER_10S / 10.0
BATTERY_RECHARGE_THRESHOLD = 20.0


@dataclass
class RobotState:
    robot_id: int
    available_time: float = 0.0
    battery: float = 100.0


def detect_order_id_column(fieldnames):
    lowered = {name.lower(): name for name in fieldnames}
    for key in ("pallet_id", "id_pallet", "item", "item_id", "sku"):
        if key in lowered:
            return lowered[key]
    if len(fieldnames) == 1:
        return fieldnames[0]
    raise ValueError(
        "Order file missing pallet/item column. Expected Pallet_ID/ID_Pallet/item/sku."
    )


def load_orders(path: Path):
    """Read requests in file order, including repeated pallet types."""
    rows = read_csv_rows(path)
    id_column = detect_order_id_column(rows[0].keys())
    return [row[id_column] for row in rows]


def group_locations(assignment):
    """Index the slot assignment by pallet type while preserving slot priority."""
    item_to_locations = {}
    for location, item_id in assignment.items():
        item_to_locations.setdefault(item_id, []).append(location)
    return item_to_locations


def travel_time(location):
    dist = distance_to_location(location)
    return 2 * dist / SPEED


def battery_cost(location):
    dist = distance_to_location(location)
    travel_cost = 2 * dist * BATTERY_TRAVEL_COST
    return travel_cost + BATTERY_LIFT_DROP_COST


def assign_location(order_id, item_to_locations, usage_state):
    locations = item_to_locations.get(order_id)
    if not locations:
        raise ValueError(f"Item id {order_id} not available in storage mapping.")
    index = usage_state.get(order_id, 0)
    if index >= len(locations):
        raise ValueError(f"Item id {order_id} requested more than stored.")
    usage_state[order_id] = index + 1
    return locations[index]


def compute_task_times(
    robot: RobotState, location, aisle_free_times, io_free_time, charge_stations
):
    """Predict task timing and any required charging for a candidate robot."""
    aisle, cell, _side = location
    cross_time = AISLE_SPACING_M * aisle / SPEED
    required_cost = battery_cost(location)
    precharge = None

    if robot.battery < required_cost:
        charge_plan = plan_charge(robot.available_time, robot.battery, charge_stations)
        available_time = charge_plan["end_time"]
        start_batt = 100.0
        precharge = charge_plan
    else:
        available_time = robot.available_time
        start_batt = robot.battery

    start_time = available_time

    # Delay departure only enough to enter the aisle after its reservation ends.
    earliest_start = aisle_free_times[aisle] - cross_time
    if earliest_start > start_time:
        start_time = earliest_start

    enter_time = start_time + cross_time
    time_in_aisle = 2 * (cell + 1) / SPEED + LIFT_TIME
    aisle_exit_time = enter_time + time_in_aisle

    arrival_io = start_time + travel_time(location) + LIFT_TIME
    io_time = max(arrival_io, io_free_time)
    end_time = io_time + UNLOAD_TIME

    return {
        "start_time": start_time,
        "io_time": io_time,
        "end_time": end_time,
        "aisle_exit_time": aisle_exit_time,
        "start_batt": start_batt,
        "required_cost": required_cost,
        "precharge": precharge,
    }


def pick_robot(robots, location, aisle_free_times, io_free_time, charge_stations):
    """Choose earliest completion, retaining the lowest robot ID on ties."""
    best = None
    for robot in robots:
        timing = compute_task_times(
            robot, location, aisle_free_times, io_free_time, charge_stations
        )
        if best is None or timing["end_time"] < best["timing"]["end_time"]:
            best = {"robot": robot, "timing": timing}
    return best


def _record_charge(
    charge_log, robot_id, station_id, start_time, start_batt, end_batt
):
    charge_log.append(
        {
            "Robot_ID": robot_id,
            "Charging_Station_ID": station_id,
            "Start_Charge_Time": start_time,
            "End_Charge_Time": start_time + (end_batt - start_batt) / CHARGE_RATE_PER_SEC,
            "Start_Batt": start_batt,
            "End_Batt": end_batt,
        }
    )


def plan_charge(available_time, battery, charge_stations):
    """Reserve the earliest feasible charging start, breaking ties by station ID."""
    if battery >= 100.0:
        return {
            "station_id": 0,
            "start_time": available_time,
            "end_time": available_time,
        }

    best_station = 0
    best_start = max(available_time, charge_stations[0])
    for idx in range(1, len(charge_stations)):
        start_time = max(available_time, charge_stations[idx])
        if start_time < best_start:
            best_start = start_time
            best_station = idx

    charge_time = (100.0 - battery) / CHARGE_RATE_PER_SEC
    return {
        "station_id": best_station,
        "start_time": best_start,
        "end_time": best_start + charge_time,
    }


def simulate_retrieval(orders, assignment):
    """Simulate one independent FIFO order list from a fully stocked warehouse."""
    item_to_locations = group_locations(assignment)
    robots = [RobotState(robot_id=i) for i in range(ROBOT_COUNT)]
    aisle_free_times = [0.0 for _ in range(AISLE_COUNT)]
    io_free_time = 0.0
    usage_state = {}
    charge_log = []
    charge_stations = [0.0 for _ in range(CHARGING_STATIONS)]

    records = []

    for order_id in orders:
        location = assign_location(order_id, item_to_locations, usage_state)
        choice = pick_robot(
            robots, location, aisle_free_times, io_free_time, charge_stations
        )
        robot = choice["robot"]
        timing = choice["timing"]

        if timing["precharge"] is not None:
            charge_plan = timing["precharge"]
            start_batt = robot.battery
            _record_charge(
                charge_log,
                robot.robot_id,
                charge_plan["station_id"],
                charge_plan["start_time"],
                start_batt,
                100.0,
            )
            charge_stations[charge_plan["station_id"]] = charge_plan["end_time"]
            robot.available_time = charge_plan["end_time"]
            robot.battery = 100.0

        start_batt = timing["start_batt"]
        end_batt = start_batt - timing["required_cost"]

        aisle, _cell, _side = location
        aisle_free_times[aisle] = max(aisle_free_times[aisle], timing["aisle_exit_time"])
        io_free_time = max(io_free_time, timing["end_time"])

        record = {
            "Pallet_ID": order_id,
            "Location": location,
            "Robot_ID": robot.robot_id,
            "Start_Time": timing["start_time"],
            "IO_Time": timing["io_time"],
            "End_Time": timing["end_time"],
            "Start_Batt": start_batt,
            "End_Batt": end_batt,
        }
        records.append(record)

        robot.available_time = timing["end_time"]
        robot.battery = end_batt
        if robot.battery < BATTERY_RECHARGE_THRESHOLD:
            charge_plan = plan_charge(
                robot.available_time, robot.battery, charge_stations
            )
            start_batt = robot.battery
            _record_charge(
                charge_log,
                robot.robot_id,
                charge_plan["station_id"],
                charge_plan["start_time"],
                start_batt,
                100.0,
            )
            charge_stations[charge_plan["station_id"]] = charge_plan["end_time"]
            robot.available_time = charge_plan["end_time"]
            robot.battery = 100.0

    return records, charge_log
