"""Test de charge des lectures (ENF-07 : médiane < 300 ms).

locust -f scripts/locustfile.py --host http://localhost:8000 --users 50 --spawn-rate 10 --run-time 1m --headless
"""

import random

from locust import HttpUser, between, task

QUERIES = ["perceuse", "drill", "vis", "peinture", "souffleuse", "ancrage", "equerre"]


class Shopper(HttpUser):
    wait_time = between(0.5, 2)

    @task(4)
    def browse(self):
        self.client.get("/api/v1/products", params={"page": random.randint(1, 5), "size": 24}, name="/products")

    @task(3)
    def search(self):
        self.client.get("/api/v1/search", params={"q": random.choice(QUERIES)}, name="/search")

    @task(2)
    def detail(self):
        self.client.get(f"/api/v1/products/{random.randint(1, 150)}", name="/products/{id}")

    @task(1)
    def stores(self):
        self.client.get("/api/v1/stores")
