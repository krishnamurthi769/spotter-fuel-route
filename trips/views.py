from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render
from django.urls import reverse
from django.views.decorators.http import require_GET
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from .services.errors import TripError
from .services.planner import describe, plan_trip

TANK_GALLONS = settings.FUEL_ROUTE["MAX_RANGE_MILES"] / settings.FUEL_ROUTE["MILES_PER_GALLON"]


class TripInput(serializers.Serializer):
    start = serializers.CharField(max_length=200)
    finish = serializers.CharField(max_length=200)
    starting_fuel_gallons = serializers.FloatField(min_value=0, max_value=TANK_GALLONS, default=0)

    def plan(self):
        data = self.validated_data
        return plan_trip(data["start"], data["finish"], data["starting_fuel_gallons"])


@api_view(["GET", "POST"])
def route(request):
    """Plan a trip: GET with ?start=&finish=, or POST the same fields as JSON."""
    form = TripInput(data=request.query_params if request.method == "GET" else request.data)
    form.is_valid(raise_exception=True)
    try:
        trip = form.plan()
    except TripError as error:
        return Response({"error": str(error)}, status=error.status)
    map_url = reverse("route-map") + "?" + urlencode(form.validated_data)
    return Response({
        **describe(trip),
        "map_url": request.build_absolute_uri(map_url),
        "route_polyline": trip.route.polyline,
    })


@require_GET
def route_map(request):
    """The same trip as an interactive map. The route is cached, so no new API call."""
    form = TripInput(data=request.GET)
    if not form.is_valid():
        return render(request, "trips/map.html", {"error": "Add ?start= and ?finish= to the address."}, status=400)
    try:
        trip = form.plan()
    except TripError as error:
        return render(request, "trips/map.html", {"error": str(error)}, status=error.status)
    summary = describe(trip)
    return render(request, "trips/map.html", {
        "trip": summary,
        "map_data": {**summary, "polyline": trip.route.polyline},
    })
