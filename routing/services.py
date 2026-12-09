import heapq
from collections import defaultdict
from dataclasses import dataclass

from .models import Edge


@dataclass
class Route:
    total_latency: float
    path: list


def build_graph():
    graph = defaultdict(list)
    edges = Edge.objects.values_list("source__name", "destination__name", "latency")
    for source, destination, latency in edges:
        graph[source].append((destination, latency))
    return graph


def find_shortest_route(source, destination):
    if source == destination:
        return Route(total_latency=0.0, path=[source])

    graph = build_graph()
    best = {source: 0.0}
    came_from = {}
    visited = set()
    queue = [(0.0, source)]

    while queue:
        current_latency, node = heapq.heappop(queue)
        if node in visited:
            continue
        if node == destination:
            break
        visited.add(node)

        for neighbour, latency in graph[node]:
            new_latency = current_latency + latency
            if new_latency < best.get(neighbour, float("inf")):
                best[neighbour] = new_latency
                came_from[neighbour] = node
                heapq.heappush(queue, (new_latency, neighbour))

    if destination not in best:
        return None

    path = [destination]
    while path[-1] != source:
        path.append(came_from[path[-1]])
    path.reverse()

    # round off float noise like 23.400000000000002
    return Route(total_latency=round(best[destination], 4), path=path)
