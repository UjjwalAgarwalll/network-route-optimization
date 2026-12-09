import math
from datetime import datetime, time, timezone as dt_timezone

from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework import serializers

from .models import Edge, Node, RouteQuery


class NodeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Node
        fields = ["id", "name"]
        extra_kwargs = {"name": {"validators": []}}

    def validate_name(self, value):
        if Node.objects.filter(name=value).exists():
            raise serializers.ValidationError(f"Node '{value}' already exists.")
        return value


class NodeNameField(serializers.SlugRelatedField):
    default_error_messages = {
        "does_not_exist": "Node '{value}' does not exist.",
        "invalid": "Invalid node name.",
    }

    def __init__(self, **kwargs):
        super().__init__(slug_field="name", queryset=Node.objects.all(), **kwargs)


class EdgeSerializer(serializers.ModelSerializer):
    source = NodeNameField()
    destination = NodeNameField()
    latency = serializers.FloatField()

    class Meta:
        model = Edge
        fields = ["id", "source", "destination", "latency"]
        validators = []

    def validate_latency(self, value):
        if not math.isfinite(value) or value <= 0:
            raise serializers.ValidationError("Latency must be a positive number.")
        return value

    def validate(self, attrs):
        source, destination = attrs["source"], attrs["destination"]

        if source == destination:
            raise serializers.ValidationError("Source and destination must be different nodes.")

        if Edge.objects.filter(source=source, destination=destination).exists():
            raise serializers.ValidationError(
                f"Edge from '{source.name}' to '{destination.name}' already exists."
            )
        return attrs


class ShortestRouteRequestSerializer(serializers.Serializer):
    source = serializers.CharField(max_length=100)
    destination = serializers.CharField(max_length=100)

    def validate(self, attrs):
        requested = {attrs["source"], attrs["destination"]}
        existing = set(Node.objects.filter(name__in=requested).values_list("name", flat=True))
        missing = sorted(requested - existing)
        if missing:
            raise serializers.ValidationError(
                f"Node(s) not found: {', '.join(missing)}."
            )
        return attrs


class RouteQuerySerializer(serializers.ModelSerializer):
    class Meta:
        model = RouteQuery
        fields = ["id", "source", "destination", "total_latency", "path", "created_at"]


class FlexibleDateTimeField(serializers.Field):
    """
    Accepts either a full ISO datetime ("2026-02-20T14:32:00Z") or just a
    date ("2026-02-20"). For plain dates, `end_of_day=True` pushes the value
    to 23:59:59.999999 so date_to=2026-02-20 includes the whole day.
    """

    default_error_messages = {
        "invalid": "Use ISO format, e.g. 2026-02-20 or 2026-02-20T14:32:00Z.",
    }

    def __init__(self, end_of_day=False, **kwargs):
        self.end_of_day = end_of_day
        super().__init__(**kwargs)

    def to_internal_value(self, data):
        try:
            day = parse_date(data)
            if day is not None:
                value = datetime.combine(day, time.max if self.end_of_day else time.min)
            else:
                value = parse_datetime(data)
        except (TypeError, ValueError):
            self.fail("invalid")

        if value is None:
            self.fail("invalid")

        if timezone.is_naive(value):
            value = timezone.make_aware(value, dt_timezone.utc)
        return value


class RouteHistoryFilterSerializer(serializers.Serializer):
    source = serializers.CharField(required=False)
    destination = serializers.CharField(required=False)
    limit = serializers.IntegerField(required=False, min_value=1, max_value=1000)
    date_from = FlexibleDateTimeField(required=False)
    date_to = FlexibleDateTimeField(required=False, end_of_day=True)

    def validate(self, attrs):
        date_from, date_to = attrs.get("date_from"), attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError("date_from cannot be after date_to.")
        return attrs
