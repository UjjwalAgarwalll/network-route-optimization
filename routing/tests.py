from datetime import timedelta

from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from .models import Edge, Node, RouteQuery


class NodeAPITests(APITestCase):
    def test_create_node(self):
        response = self.client.post("/nodes", {"name": "ServerA"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.json(), {"id": 1, "name": "ServerA"})

    def test_name_missing_or_blank(self):
        for payload in ({}, {"name": ""}, {"name": "   "}):
            response = self.client.post("/nodes", payload, format="json")
            self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST, payload)
            self.assertIn("error", response.json())

    def test_duplicate_name(self):
        Node.objects.create(name="ServerA")

        response = self.client.post("/nodes", {"name": "ServerA"}, format="json")

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already exists", response.json()["error"])

    def test_list_and_delete_node_removes_its_edges(self):
        a = Node.objects.create(name="A")
        b = Node.objects.create(name="B")
        Edge.objects.create(source=a, destination=b, latency=1)

        self.assertEqual(len(self.client.get("/nodes").json()), 2)

        response = self.client.delete(f"/nodes/{a.id}")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Edge.objects.exists())
        self.assertEqual(self.client.delete(f"/nodes/{a.id}").status_code, 404)


class EdgeAPITests(APITestCase):
    def setUp(self):
        self.a = Node.objects.create(name="ServerA")
        self.b = Node.objects.create(name="ServerB")

    def post_edge(self, **overrides):
        payload = {"source": "ServerA", "destination": "ServerB", "latency": 12.5}
        payload.update(overrides)
        return self.client.post("/edges", payload, format="json")

    def test_create_edge(self):
        response = self.post_edge()

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            response.json(),
            {"id": 1, "source": "ServerA", "destination": "ServerB", "latency": 12.5},
        )

    def test_invalid_edges(self):
        cases = {
            "missing source": {"source": None},
            "zero latency": {"latency": 0},
            "negative latency": {"latency": -3},
            "unknown node": {"destination": "Ghost"},
            "self loop": {"destination": "ServerA"},
        }
        for label, overrides in cases.items():
            with self.subTest(label):
                payload = {"source": "ServerA", "destination": "ServerB", "latency": 12.5}
                payload.update(overrides)
                payload = {k: v for k, v in payload.items() if v is not None}

                response = self.client.post("/edges", payload, format="json")
                self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
                self.assertIn("error", response.json())

        self.assertFalse(Edge.objects.exists())

    def test_duplicate_edge(self):
        self.post_edge()
        response = self.post_edge(latency=99)

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Edge.objects.count(), 1)

    def test_reverse_direction_is_a_different_edge(self):
        self.post_edge()
        response = self.post_edge(source="ServerB", destination="ServerA")

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_list_and_delete_edge(self):
        edge_id = self.post_edge().json()["id"]
        self.assertEqual(len(self.client.get("/edges").json()), 1)

        self.assertEqual(self.client.delete(f"/edges/{edge_id}").status_code, 204)
        self.assertEqual(self.client.get("/edges").json(), [])


class ShortestRouteTests(APITestCase):
    def setUp(self):
        nodes = {name: Node.objects.create(name=f"Server{name}") for name in "ABCDE"}
        for src, dst, latency in [("A", "B", 12.5), ("B", "D", 10.9), ("A", "C", 5), ("C", "D", 30)]:
            Edge.objects.create(source=nodes[src], destination=nodes[dst], latency=latency)

    def find(self, source, destination):
        return self.client.post(
            "/routes/shortest", {"source": source, "destination": destination}, format="json"
        )

    def test_picks_lowest_latency_not_fewest_hops(self):
        Edge.objects.create(
            source=Node.objects.get(name="ServerA"),
            destination=Node.objects.get(name="ServerD"),
            latency=50,
        )

        response = self.find("ServerA", "ServerD")

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.json(), {"total_latency": 23.4, "path": ["ServerA", "ServerB", "ServerD"]}
        )

    def test_successful_lookup_is_saved_to_history(self):
        self.find("ServerA", "ServerD")

        query = RouteQuery.objects.get()
        self.assertEqual(query.path, ["ServerA", "ServerB", "ServerD"])
        self.assertEqual(query.total_latency, 23.4)

    def test_no_path_returns_404(self):
        response = self.find("ServerA", "ServerE")

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(response.json(), {"error": "No path exists between ServerA and ServerE"})
        self.assertFalse(RouteQuery.objects.exists())

    def test_edges_are_directed(self):
        self.assertEqual(self.find("ServerD", "ServerA").status_code, 404)

    def test_unknown_or_missing_nodes(self):
        self.assertEqual(self.find("ServerA", "Ghost").status_code, 400)
        response = self.client.post("/routes/shortest", {"source": "ServerA"}, format="json")
        self.assertEqual(response.status_code, 400)


class RouteHistoryTests(APITestCase):
    def setUp(self):
        self.old = RouteQuery.objects.create(
            source="ServerA", destination="ServerD", total_latency=23.4,
            path=["ServerA", "ServerB", "ServerD"],
        )
        self.new = RouteQuery.objects.create(
            source="ServerB", destination="ServerC", total_latency=10.1,
            path=["ServerB", "ServerC"],
        )
        RouteQuery.objects.filter(pk=self.old.pk).update(
            created_at=timezone.now() - timedelta(days=5)
        )

    def get_history(self, **params):
        return self.client.get("/routes/history", params)

    def test_lists_latest_first_in_expected_shape(self):
        data = self.get_history().json()

        self.assertEqual([row["id"] for row in data], [self.new.id, self.old.id])
        self.assertEqual(
            set(data[0]), {"id", "source", "destination", "total_latency", "path", "created_at"}
        )
        self.assertTrue(data[0]["created_at"].endswith("Z"))

    def test_filters(self):
        today = timezone.now().date().isoformat()
        three_days_ago = (timezone.now() - timedelta(days=3)).isoformat()

        self.assertEqual(len(self.get_history(source="ServerA").json()), 1)
        self.assertEqual(len(self.get_history(destination="ServerC").json()), 1)
        self.assertEqual(len(self.get_history(limit=1).json()), 1)
        self.assertEqual(self.get_history(date_from=today).json()[0]["id"], self.new.id)
        self.assertEqual(self.get_history(date_to=three_days_ago).json()[0]["id"], self.old.id)
        self.assertEqual(len(self.get_history(date_to=today).json()), 2)

    def test_bad_query_params(self):
        for params in ({"limit": 0}, {"limit": "abc"}, {"date_from": "yesterday"},
                       {"date_from": "2026-02-21", "date_to": "2026-02-20"}):
            with self.subTest(params):
                self.assertEqual(self.get_history(**params).status_code, 400)
