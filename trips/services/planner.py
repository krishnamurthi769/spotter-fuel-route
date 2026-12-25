from dataclasses import dataclass

from django.conf import settings

from .errors import OutOfFuel, TripError
from .geocoding import Location, find_location
from .optimizer import Purchase, plan_stops
from .routing import Route, decode_polyline, get_route
from .stations import station_at_start, stations_along


@dataclass(frozen=True)
class Trip:
    start: Location
    finish: Location
    route: Route
    purchases: list[Purchase]


def plan_trip(start_text, finish_text, starting_fuel_gallons=0.0):
    """Places -> road route -> stations near the road -> cheapest set of stops."""
    config = settings.FUEL_ROUTE
    start, finish = find_location(start_text), find_location(finish_text)
    if (start.latitude, start.longitude) == (finish.latitude, finish.longitude):
        raise TripError("Start and finish are the same place.")

    route = get_route(start, finish)
    first = station_at_start(start)
    if first is None:
        raise OutOfFuel("No fuel station was found within 100 miles of the start.")
    points = decode_polyline(route.polyline)
    problem = None
    for corridor_miles in config["CORRIDOR_MILES"]:
        along = stations_along(points, route.miles, corridor_miles)
        candidates = [first] + [c for c in along if c.station != first.station]
        try:
            purchases = plan_stops(
                candidates, route.miles, config["MAX_RANGE_MILES"], config["MILES_PER_GALLON"],
                starting_fuel=starting_fuel_gallons * config["MILES_PER_GALLON"],
                min_saving=config["MIN_SAVING_PER_STOP"],
            )
        except OutOfFuel as error:
            problem = error
        else:
            return Trip(start, finish, route, purchases)
    raise problem


def describe(trip):
    """Turn a trip into plain data for the JSON response and the map page."""
    mpg = settings.FUEL_ROUTE["MILES_PER_GALLON"]
    stops = []
    for number, purchase in enumerate(trip.purchases, start=1):
        station = purchase.candidate.station
        gallons = purchase.miles_of_fuel / mpg
        stops.append({
            "stop": number,
            "name": station.name,
            "address": station.address,
            "city": station.city,
            "state": station.state,
            "latitude": station.latitude,
            "longitude": station.longitude,
            "miles_from_start": round(purchase.candidate.mile, 1),
            "miles_from_route": round(purchase.candidate.miles_from_route, 1),
            "price_per_gallon": round(station.price, 3),
            "gallons": round(gallons, 2),
            "cost": round(gallons * station.price, 2),
        })
    return {
        "start": vars(trip.start),
        "finish": vars(trip.finish),
        "distance_miles": round(trip.route.miles, 1),
        "driving_hours": round(trip.route.hours, 1),
        "fuel_stops": stops,
        "total_gallons": round(sum(p.miles_of_fuel for p in trip.purchases) / mpg, 2),
        "total_fuel_cost": round(sum(s["cost"] for s in stops), 2),
        "currency": "USD",
    }
