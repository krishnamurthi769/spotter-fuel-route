# Fuel Route API

Give it a start and a finish in the USA. It returns the driving route on a map, the
cheapest places to buy fuel along the way, and the total fuel cost.

Built with Django 6.1 and Django REST Framework. It needs no API keys.

## Run it

Needs Python 3.12 or newer. In PowerShell:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python manage.py migrate
.venv\Scripts\python manage.py load_data
.venv\Scripts\python manage.py runserver
```

On macOS or Linux, use `python3 -m venv .venv` and `.venv/bin/python`.

Run the tests, which make no network calls, with `.venv\Scripts\python manage.py test`.

## Use it

`POST /api/route/` with JSON, or `GET /api/route/` with the same fields in the query string.
There is a ready-made collection in `postman_collection.json`.

```json
{"start": "Chicago, IL", "finish": "Dallas, TX"}
```

| Field | Meaning |
|---|---|
| `start`, `finish` | `City, State`, a street address or a ZIP code |
| `starting_fuel_gallons` | Optional, 0 to 50. Fuel already in the tank. Default 0 |

Shortened response:

```json
{
  "distance_miles": 966.9,
  "fuel_stops": [
    {
      "stop": 3, "name": "HUCKS FOOD & FUEL #379", "address": "I-57, EXIT 53",
      "city": "Marion", "state": "IL", "miles_from_start": 316.0,
      "price_per_gallon": 2.929, "gallons": 48.7, "cost": 142.64
    }
  ],
  "total_gallons": 96.69,
  "total_fuel_cost": 286.7,
  "map_url": "http://127.0.0.1:8000/api/route/map/?start=...",
  "route_polyline": "..."
}
```

Open `map_url` in a browser to see the interactive map. `route_polyline` is the full route
in Google's encoded polyline format, for use in another map.

Errors look like `{"error": "..."}`, or list the invalid fields: 400 for bad input or a place
outside the USA, 422 when the trip cannot be driven, 502 when a map service is down.

## How it works

1. **Find the places.** `City, State` is looked up in a local table, with no web call. Other
   addresses use one call to Nominatim (OpenStreetMap) each.
2. **Get the route.** One call to OSRM, a free routing service. The result is cached for a day,
   so opening the map does not call it again.
3. **Find stations near the road.** NumPy measures every station against a point on each mile of
   the route and keeps those within 10 miles.
4. **Choose the stops.** At each station: if cheaper fuel is within one tank, buy just enough to
   reach it. Otherwise fill up and go to the cheapest station in range. This gives the lowest fuel
   bill, and the tests confirm that against a brute-force solver. Then any stop that saves less
   than $5 is removed.

| Request | External calls | Typical time |
|---|---|---|
| New trip, city names | 1 | 1.5 to 4.5 s, almost all of it OSRM's public server |
| New trip, two street addresses | 3 | a little longer |
| Repeated trip, or its map | 0 | 0.1 to 0.2 s |

## Decisions and assumptions

- **Every mile is paid for.** The tank starts empty and is filled at the cheapest station near
  the start (within 10 miles, or further if there is none). Send `"starting_fuel_gallons": 50` for
  a truck that leaves with a full tank; that fuel is then not in the total.
- **Repeated stations.** When a station is listed at several prices, the lowest one is used.
- **Canadian stations** are left out, because trips are within the USA.
- **Station locations are the centre of the station's town**, because the file has no coordinates.
  They come from GeoNames. 6,587 of 6,626 US stations (99.4%) were located. The other 39 have
  a missing or unclear town name and are left out rather than guessed.

## Limitations

- A station can be a few miles from its position on the map, and the fuel used to
  leave the road and come back is not counted.
- The price list has only 7 stations in California, all in the south-east. Trips such as
  San Diego to Portland have a gap of more than 500 miles and return a clear 422 error.
- Some US trips, such as Detroit to Buffalo, are fastest through Canada, and OSRM takes that road.
- OSRM's public server is meant for light use. For production, host OSRM and change `OSRM_URL`
  in `config/settings.py`, and use a shared cache such as Redis.

## Code map

| File | Job |
|---|---|
| `trips/views.py` | The two endpoints |
| `trips/services/planner.py` | Runs the steps in order; start reading here |
| `trips/services/geocoding.py` | Place names to coordinates |
| `trips/services/routing.py` | The OSRM call |
| `trips/services/stations.py` | Stations near the route |
| `trips/services/optimizer.py` | Where to stop and how much to buy |
| `trips/management/commands/build_data.py` | Cleans the price list and locates stations (already run) |

Place data © [GeoNames](https://www.geonames.org/), CC BY 4.0. Map and route data ©
[OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
