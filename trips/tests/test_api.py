from unittest.mock import patch

from django.core.cache import cache
from django.test import TestCase

from trips.models import Place, Station
from trips.services.errors import UpstreamError
from trips.services.names import town_key
from trips.services.routing import decode_polyline
from trips.services.stations import all_stations


def encode(points):
    out, last = "", [0, 0]
    for point in points:
        for axis in (0, 1):
            value = round(point[axis] * 1e5)
            delta, last[axis] = value - last[axis], value
            delta = ~(delta << 1) if delta < 0 else delta << 1
            while delta >= 32:
                out += chr((delta & 31 | 32) + 63)
                delta >>= 5
            out += chr(delta + 63)
    return out


# A straight 600-mile road going west along latitude 35.
ROAD = encode([(35, -90), (35, -95), (35, -100.6)])
OSRM_OK = (200, {"code": "Ok", "routes": [{"distance": 600 * 1609.344, "duration": 36000, "geometry": ROAD}]})


class ApiTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        Place.objects.create(key="startville", state="AR", latitude=35, longitude=-90)
        Place.objects.create(key="endtown", state="OK", latitude=35, longitude=-100.6)
        for opis_id, name, price, lat, lon in [
            (1, "Start Fuel", 3.5, 35.05, -90),
            (2, "Cheap Stop", 3.0, 35.05, -94),
            (3, "Far Away But Free", 0.1, 36, -94),  # about 69 miles off the road
        ]:
            Station.objects.create(opis_id=opis_id, name=name, address="I-40", city="X", state="AR",
                                   price=price, latitude=lat, longitude=lon)

    def setUp(self):
        cache.clear()
        all_stations.cache_clear()
        self.addCleanup(all_stations.cache_clear)
        routing = patch("trips.services.routing.get_json", return_value=OSRM_OK)
        geocoding = patch("trips.services.geocoding.get_json", return_value=(200, []))
        self.osrm, self.nominatim = routing.start(), geocoding.start()
        self.addCleanup(patch.stopall)

    trip = {"start": "Startville, AR", "finish": "Endtown, Oklahoma"}

    def test_plans_a_trip_with_one_external_call(self):
        response = self.client.post("/api/route/", self.trip, content_type="application/json")
        self.assertEqual(response.status_code, 200, response.content)
        data = response.json()
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Start Fuel", "Cheap Stop"])
        self.assertEqual(data["total_gallons"], 60)
        self.assertAlmostEqual(data["fuel_stops"][1]["miles_from_start"], 226, delta=2)
        self.assertAlmostEqual(data["total_fuel_cost"], 22.6 * 3.5 + 37.4 * 3.0, delta=1)
        self.assertEqual((self.osrm.call_count, self.nominatim.call_count), (1, 0))

    def test_map_reuses_the_cached_route(self):
        map_url = self.client.get("/api/route/", self.trip).json()["map_url"]
        response = self.client.get(map_url)
        self.assertContains(response, "Cheap Stop")
        self.assertEqual(self.osrm.call_count, 1)

    def test_full_starting_tank_costs_less(self):
        data = self.client.get("/api/route/", {**self.trip, "starting_fuel_gallons": 50}).json()
        self.assertEqual(data["total_gallons"], 10)
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Cheap Stop"])

    def test_bad_input_is_rejected(self):
        for params in ({}, {"start": "Startville, AR"}, {**self.trip, "starting_fuel_gallons": 51},
                       {**self.trip, "starting_fuel_gallons": "nan"}, {**self.trip, "finish": "Startville, AR"}):
            with self.subTest(params):
                self.assertEqual(self.client.get("/api/route/", params).status_code, 400)
        self.osrm.assert_not_called()

    def test_place_outside_the_usa(self):
        response = self.client.get("/api/route/", {**self.trip, "finish": "Toronto, Canada"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("Toronto", response.json()["error"])

        self.nominatim.return_value = (200, [{
            "display_name": "Toronto, Ontario, Canada", "lat": "43.7", "lon": "-79.4",
            "address": {"country_code": "ca"},
        }])
        response = self.client.get("/api/route/", {**self.trip, "finish": "Toronto, Canada"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("outside the USA", response.json()["error"])

    def test_street_address_uses_one_search(self):
        self.nominatim.return_value = (200, [{
            "display_name": "1 Main St, Endtown", "lat": "35", "lon": "-100.6", "address": {"country_code": "us"},
        }])
        for _ in range(2):  # the second request is answered from the cache
            response = self.client.get("/api/route/", {**self.trip, "finish": "1 Main St, Endtown"})
            self.assertEqual(response.json()["finish"]["name"], "1 Main St, Endtown")
        self.assertEqual(self.nominatim.call_count, 1)

    def test_looks_further_from_the_road_only_when_needed(self):
        Station.objects.filter(name="Cheap Stop").delete()
        Station.objects.filter(name="Far Away But Free").update(latitude=35.3, price=4)  # 21 miles off
        data = self.client.get("/api/route/", self.trip).json()
        self.assertEqual([s["name"] for s in data["fuel_stops"]], ["Start Fuel", "Far Away But Free"])

    def test_no_road(self):
        self.osrm.return_value = (400, {"code": "NoRoute"})
        self.assertEqual(self.client.get("/api/route/", self.trip).status_code, 422)

    def test_map_service_down(self):
        self.osrm.side_effect = UpstreamError("down")
        self.assertEqual(self.client.get("/api/route/", self.trip).status_code, 502)
        self.assertContains(self.client.get("/api/route/map/", self.trip), "down", status_code=502)


class HelperTests(TestCase):
    def test_town_spellings_match(self):
        self.assertEqual(town_key("St. Louis"), town_key("SAINT  LOUIS"))
        self.assertEqual(town_key("Cañon City"), town_key("Canon City"))
        self.assertEqual(town_key("S Coffeyville"), town_key("South Coffeyville"))

    def test_decodes_googles_documented_example(self):
        self.assertEqual(decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@"),
                         [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])
