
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
            Path(self.temp_directory.name)
            / "blanketrun_test.db"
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
        previous_allocations=0,
        affected_people=40,
    ):

        response = self.client.post(
            "/api/requests",
            json={
                "shelter_id": shelter_id,
                "resource_type": resource_type,
                "urgency": 5,
                "required_quantity": required_quantity,
                "available_quantity": 0,
                "affected_people": affected_people,
                "previous_allocations": previous_allocations,
                "distance_km": 10,
            },
        )

        self.assertEqual(response.status_code, 200)
        return response.json()

    def add_inventory(
        self,
        resource_type="blankets",
        quantity=100,
    ):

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

    def create_proposal(self):
        response = self.client.post(
            "/api/allocations/proposals",
            json={"max_delivery_distance": 100},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def approve_proposal(self, proposal_id, note="Approved in API test."):
        return self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": note},
        )

    def insert_historical_run(self, allocations):
        """
        Insert previously committed allocation events.

        allocations format:
            [(shelter_id, resource_type, quantity), ...]
        """

        connection = database.get_connection()

        try:
            total_allocated = sum(
                quantity
                for _, _, quantity in allocations
            )

            run_cursor = connection.execute(
                """
                INSERT INTO allocation_runs (
                    total_shelters,
                    total_allocated
                )
                VALUES (?, ?)
                """,
                (len(allocations), total_allocated),
            )

            run_id = run_cursor.lastrowid

            for shelter_id, resource_type, quantity in allocations:

                connection.execute(
                    """
                    INSERT INTO allocation_items (
                        run_id,
                        shelter_id,
                        resource_type,
                        priority_score,
                        requested_shortage,
                        allocated_quantity,
                        remaining_shortage,
                        status,
                        explanation
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        shelter_id,
                        resource_type,
                        70.0,
                        quantity,
                        quantity,
                        0,
                        "FULLY_ALLOCATED",
                        "Historical test allocation",
                    ),
                )

            connection.commit()

        finally:
            connection.close()

    # =================================================
    # APPROVAL-ONLY ALLOCATION API TESTS
    # =================================================

    def test_legacy_direct_allocation_is_retired_without_side_effects(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        response = self.client.post("/api/allocations/run")

        self.assertEqual(response.status_code, 410)
        self.assertIn("approve", response.json()["detail"].lower())
        self.assertEqual(self.get_inventory_quantity(), 100)

        shelter = self.get_shelter_request("SHELTER-TEST-001")
        self.assertEqual(shelter["available_quantity"], 0)
        self.assertEqual(shelter["previous_allocations"], 0)

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 0)

    def test_approval_deducts_inventory(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        proposal = self.create_proposal()
        self.assertEqual(proposal["status"], "PENDING")
        self.assertGreater(proposal["proposed_quantity"], 0)

        # Generating a proposal must not deduct stock.
        self.assertEqual(self.get_inventory_quantity(), 100)

        response = self.approve_proposal(proposal["proposal_id"])
        self.assertEqual(response.status_code, 200)

        allocated = response.json()["total_allocated"]
        self.assertGreater(allocated, 0)
        self.assertEqual(self.get_inventory_quantity(), 100 - allocated)

    def test_approval_updates_shelter_stock(self):
        self.register_shelter(required_quantity=50)
        self.add_inventory(quantity=100)

        proposal = self.create_proposal()
        response = self.approve_proposal(proposal["proposal_id"])

        self.assertEqual(response.status_code, 200)
        allocated = response.json()["total_allocated"]

        shelter = self.get_shelter_request("SHELTER-TEST-001")
        self.assertEqual(shelter["available_quantity"], allocated)
        self.assertEqual(shelter["previous_allocations"], allocated)

    def test_new_proposal_does_not_allocate_already_filled_shortage(self):
        self.register_shelter(required_quantity=50)
        self.add_inventory(quantity=100)

        first_proposal = self.create_proposal()
        first_approval = self.approve_proposal(first_proposal["proposal_id"])
        self.assertEqual(first_approval.status_code, 200)

        second_proposal = self.create_proposal()
        self.assertEqual(second_proposal["status"], "PENDING")
        self.assertEqual(second_proposal["proposed_quantity"], 0)
        self.assertEqual(
            self.get_inventory_quantity(),
            100 - first_approval.json()["total_allocated"],
        )

    def test_approval_never_exceeds_available_inventory(self):
        self.register_shelter(
            shelter_id="SHELTER-TEST-001",
            required_quantity=80,
        )
        self.register_shelter(
            shelter_id="SHELTER-TEST-002",
            required_quantity=80,
        )
        self.add_inventory(quantity=30)

        proposal = self.create_proposal()
        self.assertLessEqual(proposal["proposed_quantity"], 30)

        response = self.approve_proposal(proposal["proposal_id"])
        self.assertEqual(response.status_code, 200)

        total_allocated = response.json()["total_allocated"]
        self.assertLessEqual(total_allocated, 30)
        self.assertGreaterEqual(self.get_inventory_quantity(), 0)
        self.assertEqual(self.get_inventory_quantity(), 30 - total_allocated)

    def test_allocation_history_is_saved_after_approval(self):
        self.register_shelter()
        self.add_inventory(quantity=100)

        proposal = self.create_proposal()
        approval = self.approve_proposal(proposal["proposal_id"])
        self.assertEqual(approval.status_code, 200)

        history_response = self.client.get("/api/allocations/history")
        self.assertEqual(history_response.status_code, 200)

        history = history_response.json()
        self.assertEqual(history["total_runs"], 1)
        self.assertEqual(
            history["history"][0]["run"]["id"],
            approval.json()["allocation_run_id"],
        )

    def test_failed_inventory_update_rolls_back_approval(self):
        self.register_shelter()
        self.add_inventory(quantity=100)
        proposal = self.create_proposal()

        connection = database.get_connection()
        try:
            connection.execute("""
                CREATE TRIGGER reject_inventory_deduction
                BEFORE UPDATE OF quantity ON inventory
                WHEN NEW.quantity < OLD.quantity
                BEGIN
                    SELECT RAISE(
                        ABORT,
                        'Simulated inventory failure'
                    );
                END;
            """)
            connection.commit()
        finally:
            connection.close()

        response = self.approve_proposal(proposal["proposal_id"])
        self.assertEqual(response.status_code, 500)

        self.assertEqual(self.get_inventory_quantity(), 100)

        shelter = self.get_shelter_request("SHELTER-TEST-001")
        self.assertEqual(shelter["available_quantity"], 0)

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 0)

        stored_proposal = self.client.get(
            f"/api/allocations/proposals/{proposal['proposal_id']}"
        ).json()["proposal"]
        self.assertEqual(stored_proposal["status"], "PENDING")

    # =================================================
    # HISTORICAL FAIRSHARE TESTS
    # =================================================

    def test_fairness_uses_recorded_allocation_history(self):

        self.register_shelter(
            shelter_id="SHELTER-LOW-HISTORY",
        )

        self.register_shelter(
            shelter_id="SHELTER-HIGH-HISTORY",
        )

        self.insert_historical_run([
            ("SHELTER-LOW-HISTORY", "blankets", 10),
            ("SHELTER-HIGH-HISTORY", "blankets", 80),
        ])

        response = self.client.get(
            "/api/fairness/overview"
        )

        self.assertEqual(response.status_code, 200)

        fairness = {
            item["shelter_id"]: item
            for item in response.json()["fairness"]
        }

        low_history = fairness["SHELTER-LOW-HISTORY"]
        high_history = fairness["SHELTER-HIGH-HISTORY"]

        self.assertEqual(
            low_history["historical_allocations"],
            10,
        )

        self.assertEqual(
            high_history["historical_allocations"],
            80,
        )

        self.assertGreater(
            low_history["fairness_score"],
            high_history["fairness_score"],
        )

    def test_historical_allocations_are_not_double_counted(self):

        self.register_shelter(
            shelter_id="SHELTER-A",
            previous_allocations=80,
        )

        self.register_shelter(
            shelter_id="SHELTER-B",
            previous_allocations=40,
        )

        self.insert_historical_run([
            ("SHELTER-A", "blankets", 80),
            ("SHELTER-B", "blankets", 40),
        ])

        response = self.client.get(
            "/api/fairness/overview"
        )

        self.assertEqual(response.status_code, 200)

        fairness = {
            item["shelter_id"]: item
            for item in response.json()["fairness"]
        }

        self.assertEqual(
            fairness["SHELTER-A"]["historical_allocations"],
            80,
        )

        self.assertEqual(
            fairness["SHELTER-B"]["historical_allocations"],
            40,
        )

    def test_allocation_uses_historical_fairness_scores(self):

        self.register_shelter(
            shelter_id="SHELTER-UNDERSERVED",
            required_quantity=100,
        )

        self.register_shelter(
            shelter_id="SHELTER-WELL-SERVED",
            required_quantity=100,
        )

        self.insert_historical_run([
            ("SHELTER-UNDERSERVED", "blankets", 10),
            ("SHELTER-WELL-SERVED", "blankets", 80),
        ])

        self.add_inventory(quantity=30)

        response = self.client.post(
            "/api/allocations/proposals",
            json={"max_delivery_distance": 100},
        )

        self.assertEqual(response.status_code, 200)

        allocations = {
            item["shelter_id"]: item
            for item in response.json()["allocations"]
        }

        underserved = allocations["SHELTER-UNDERSERVED"]
        well_served = allocations["SHELTER-WELL-SERVED"]

        self.assertGreater(
            underserved["priority_score"],
            well_served["priority_score"],
        )

        self.assertEqual(
            underserved["allocated_quantity"],
            30,
        )

        self.assertEqual(
            well_served["allocated_quantity"],
            0,
        )


if __name__ == "__main__":
    unittest.main()
