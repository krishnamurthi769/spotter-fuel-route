import re
from dataclasses import dataclass

from django.conf import settings
from django.core.cache import cache

from trips.models import Place

from .errors import LocationNotFound, UpstreamError
from .http import get_json
from .names import STATE_CODES, STATES, town_key


@dataclass(frozen=True)
class Location:
    name: str
    latitude: float
    longitude: float


def find_location(text):
    """Turn user input into coordinates.

    "City, State" is answered from our own table, with no web call. Anything else
    (street addresses, ZIP codes) needs one call to Nominatim.
    """
    return find_town(text) or search_nominatim(text)


def find_town(text):
    text = re.sub(r",?\s*(usa|us|united states)\.?$", "", text.strip(), flags=re.IGNORECASE)
    town, comma, state = text.rpartition(",")
    if not comma:
        return None
    state = STATES.get(state.strip().lower(), state.strip().upper())
    if state not in STATE_CODES:
        return None
    place = Place.objects.filter(key=town_key(town), state=state).first()
    if place is None:
        return None
    return Location(f"{town.strip()}, {state}", place.latitude, place.longitude)


def search_nominatim(text):
    """Search worldwide, then reject results outside the US.

    Limiting the search itself to the US would turn "Toronto, Canada" into
    Toronto, South Dakota. A bare ZIP code is the exception: it is clearly American.
    """
    cache_key = "geocode:" + text.strip().lower().encode().hex()[:200]
    location = cache.get(cache_key)
    if location:
        return location
    status, results = get_json(
        settings.FUEL_ROUTE["NOMINATIM_URL"] + "/search",
        {
            "q": text, "format": "jsonv2", "limit": 1, "addressdetails": 1, "accept-language": "en",
            **({"countrycodes": "us"} if re.fullmatch(r"\s*\d{5}(-\d{4})?\s*", text) else {}),
        },
    )
    if status != 200:
        raise UpstreamError(f"The address search service returned an error ({status}).")
    if not results:
        raise LocationNotFound(f'Could not find "{text}". Try "City, ST".')
    best = results[0]
    if best["address"].get("country_code") != "us":
        raise LocationNotFound(f'"{text}" was found outside the USA ({best["display_name"]}). Try "City, ST".')
    location = Location(best["display_name"], float(best["lat"]), float(best["lon"]))
    cache.set(cache_key, location, settings.FUEL_ROUTE["CACHE_SECONDS"])
    return location
