
import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main
from app.services import database


class TestAllocationConcurrency(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.test_database = (
            Path(self.temp_directory.name) / "concurrency_test.db"
        )

        self.database_patch = patch.object(
            database,
            "DATABASE_PATH",
            self.test_database,
        )
        self.database_patch.start()

        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.database_patch.stop()
        self.temp_directory.cleanup()

    def test_two_simultaneous_allocations_do_not_duplicate_stock(self):

        # Register one shelter with a shortage of 100 blankets.
        shelter_response = self.client.post(
            "/api/requests",
            json={
                "shelter_id": "SHELTER-CONCURRENT-001",
                "resource_type": "blankets",
                "urgency": 5,
                "required_quantity": 100,
                "available_quantity": 0,
                "affected_people": 80,
                "previous_allocations": 0,
                "distance_km": 10,
            },
        )

        self.assertEqual(shelter_response.status_code, 200)

        # Only 60 blankets are available.
        inventory_response = self.client.put(
            "/api/inventory/blankets",
            json={"quantity": 60},
        )

        self.assertEqual(inventory_response.status_code, 200)

        # Both workers call the allocation endpoint function
        # independently, using separate SQLite connections.
        def allocate():
            return main.run_resource_allocation(
                main.AllocationSettings()
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(allocate),
                executor.submit(allocate),
            ]

            results = [
                future.result(timeout=20)
                for future in futures
            ]

        # Combined allocation must never exceed original stock.
        combined_allocation = sum(
            result["total_allocated"]
            for result in results
        )

        self.assertLessEqual(combined_allocation, 60)

        # The shelter has a shortage of 100, so all 60 available
        # blankets should eventually be allocated.
        self.assertEqual(combined_allocation, 60)

        # Verify that inventory never becomes negative.
        inventory = self.client.get("/api/inventory").json()

        blanket_stock = next(
            item["quantity"]
            for item in inventory["inventory"]
            if item["resource_type"] == "blankets"
        )

        self.assertEqual(blanket_stock, 0)

        # Verify the shelter received exactly 60 blankets.
        requests = self.client.get("/api/requests").json()

        shelter = next(
            item
            for item in requests["requests"]
            if item["shelter_id"] == "SHELTER-CONCURRENT-001"
        )

        self.assertEqual(shelter["available_quantity"], 60)

        # Both allocation attempts should have been recorded.
        history = self.client.get(
            "/api/allocations/history"
        ).json()

        self.assertEqual(history["total_runs"], 2)


if __name__ == "__main__":
    unittest.main()
