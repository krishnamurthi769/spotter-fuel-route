import random

from django.test import SimpleTestCase

from trips.models import Station
from trips.services.errors import OutOfFuel
from trips.services.optimizer import plan_stops
from trips.services.stations import Candidate


def stations(*pairs):
    return [Candidate(Station(id=i, price=price), mile, 0) for i, (mile, price) in enumerate(pairs)]


def bill(plan):
    return sum(p.miles_of_fuel / 10 * p.candidate.price for p in plan)


def brute_force_bill(candidates, route_miles, tank, start_fuel):
    """Independent check: try every amount of fuel, in 10-mile steps, at every station."""
    best = {start_fuel: 0.0}
    for here, after in zip(candidates, [c.mile for c in candidates[1:]] + [route_miles]):
        filled = {}
        for fuel, cost in best.items():
            for level in range(fuel, tank + 1, 10):
                total = cost + (level - fuel) / 10 * here.price
                if total < filled.get(level, float("inf")):
                    filled[level] = total
        drive = after - here.mile
        best = {fuel - drive: cost for fuel, cost in filled.items() if fuel >= drive}
    return min(best.values(), default=None)


class OptimizerTests(SimpleTestCase):
    def test_buys_just_enough_to_reach_cheaper_fuel(self):
        plan = plan_stops(stations((0, 4.0), (200, 3.0)), 600, 500, 10)
        self.assertEqual([(p.candidate.mile, p.miles_of_fuel) for p in plan], [(0, 200), (200, 400)])

    def test_fills_up_when_later_fuel_is_dearer(self):
        plan = plan_stops(stations((0, 3.0), (400, 4.0)), 700, 500, 10)
        self.assertEqual([(p.candidate.mile, p.miles_of_fuel) for p in plan], [(0, 500), (400, 200)])

    def test_exactly_one_tank_needs_one_purchase(self):
        self.assertEqual(len(plan_stops(stations((0, 3.0)), 500, 500, 10)), 1)

    def test_starting_fuel_is_free_and_used_first(self):
        self.assertEqual(plan_stops(stations((0, 3.0)), 400, 500, 10, starting_fuel=500), [])

    def test_gap_longer_than_a_tank_is_an_error(self):
        with self.assertRaises(OutOfFuel):
            plan_stops(stations((0, 3.0)), 501, 500, 10)

    def test_skips_a_stop_that_saves_too_little(self):
        options = stations((0, 3.00), (100, 2.99))  # stopping saves 30 cents
        self.assertEqual(len(plan_stops(options, 400, 500, 10, min_saving=5)), 1)
        self.assertEqual(len(plan_stops(options, 400, 500, 10, min_saving=0)), 2)

    def test_matches_brute_force_and_never_runs_dry(self):
        rng = random.Random(7)
        solved = 0
        for _ in range(150):
            route = rng.randrange(300, 2000, 10)
            miles = [0] + sorted(rng.sample(range(10, route, 10), rng.randint(3, 14)))
            options = stations(*((m, round(rng.uniform(2.7, 4.5), 2)) for m in miles))
            start_fuel = rng.choice([0, 0, 120, 500])
            expected = brute_force_bill(options, route, 500, start_fuel)
            if expected is None:
                with self.assertRaises(OutOfFuel):
                    plan_stops(options, route, 500, 10, starting_fuel=start_fuel)
                continue
            solved += 1
            self.assertAlmostEqual(bill(plan_stops(options, route, 500, 10, starting_fuel=start_fuel)), expected, places=6)

            plan = plan_stops(options, route, 500, 10, starting_fuel=start_fuel, min_saving=5)
            fuel, mile = start_fuel, 0
            for purchase in plan:
                fuel -= purchase.candidate.mile - mile
                mile = purchase.candidate.mile
                self.assertGreaterEqual(fuel, -1e-6)
                fuel += purchase.miles_of_fuel
                self.assertLessEqual(fuel, 500 + 1e-6)
            self.assertGreaterEqual(fuel - (route - mile), -1e-6)
        self.assertGreater(solved, 50)
