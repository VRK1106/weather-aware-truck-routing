import logging
import time

from rest_framework import status
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle

from . import geocoding
from .planner import TripRequest, build_plan
from .routing import RoutingError
from .serializers import PlanRequestSerializer
from .weather import WeatherError

log = logging.getLogger(__name__)


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["GET"])
def geocode(request):
    query = request.query_params.get("q", "").strip()
    if len(query) < 2:
        return Response({"results": []})
    if len(query) > 200:
        return Response({"detail": "Query is too long."}, status=status.HTTP_400_BAD_REQUEST)
    try:
        return Response({"results": geocoding.search(query)})
    except geocoding.GeocodingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)


class PlanThrottle(SimpleRateThrottle):
    """Per-IP limit on /api/plan (rate from settings: DEFAULT_THROTTLE_RATES["plan"])."""

    scope = "plan"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


@api_view(["POST"])
@throttle_classes([PlanThrottle])
def plan(request):
    serializer = PlanRequestSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    trip = TripRequest(
        origin=(data["origin"]["lat"], data["origin"]["lon"]),
        destination=(data["destination"]["lat"], data["destination"]["lon"]),
        origin_label=data["origin"]["label"],
        destination_label=data["destination"]["label"],
        # A departure up to an hour ago is treated as "now".
        departure_ts=max(data["departure"].timestamp(), time.time()),
        weight_lb=data["weight_lb"],
        interval_mi=float(data["interval_mi"]),
    )
    try:
        return Response(build_plan(trip))
    except RoutingError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    except WeatherError as exc:
        return Response({"detail": str(exc)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

