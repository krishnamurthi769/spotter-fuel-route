class TripError(Exception):
    """A problem we can explain to the caller. `status` is the HTTP status to use."""

    status = 400


class LocationNotFound(TripError):
    status = 400


class NoRoute(TripError):
    status = 422


class OutOfFuel(TripError):
    status = 422


class UpstreamError(TripError):
    status = 502
