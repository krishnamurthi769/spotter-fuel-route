from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from trips.models import Station

EARTH_RADIUS_MILES = 3958.8
START_RADII_MILES = (10, 25, 50, 100)


@dataclass(frozen=True)
class Candidate:
    """A station we could stop at, and how far along the route it is."""

    station: Station
    mile: float
    miles_from_route: float

    @property
    def price(self):
        return self.station.price


@lru_cache(maxsize=1)
def all_stations():
    """Read the stations once and keep them in memory. Restart after reloading data."""
    stations = list(Station.objects.all())
    return stations, np.array([(s.latitude, s.longitude) for s in stations]).reshape(-1, 2)


def miles_between(a, b):
    """Great-circle distance between arrays of (lat, lon) in degrees."""
    a, b = np.radians(a), np.radians(b)
    half = np.sin((b - a) / 2) ** 2
    h = half[..., 0] + np.cos(a[..., 0]) * np.cos(b[..., 0]) * half[..., 1]
    return 2 * EARTH_RADIUS_MILES * np.arcsin(np.sqrt(h))


def unit_vectors(points):
    """Turn (lat, lon) into points on a unit sphere, where a dot product gives distance."""
    lat, lon = np.radians(points).T
    return np.column_stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def stations_along(points, route_miles, corridor_miles):
    """Find every station within `corridor_miles` of the route, in driving order."""
    stations, coords = all_stations()
    if not stations:
        return []

    # Put one sample point on every mile of road.
    points = np.array(points)
    travelled = np.concatenate([[0], np.cumsum(miles_between(points[:-1], points[1:]))])
    travelled *= route_miles / travelled[-1]  # match the distance OSRM reports
    miles = np.linspace(0, route_miles, int(route_miles) + 2)
    samples = np.column_stack([np.interp(miles, travelled, points[:, i]) for i in (0, 1)])

    # Ignore stations outside the route's bounding box, then measure the rest.
    margin = np.array([corridor_miles / 69, corridor_miles / 69 / np.cos(np.radians(points[:, 0]).max())])
    low, high = points.min(axis=0) - margin, points.max(axis=0) + margin
    nearby = np.flatnonzero(((coords >= low) & (coords <= high)).all(axis=1))

    found = []
    road = unit_vectors(samples).T
    for chunk in np.array_split(nearby, len(nearby) // 500 + 1):  # keeps memory use low
        closeness = unit_vectors(coords[chunk]) @ road
        closest = closeness.argmax(axis=1)
        distances = EARTH_RADIUS_MILES * np.arccos(np.minimum(closeness.max(axis=1), 1))
        for station_index, sample, distance in zip(chunk, closest, distances):
            if distance <= corridor_miles:
                found.append(Candidate(stations[station_index], float(miles[sample]), float(distance)))
    return sorted(found, key=lambda c: (c.mile, c.price))


def station_at_start(location):
    """The cheapest station near the starting point, looking further out if needed."""
    stations, coords = all_stations()
    distances = miles_between(coords, np.array([location.latitude, location.longitude]))
    for radius in START_RADII_MILES:
        near = np.flatnonzero(distances <= radius)
        if len(near):
            best = min(near, key=lambda i: (stations[i].price, distances[i]))
            return Candidate(stations[best], 0.0, float(distances[best]))
    return None
