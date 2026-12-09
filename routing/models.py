from django.db import models


class Node(models.Model):
    name = models.CharField(max_length=100, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]

    def __str__(self):
        return self.name


class Edge(models.Model):
    source = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="outgoing_edges")
    destination = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="incoming_edges")
    latency = models.FloatField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["source", "destination"], name="unique_edge"),
            models.CheckConstraint(condition=models.Q(latency__gt=0), name="edge_latency_positive"),
        ]

    def __str__(self):
        return f"{self.source} -> {self.destination} ({self.latency})"


class RouteQuery(models.Model):
    source = models.CharField(max_length=100, db_index=True)
    destination = models.CharField(max_length=100, db_index=True)
    total_latency = models.FloatField()
    path = models.JSONField(default=list)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name_plural = "route queries"

    def __str__(self):
        return f"{self.source} -> {self.destination} @ {self.created_at:%Y-%m-%d %H:%M}"
