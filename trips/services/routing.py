from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from .errors import NoRoute, UpstreamError
from .http import get_json

METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class Route:
    miles: float
    hours: float
    polyline: str  # Google encoded polyline, precision 5


def get_route(start, finish):
    """Fetch the driving route. This is the only routing call a request makes."""
    points = f"{start.longitude:.5f},{start.latitude:.5f};{finish.longitude:.5f},{finish.latitude:.5f}"
    route = cache.get("route:" + points)
    if route:
        return route
    status, data = get_json(
        f"{settings.FUEL_ROUTE['OSRM_URL']}/route/v1/driving/{points}",
        {"overview": "full", "geometries": "polyline"},
    )
    if data.get("code") in ("NoRoute", "NoSegment"):
        raise NoRoute("There is no driving route between these two places.")
    if status != 200 or data.get("code") != "Ok":
        raise UpstreamError("The routing service could not calculate this route.")
    best = data["routes"][0]
    route = Route(best["distance"] / METERS_PER_MILE, best["duration"] / 3600, best["geometry"])
    cache.set("route:" + points, route, settings.FUEL_ROUTE["CACHE_SECONDS"])
    return route


def decode_polyline(text):
    """Decode Google's polyline format into a list of (latitude, longitude)."""
    points, values = [], [0, 0]
    index = axis = 0
    while index < len(text):
        shift = result = 0
        while True:
            chunk = ord(text[index]) - 63
            index += 1
            result |= (chunk & 0x1F) << shift
            shift += 5
            if chunk < 0x20:
                break
        values[axis] += ~(result >> 1) if result & 1 else result >> 1
        if axis == 1:
            points.append((values[0] / 1e5, values[1] / 1e5))
        axis = 1 - axis
    return points
