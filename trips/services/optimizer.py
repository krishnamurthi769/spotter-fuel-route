"""Decide where to buy fuel, and how much. Fuel is measured in miles of driving.

At each station:
  1. If a station at the same price or cheaper (or the finish) is within one tank,
     buy just enough to reach it.
  2. Otherwise this is the cheapest fuel around: fill the tank, then drive to the
     cheapest station within range.

That gives the lowest possible fuel bill, but it may add stops that save only a few
cents, so `plan_stops` then drops every stop that saves less than `min_saving`.
"""

from dataclasses import dataclass

from .errors import OutOfFuel
from .stations import Candidate


@dataclass(frozen=True)
class Purchase:
    candidate: Candidate
    miles_of_fuel: float


def plan_stops(candidates, route_miles, max_range, mpg, starting_fuel=0.0, min_saving=0.0):
    """Return the list of purchases. The first candidate must be at mile 0."""
    start = candidates[0]

    def cost(purchases):
        return sum(p.miles_of_fuel / mpg * p.candidate.price for p in purchases)

    plan = cheapest_plan(candidates, route_miles, max_range, starting_fuel)
    while True:
        # Try leaving out each stop in turn; drop the one that matters least.
        shorter_plans = []
        for skipped in plan:
            if skipped.candidate is start:
                continue
            kept = [p.candidate for p in plan if p.candidate not in (start, skipped.candidate)]
            try:
                shorter_plans.append(cheapest_plan([start, *kept], route_miles, max_range, starting_fuel))
            except OutOfFuel:
                pass  # this stop is needed to get there
        best = min(shorter_plans, key=cost, default=None)
        if best is None or cost(best) - cost(plan) >= min_saving:
            return plan
        plan = best


def cheapest_plan(candidates, route_miles, max_range, starting_fuel=0.0):
    purchases = []
    index, fuel = 0, starting_fuel
    while True:
        here = candidates[index]
        in_range = []
        for i in range(index + 1, len(candidates)):
            if candidates[i].mile - here.mile > max_range:
                break
            in_range.append(i)
        target = next((i for i in in_range if candidates[i].price <= here.price), None)
        to_finish = route_miles - here.mile

        if target is None and to_finish <= max_range:
            if to_finish > fuel:
                purchases.append(Purchase(here, to_finish - fuel))
            return purchases
        if target is not None:
            needed = candidates[target].mile - here.mile
        elif in_range:
            target = min(in_range, key=lambda i: candidates[i].price)
            needed = max_range
        else:
            raise OutOfFuel(
                f"No fuel station was found within {max_range:g} miles after mile {here.mile:.0f} of this route."
            )
        if needed > fuel:
            purchases.append(Purchase(here, needed - fuel))
            fuel = needed
        fuel -= candidates[target].mile - here.mile
        index = target
