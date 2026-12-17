
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main
from app.services import database


class TestAllocationAPI(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()

        self.test_database = (
            Path(self.temp_directory.name) / "blanketrun_test.db"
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

    def register_shelter(
        self,
        shelter_id="SHELTER-TEST-001",
        resource_type="blankets",
        required_quantity=50,
    ):
        response = self.client.post(
            "/api/requests",
            json={
                "shelter_id": shelter_id,
                "resource_type": resource_type,
                "urgency": 5,
                "required_quantity": required_quantity,
                "available_quantity": 0,
                "affected_people": 40,
                "previous_allocations": 0,
                "distance_km": 10,
            },
        )

        self.assertEqual(response.status_code, 200)
        return response.json()

    def add_inventory(self, resource_type="blankets", quantity=100):
        response = self.client.put(
            f"/api/inventory/{resource_type}",
            json={"quantity": quantity},
        )

        self.assertEqual(response.status_code, 200)
        return response.json()

    def get_inventory_quantity(self, resource_type="blankets"):
        response = self.client.get("/api/inventory")

        self.assertEqual(response.status_code, 200)

        for item in response.json()["inventory"]:
            if item["resource_type"] == resource_type:
                return item["quantity"]

        return 0

    def get_shelter_request(self, shelter_id):
        response = self.client.get("/api/requests")

        self.assertEqual(response.status_code, 200)

        for request in response.json()["requests"]:
            if request["shelter_id"] == shelter_id:
                return request

        self.fail(f"Request not found: {shelter_id}")

    def test_allocation_deducts_inventory(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        response = self.client.post("/api/allocations/run")

        self.assertEqual(response.status_code, 200)

        result = response.json()

        self.assertGreater(result["total_allocated"], 0)

        remaining_inventory = self.get_inventory_quantity()

        self.assertEqual(
            remaining_inventory,
            100 - result["total_allocated"],
        )

    def test_allocation_updates_shelter_stock(self):
        self.register_shelter(required_quantity=50)
        self.add_inventory(quantity=100)

        response = self.client.post("/api/allocations/run")

        self.assertEqual(response.status_code, 200)

        shelter = self.get_shelter_request(
            "SHELTER-TEST-001"
        )

        allocated = response.json()["total_allocated"]

        self.assertEqual(
            shelter["available_quantity"],
            allocated,
        )

        self.assertEqual(
            shelter["previous_allocations"],
            allocated,
        )

    def test_repeated_allocation_does_not_allocate_same_shortage(self):
        self.register_shelter(required_quantity=50)
        self.add_inventory(quantity=100)

        first_response = self.client.post(
            "/api/allocations/run"
        )

        self.assertEqual(first_response.status_code, 200)

        first_allocated = first_response.json()["total_allocated"]

        self.assertGreater(first_allocated, 0)

        second_response = self.client.post(
            "/api/allocations/run"
        )

        self.assertEqual(second_response.status_code, 200)

        second_allocated = second_response.json()["total_allocated"]

        self.assertEqual(second_allocated, 0)

        self.assertEqual(
            self.get_inventory_quantity(),
            100 - first_allocated,
        )

    def test_allocation_never_exceeds_available_inventory(self):
        self.register_shelter(
            shelter_id="SHELTER-TEST-001",
            required_quantity=80,
        )

        self.register_shelter(
            shelter_id="SHELTER-TEST-002",
            required_quantity=80,
        )

        self.add_inventory(quantity=30)

        response = self.client.post("/api/allocations/run")

        self.assertEqual(response.status_code, 200)

        total_allocated = response.json()["total_allocated"]

        self.assertLessEqual(total_allocated, 30)

        self.assertGreaterEqual(
            self.get_inventory_quantity(),
            0,
        )

    def test_allocation_history_is_saved(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        allocation_response = self.client.post(
            "/api/allocations/run"
        )

        self.assertEqual(allocation_response.status_code, 200)

        history_response = self.client.get(
            "/api/allocations/history"
        )

        self.assertEqual(history_response.status_code, 200)

        history = history_response.json()

        self.assertEqual(history["total_runs"], 1)

        self.assertEqual(
            history["history"][0]["run"]["id"],
            allocation_response.json()["run_id"],
        )

    def test_failed_inventory_update_rolls_back_entire_run(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        # A database trigger deliberately rejects inventory deductions.
        connection = database.get_connection()

        try:
            connection.execute("""
                CREATE TRIGGER reject_inventory_deduction
                BEFORE UPDATE OF quantity ON inventory
                WHEN NEW.quantity < OLD.quantity
                BEGIN
                    SELECT RAISE(ABORT, 'Simulated inventory failure');
                END;
            """)

            connection.commit()

        finally:
            connection.close()

        response = self.client.post("/api/allocations/run")

        self.assertEqual(response.status_code, 500)

        # Inventory must remain unchanged.
        self.assertEqual(
            self.get_inventory_quantity(),
            100,
        )

        # Shelter availability must remain unchanged.
        shelter = self.get_shelter_request(
            "SHELTER-TEST-001"
        )

        self.assertEqual(shelter["available_quantity"], 0)

        # The incomplete allocation run must not be saved.
        history = self.client.get(
            "/api/allocations/history"
        ).json()

        self.assertEqual(history["total_runs"], 0)


if __name__ == "__main__":
    unittest.main()
