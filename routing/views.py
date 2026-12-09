from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Edge, Node, RouteQuery
from .serializers import (
    EdgeSerializer,
    NodeSerializer,
    RouteHistoryFilterSerializer,
    RouteQuerySerializer,
    ShortestRouteRequestSerializer,
)
from .services import find_shortest_route


def save_or_400(serializer, message):
    try:
        with transaction.atomic():
            serializer.save()
    except IntegrityError:
        raise ValidationError(message)


class NodeListCreateView(APIView):
    def get(self, request):
        nodes = Node.objects.all()
        return Response(NodeSerializer(nodes, many=True).data)

    def post(self, request):
        serializer = NodeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        save_or_400(serializer, "Node with this name already exists.")
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class NodeDetailView(APIView):
    def delete(self, request, pk):
        node = get_object_or_404(Node, pk=pk)
        node.delete()  # connected edges go with it (CASCADE)
        return Response(status=status.HTTP_204_NO_CONTENT)


class EdgeListCreateView(APIView):
    def get(self, request):
        edges = Edge.objects.select_related("source", "destination")
        return Response(EdgeSerializer(edges, many=True).data)

    def post(self, request):
        serializer = EdgeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        save_or_400(serializer, "This edge already exists.")
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class EdgeDetailView(APIView):
    def delete(self, request, pk):
        edge = get_object_or_404(Edge, pk=pk)
        edge.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class ShortestRouteView(APIView):
    def post(self, request):
        serializer = ShortestRouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        source = serializer.validated_data["source"]
        destination = serializer.validated_data["destination"]

        route = find_shortest_route(source, destination)
        if route is None:
            return Response(
                {"error": f"No path exists between {source} and {destination}"},
                status=status.HTTP_404_NOT_FOUND,
            )

        # only successful lookups are recorded in history
        RouteQuery.objects.create(
            source=source,
            destination=destination,
            total_latency=route.total_latency,
            path=route.path,
        )
        return Response({"total_latency": route.total_latency, "path": route.path})


class RouteHistoryView(APIView):
    def get(self, request):
        filters = RouteHistoryFilterSerializer(data=request.query_params)
        filters.is_valid(raise_exception=True)
        params = filters.validated_data

        queryset = RouteQuery.objects.all()
        if "source" in params:
            queryset = queryset.filter(source=params["source"])
        if "destination" in params:
            queryset = queryset.filter(destination=params["destination"])
        if "date_from" in params:
            queryset = queryset.filter(created_at__gte=params["date_from"])
        if "date_to" in params:
            queryset = queryset.filter(created_at__lte=params["date_to"])
        if "limit" in params:
            queryset = queryset[: params["limit"]]

        return Response(RouteQuerySerializer(queryset, many=True).data)
