import tempfile
import unittest

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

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

        # Initialise the isolated test database through the application.
        from fastapi.testclient import TestClient

        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.database_patch.stop()
        self.temp_directory.cleanup()

    def test_two_simultaneous_approvals_cannot_duplicate_stock(self):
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

        inventory_response = self.client.put(
            "/api/inventory/blankets",
            json={"quantity": 60},
        )
        self.assertEqual(inventory_response.status_code, 200)

        # Both proposals see the same original stock before either is approved.
        proposal_ids = []
        for _ in range(2):
            proposal_response = self.client.post(
                "/api/allocations/proposals",
                json={"max_delivery_distance": 100},
            )
            self.assertEqual(proposal_response.status_code, 200)
            proposal = proposal_response.json()
            self.assertEqual(proposal["proposed_quantity"], 60)
            proposal_ids.append(proposal["proposal_id"])

        def approve(proposal_id):
            try:
                result = main.approve_allocation_proposal(
                    proposal_id,
                    main.ProposalDecisionInput(
                        note="Concurrent approval test."
                    ),
                )
                return {"status_code": 200, "result": result}
            except HTTPException as error:
                return {
                    "status_code": error.status_code,
                    "detail": error.detail,
                }

        with ThreadPoolExecutor(max_workers=2) as executor:
            futures = [
                executor.submit(approve, proposal_id)
                for proposal_id in proposal_ids
            ]
            results = [
                future.result(timeout=20)
                for future in futures
            ]

        status_codes = sorted(result["status_code"] for result in results)
        self.assertEqual(status_codes, [200, 409])

        successful = next(
            result["result"]
            for result in results
            if result["status_code"] == 200
        )
        self.assertEqual(successful["total_allocated"], 60)

        # Stock must be consumed once, never twice or below zero.
        inventory = self.client.get("/api/inventory").json()
        blanket_stock = next(
            item["quantity"]
            for item in inventory["inventory"]
            if item["resource_type"] == "blankets"
        )
        self.assertEqual(blanket_stock, 0)

        requests = self.client.get("/api/requests").json()
        shelter = next(
            item
            for item in requests["requests"]
            if item["shelter_id"] == "SHELTER-CONCURRENT-001"
        )
        self.assertEqual(shelter["available_quantity"], 60)

        history = self.client.get("/api/allocations/history").json()
        self.assertEqual(history["total_runs"], 1)

        proposals = self.client.get("/api/allocations/proposals").json()
        statuses = sorted(
            proposal["status"]
            for proposal in proposals["proposals"]
        )
        self.assertEqual(statuses, ["APPROVED", "PENDING"])


if __name__ == "__main__":
    unittest.main()
