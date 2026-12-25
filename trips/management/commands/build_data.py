"""One-time preparation: clean the price list and give every station coordinates.

The output is committed, so this only needs running again if the prices change.
Needs US.txt from https://download.geonames.org/export/dump/US.zip (CC-BY 4.0).
"""

import csv
import gzip
from math import cos, hypot, radians

from django.conf import settings
from django.core.management.base import BaseCommand

from trips.services.names import STATE_CODES, town_key

DATA = settings.BASE_DIR / "data"
GONE = {"PPLH", "PPLQ", "PPLW"}  # historical, abandoned and destroyed places
TOO_FAR_APART_MILES = 15
STATION_FIELDS = ["opis_id", "name", "address", "city", "state", "price", "latitude", "longitude"]

# Towns the price list spells differently from GeoNames.
ALIASES = {
    ("puebloofacoma", "NM"): "acomapueblo",
    ("hotspringsnationalpark", "AR"): "hotsprings",
    ("dundee", "IL"): "eastdundee",
    ("eastlyme", "CT"): "niantic",
    ("derby", "VT"): "derbycenter",
}


class Command(BaseCommand):
    help = "Build data/places.csv.gz and data/stations.csv from the raw files."

    def add_arguments(self, parser):
        parser.add_argument("geonames_file", help="path to GeoNames US.txt")

    def handle(self, *args, **options):
        places, ambiguous = self.read_places(options["geonames_file"])
        with gzip.open(DATA / "places.csv.gz", "wt", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["key", "state", "latitude", "longitude"])
            for (key, state), (_, lat, lon) in sorted(places.items()):
                writer.writerow([key, state, round(lat, 4), round(lon, 4)])

        stations = self.read_stations()
        located, skipped = [], []
        for station in stations:
            place = (town_key(station["city"]), station["state"])
            place = (ALIASES.get(place, place[0]), place[1])
            if place in places and place not in ambiguous:
                _, lat, lon = places[place]
                located.append({**station, "latitude": round(lat, 4), "longitude": round(lon, 4)})
            else:
                skipped.append(station)
        with open(DATA / "stations.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, STATION_FIELDS)
            writer.writeheader()
            writer.writerows(located)

        self.stdout.write(f"{len(places)} places, {len(located)} of {len(stations)} US stations located")
        for s in skipped:
            self.stdout.write(f"  skipped: {s['name']}, {s['city']}, {s['state']}")

    def read_places(self, path):
        """Return {(town key, state): (population, lat, lon)} and the unclear names.

        When a state has several towns of the same name, the largest one wins. If
        none has a population and they are far apart, we cannot tell which is meant.
        """
        found, alternates = {}, {}
        with open(path, encoding="utf-8") as f:
            for line in f:
                col = line.split("\t")
                if col[6] != "P" or col[7] in GONE or col[10] not in STATE_CODES:
                    continue
                state, entry = col[10], (int(col[14]), float(col[4]), float(col[5]))
                found.setdefault((town_key(col[1]), state), []).append(entry)
                if entry[0] >= 1000:
                    for name in col[3].split(","):
                        key = (town_key(name), state)
                        if name.isascii() and key[0]:
                            alternates[key] = max(alternates.get(key, entry), entry)

        places = {key: max(entries) for key, entries in found.items() if key[0]}
        ambiguous = {
            key for key, entries in found.items()
            if key[0] and places[key][0] == 0
            and any(rough_miles(places[key], e) > TOO_FAR_APART_MILES for e in entries)
        }
        for key, entry in alternates.items():
            places.setdefault(key, entry)
        # GeoNames calls it "New York City"; people type "New York, NY".
        places["newyork", "NY"] = places["newyorkcity", "NY"]
        return places, ambiguous

    def read_stations(self):
        """Keep US rows only, and the lowest price for each station ID."""
        best = {}
        with open(DATA / "fuel-prices-for-be-assessment.csv", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                row = {key: " ".join(value.split()) for key, value in row.items()}
                if row["State"] not in STATE_CODES:
                    continue
                station = {
                    "opis_id": int(row["OPIS Truckstop ID"]), "name": row["Truckstop Name"],
                    "address": row["Address"], "city": row["City"], "state": row["State"],
                    "price": round(float(row["Retail Price"]), 4),
                }
                current = best.get(station["opis_id"])
                if current is None or station["price"] < current["price"]:
                    best[station["opis_id"]] = station
        return [best[key] for key in sorted(best)]


def rough_miles(a, b):
    return hypot(a[1] - b[1], (a[2] - b[2]) * cos(radians(a[1]))) * 69
