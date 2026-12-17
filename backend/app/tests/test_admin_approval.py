
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import main
from app.services import database


class TestAdminApprovalWorkflow(unittest.TestCase):

    def setUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.test_database = (
            Path(self.temp_directory.name) / "approval_test.db"
        )

        self.database_patch = patch.object(
            database,
            "DATABASE_PATH",
            self.test_database,
        )
        self.database_patch.start()

        self.client = TestClient(main.app)
        self.client.__enter__()

        self.register_shelter()
        self.add_inventory(100)

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.database_patch.stop()
        self.temp_directory.cleanup()

    def register_shelter(
        self,
        shelter_id="SHELTER-APPROVAL-001",
        required_quantity=50,
    ):
        response = self.client.post(
            "/api/requests",
            json={
                "shelter_id": shelter_id,
                "resource_type": "blankets",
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

    def add_inventory(self, quantity):
        response = self.client.put(
            "/api/inventory/blankets",
            json={"quantity": quantity},
        )
        self.assertEqual(response.status_code, 200)

    def inventory_quantity(self):
        response = self.client.get("/api/inventory")
        self.assertEqual(response.status_code, 200)

        for item in response.json()["inventory"]:
            if item["resource_type"] == "blankets":
                return item["quantity"]

        return 0

    def create_proposal(self):
        response = self.client.post(
            "/api/allocations/proposals",
            json={"max_delivery_distance": 100},
        )
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_proposal_does_not_deduct_inventory(self):
        proposal = self.create_proposal()

        self.assertEqual(proposal["status"], "PENDING")
        self.assertGreater(proposal["proposed_quantity"], 0)
        self.assertEqual(self.inventory_quantity(), 100)

        shelter = self.client.get("/api/requests").json()["requests"][0]
        self.assertEqual(shelter["available_quantity"], 0)

    def test_approval_commits_allocation_and_history(self):
        proposal = self.create_proposal()
        proposal_id = proposal["proposal_id"]

        response = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": "Reviewed and approved by admin."},
        )

        self.assertEqual(response.status_code, 200)
        result = response.json()

        self.assertEqual(result["status"], "APPROVED")
        self.assertGreater(result["total_allocated"], 0)
        self.assertEqual(
            self.inventory_quantity(),
            100 - result["total_allocated"],
        )

        shelter = self.client.get("/api/requests").json()["requests"][0]
        self.assertEqual(
            shelter["available_quantity"],
            result["total_allocated"],
        )

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 1)
        self.assertEqual(
            history["history"][0]["run"]["id"],
            result["allocation_run_id"],
        )

        stored_proposal = self.client.get(
            f"/api/allocations/proposals/{proposal_id}"
        ).json()["proposal"]

        self.assertEqual(stored_proposal["status"], "APPROVED")
        self.assertEqual(
            stored_proposal["decision_note"],
            "Reviewed and approved by admin.",
        )

    def test_rejection_does_not_change_inventory_or_shelter_stock(self):
        proposal = self.create_proposal()
        proposal_id = proposal["proposal_id"]

        response = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/reject",
            json={"note": "Needs further review."},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "REJECTED")
        self.assertEqual(self.inventory_quantity(), 100)

        shelter = self.client.get("/api/requests").json()["requests"][0]
        self.assertEqual(shelter["available_quantity"], 0)

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 0)

    def test_proposal_cannot_be_approved_twice(self):
        proposal = self.create_proposal()
        proposal_id = proposal["proposal_id"]

        first = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": "Approved."},
        )
        self.assertEqual(first.status_code, 200)

        inventory_after_first_approval = self.inventory_quantity()

        second = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": "Attempted duplicate approval."},
        )

        self.assertEqual(second.status_code, 409)
        self.assertEqual(
            self.inventory_quantity(),
            inventory_after_first_approval,
        )

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 1)

    def test_stale_proposal_is_not_approved_when_stock_changes(self):
        proposal = self.create_proposal()
        proposal_id = proposal["proposal_id"]

        # Simulate another authorised stock operation after proposal creation.
        self.add_inventory(0)

        response = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": "Attempt approval with stale stock."},
        )

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.inventory_quantity(), 0)

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 0)

        stored_proposal = self.client.get(
            f"/api/allocations/proposals/{proposal_id}"
        ).json()["proposal"]

        self.assertEqual(stored_proposal["status"], "PENDING")

    def test_proposal_list_can_filter_pending(self):
        proposal = self.create_proposal()

        response = self.client.get(
            "/api/allocations/proposals?status=PENDING"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(
            response.json()["proposals"][0]["id"],
            proposal["proposal_id"],
        )

    def test_rejected_proposal_cannot_be_approved(self):
        proposal = self.create_proposal()
        proposal_id = proposal["proposal_id"]

        rejected = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/reject",
            json={"note": "Rejected for testing."},
        )
        self.assertEqual(rejected.status_code, 200)

        approval = self.client.post(
            f"/api/allocations/proposals/{proposal_id}/approve",
            json={"note": "Should not be approved."},
        )

        self.assertEqual(approval.status_code, 409)
        self.assertEqual(self.inventory_quantity(), 100)


if __name__ == "__main__":
    unittest.main()
