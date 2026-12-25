from django.urls import path

from .views import route, route_map

urlpatterns = [
    path("route/", route, name="route"),
    path("route/map/", route_map, name="route-map"),
]
