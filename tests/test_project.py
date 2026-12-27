"""Regression and resource-feasibility checks for the course scenarios."""

import unittest
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory

from src.retrieval import (
    BATTERY_RECHARGE_THRESHOLD,
    CHARGE_RATE_PER_SEC,
    LIFT_TIME,
    SPEED,
    UNLOAD_TIME,
    RobotState,
    battery_cost,
    compute_task_times,
    load_orders,
    simulate_retrieval,
    travel_time,
)
from src.run_project import run
from src.storage_assignment import (
    AISLE_SPACING_M,
    build_assignment,
    load_demand,
    load_inventory,
)

DATA = Path(__file__).resolve().parents[1] / "data"


class WarehouseProjectTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        id_column, cls.inventory = load_inventory(DATA / "storage_inventory.csv")
        demand = load_demand(DATA / "demand_probabilities.csv", id_column)
        cls.assignment = build_assignment(cls.inventory, demand, 100)

    def assert_no_overlaps(self, intervals):
        ordered = sorted(intervals)
        for (_, previous_end), (start, _) in zip(ordered, ordered[1:]):
            self.assertGreaterEqual(start, previous_end)

    def test_slotting_matches_inventory_and_distance_priority(self):
        self.assertEqual(len(self.assignment), 100)
        self.assertEqual(Counter(self.assignment.values()), self.inventory)
        locations = list(self.assignment)
        key = lambda loc: (AISLE_SPACING_M * loc[0] + loc[1] + 1, loc)
        self.assertEqual(locations, sorted(locations, key=key))
        self.assertEqual(list(dict.fromkeys(self.assignment.values())), sorted(self.inventory))

    def test_fifo_retrieval_charging_and_resource_constraints(self):
        for orders_file in sorted(DATA.glob("orders_*.csv")):
            with self.subTest(scenario=orders_file.stem):
                orders = load_orders(orders_file)
                retrieval, charging = simulate_retrieval(orders, self.assignment)
                self.assertEqual([row["Pallet_ID"] for row in retrieval], orders)
                self.assertEqual(len({row["Location"] for row in retrieval}), 40)

                io_intervals = []
                aisle_intervals = defaultdict(list)
                robot_intervals = defaultdict(list)
                charger_intervals = defaultdict(list)
                for row in retrieval:
                    loc = row["Location"]
                    aisle, depth, _ = loc
                    start, unload, end = (row[name] for name in ("Start_Time", "IO_Time", "End_Time"))
                    self.assertEqual(self.assignment[loc], row["Pallet_ID"])
                    self.assertGreaterEqual(unload, start + travel_time(loc) + LIFT_TIME)
                    self.assertEqual(end - unload, UNLOAD_TIME)
                    self.assertGreaterEqual(row["End_Batt"], 0)
                    self.assertAlmostEqual(row["Start_Batt"] - row["End_Batt"], battery_cost(loc))
                    enter = start + AISLE_SPACING_M * aisle / SPEED
                    leave = enter + 2 * (depth + 1) / SPEED + LIFT_TIME
                    aisle_intervals[aisle].append((enter, leave))
                    io_intervals.append((unload, end))
                    robot_intervals[row["Robot_ID"]].append((start, end))

                self.assertEqual(io_intervals, sorted(io_intervals))
                self.assert_no_overlaps(io_intervals)
                self.assertEqual(Counter(row["Robot_ID"] for row in charging), dict.fromkeys(range(5), 1))
                for row in charging:
                    start, end = row["Start_Charge_Time"], row["End_Charge_Time"]
                    self.assertLess(row["Start_Batt"], BATTERY_RECHARGE_THRESHOLD)
                    self.assertEqual(row["End_Batt"], 100)
                    self.assertAlmostEqual(
                        (end - start) * CHARGE_RATE_PER_SEC, row["End_Batt"] - row["Start_Batt"]
                    )
                    charger_intervals[row["Charging_Station_ID"]].append((start, end))
                    robot_intervals[row["Robot_ID"]].append((start, end))

                for resources in (aisle_intervals, robot_intervals, charger_intervals):
                    for intervals in resources.values():
                        self.assert_no_overlaps(intervals)

    def test_candidate_precharges_when_next_trip_is_unaffordable(self):
        robot = RobotState(0, available_time=5, battery=20)
        timing = compute_task_times(robot, (4, 9, 0), [0] * 5, 0, [100, 20, 50, 60])
        self.assertEqual(timing["precharge"], {"station_id": 1, "start_time": 20, "end_time": 420})
        self.assertEqual(timing["start_time"], 420)
        self.assertEqual(timing["start_batt"], 100)
        self.assertEqual(robot.battery, 20)

    def test_pipeline_reproduces_reported_kpis(self):
        with TemporaryDirectory() as temporary:
            results = Path(temporary)
            metrics = run(DATA, results)
            self.assertEqual([row["Makespan_s"] for row in metrics], [911, 867, 914])
            self.assertEqual([row["Charge_cycles"] for row in metrics], [5, 5, 5])
            self.assertEqual([row["Total_robot_charging_s"] for row in metrics], [2205, 2100, 2140])
            self.assertEqual(len(list(results.glob("*.csv"))), 8)


if __name__ == "__main__":
    unittest.main()
