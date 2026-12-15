import time

from rest_framework import serializers

MAX_DAYS_AHEAD = 7


class PlaceSerializer(serializers.Serializer):
    lat = serializers.FloatField(min_value=-90, max_value=90)
    lon = serializers.FloatField(min_value=-180, max_value=180)
    label = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")


class PlanRequestSerializer(serializers.Serializer):
    origin = PlaceSerializer()
    destination = PlaceSerializer()
    departure = serializers.DateTimeField()
    weight_lb = serializers.FloatField(min_value=1_000, max_value=150_000)
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50])

    def validate_departure(self, value):
        ts = value.timestamp()
        now = time.time()
        if ts < now - 3600:
            raise serializers.ValidationError("Departure must not be more than 1 hour in the past.")
        if ts > now + MAX_DAYS_AHEAD * 86400:
            raise serializers.ValidationError(f"Departure must be within {MAX_DAYS_AHEAD} days, the forecast range.")
        return value

    def validate(self, attrs):
        o, d = attrs["origin"], attrs["destination"]
        if abs(o["lat"] - d["lat"]) < 1e-4 and abs(o["lon"] - d["lon"]) < 1e-4:
            raise serializers.ValidationError("Origin and destination must be different places.")
        return attrs
