import random

from locust import HttpUser, between, task


class CatalogUser(HttpUser):
    """One simulated shopper.

    Weights are the realistic mix: mostly browsing, sometimes opening an
    item, rarely creating one. Creating an item also calls the Cloud Function.
    """

    wait_time = between(0.1, 0.5)

    @task(80)
    def list_items(self):
        self.client.get("/items?limit=20", name="/items")

    @task(15)
    def get_item(self):
        item_id = random.randint(1, 50)
        self.client.get(f"/items/{item_id}", name="/items/{id}")

    @task(5)
    def create_item(self):
        self.client.post(
            "/items",
            json={"name": "load-test item", "price_cents": 100, "stock": 1},
            name="/items",
        )
