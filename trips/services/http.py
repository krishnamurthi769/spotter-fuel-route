import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings

from .errors import UpstreamError


def get_json(url, params):
    """GET a URL and return (HTTP status, decoded JSON)."""
    request = Request(f"{url}?{urlencode(params)}", headers={"User-Agent": "fuel-route-api/1.0"})
    try:
        with urlopen(request, timeout=settings.FUEL_ROUTE["HTTP_TIMEOUT_SECONDS"]) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        # OSRM explains problems such as "NoRoute" in the body of a 400 response.
        try:
            return error.code, json.load(error)
        except ValueError:
            raise UpstreamError(f"The map service returned an error ({error.code}).") from error
    except (URLError, TimeoutError, ConnectionError, ValueError) as error:
        raise UpstreamError("The map service did not respond. Please try again.") from error
