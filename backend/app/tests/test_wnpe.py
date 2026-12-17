
import unittest

from app.services.wnpe_engine import (
    ShelterRequest,
    calculate_shortage,
    calculate_priority,
    calculate_fairness_scores,
    allocate_resources,
)


class TestWNPE(unittest.TestCase):

    def setUp(self):
        self.request = ShelterRequest(
            shelter_id="SHELTER-TEST",
            resource_type="blankets",
            urgency=5,
            required_quantity=100,
            available_quantity=20,
            affected_people=50,
            previous_allocations=10,
            distance_km=10,
        )

    def test_shortage_calculation(self):
        self.assertEqual(
            calculate_shortage(self.request),
            80
        )

    def test_priority_score_range(self):
        result = calculate_priority(
            self.request,
            max_people=100,
            max_distance=100,
            max_shortage=100,
        )

        self.assertGreaterEqual(
            result["priority_score"], 0
        )

        self.assertLessEqual(
            result["priority_score"], 100
        )

    def test_allocation_does_not_exceed_stock(self):
        results = allocate_resources(
            [self.request],
            {"blankets": 30}
        )

        self.assertEqual(
            results[0]["allocated_quantity"], 30
        )

    def test_allocation_does_not_exceed_shortage(self):
        results = allocate_resources(
            [self.request],
            {"blankets": 200}
        )

        self.assertEqual(
            results[0]["allocated_quantity"], 80
        )

    def test_far_shelter_requires_manual_review(self):
        far_request = ShelterRequest(
            shelter_id="SHELTER-FAR",
            resource_type="blankets",
            urgency=5,
            required_quantity=50,
            available_quantity=0,
            affected_people=30,
            previous_allocations=0,
            distance_km=150,
        )

        results = allocate_resources(
            [far_request],
            {"blankets": 100},
            max_delivery_distance=100,
        )

        self.assertEqual(
            results[0]["status"], "MANUAL_REVIEW"
        )

        self.assertEqual(
            results[0]["allocated_quantity"], 0
        )

    def test_invalid_urgency_is_rejected(self):
        invalid_request = ShelterRequest(
            shelter_id="SHELTER-INVALID",
            resource_type="blankets",
            urgency=6,
            required_quantity=50,
            available_quantity=0,
            affected_people=20,
            previous_allocations=0,
            distance_km=10,
        )

        with self.assertRaises(ValueError):
            calculate_priority(invalid_request)

    def test_duplicate_shelter_ids_are_rejected(self):
        with self.assertRaises(ValueError):
            allocate_resources(
                [self.request, self.request],
                {"blankets": 100}
            )

    def test_resource_types_are_allocated_independently(self):
        requests = [
            ShelterRequest(
                shelter_id="SHELTER-A",
                resource_type="blankets",
                urgency=5,
                required_quantity=20,
                available_quantity=0,
                affected_people=20,
                previous_allocations=0,
                distance_km=5,
            ),
            ShelterRequest(
                shelter_id="SHELTER-B",
                resource_type="food",
                urgency=4,
                required_quantity=10,
                available_quantity=0,
                affected_people=10,
                previous_allocations=0,
                distance_km=5,
            ),
        ]

        results = allocate_resources(
            requests,
            {
                "blankets": 20,
                "food": 10,
            }
        )

        allocations = {
            result["resource_type"]:
            result["allocated_quantity"]
            for result in results
        }

        self.assertEqual(allocations["blankets"], 20)
        self.assertEqual(allocations["food"], 10)

    # -------------------------------------------------
    # FAIRSHARE TESTS
    # -------------------------------------------------

    def test_underserved_shelter_gets_higher_fairness_score(self):

        requests = [
            ShelterRequest(
                shelter_id="SHELTER-LOW",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=10,
                distance_km=10,
            ),
            ShelterRequest(
                shelter_id="SHELTER-HIGH",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=80,
                distance_km=10,
            ),
        ]

        scores = calculate_fairness_scores(requests)

        self.assertGreater(
            scores[("SHELTER-LOW", "blankets")],
            scores[("SHELTER-HIGH", "blankets")],
        )

    def test_equal_historical_allocation_rates_get_equal_scores(self):

        requests = [
            ShelterRequest(
                shelter_id="SHELTER-A",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=20,
                distance_km=10,
            ),
            ShelterRequest(
                shelter_id="SHELTER-B",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=200,
                previous_allocations=40,
                distance_km=10,
            ),
        ]

        scores = calculate_fairness_scores(requests)

        self.assertEqual(
            scores[("SHELTER-A", "blankets")],
            100.0,
        )

        self.assertEqual(
            scores[("SHELTER-B", "blankets")],
            100.0,
        )

    def test_fairness_is_calculated_independently_per_resource(self):

        requests = [
            ShelterRequest(
                shelter_id="SHELTER-A",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=10,
                distance_km=10,
            ),
            ShelterRequest(
                shelter_id="SHELTER-B",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=80,
                distance_km=10,
            ),
            ShelterRequest(
                shelter_id="SHELTER-C",
                resource_type="food",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=100,
                previous_allocations=50,
                distance_km=10,
            ),
        ]

        scores = calculate_fairness_scores(requests)

        self.assertEqual(
            scores[("SHELTER-C", "food")],
            100.0,
        )

        self.assertEqual(
            scores[("SHELTER-A", "blankets")],
            100.0,
        )

        self.assertEqual(
            scores[("SHELTER-B", "blankets")],
            0.0,
        )

    def test_fairness_factor_affects_priority_score(self):

        low_history = calculate_priority(
            self.request,
            fairness_score=100,
        )

        high_history = calculate_priority(
            self.request,
            fairness_score=0,
        )

        self.assertGreater(
            low_history["priority_score"],
            high_history["priority_score"],
        )

        self.assertEqual(
            low_history["factor_scores"]["fairness"],
            100.0,
        )

        self.assertEqual(
            high_history["factor_scores"]["fairness"],
            0.0,
        )

    def test_fairness_scores_stay_between_zero_and_hundred(self):

        requests = [
            ShelterRequest(
                shelter_id="SHELTER-A",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=10,
                previous_allocations=0,
                distance_km=10,
            ),
            ShelterRequest(
                shelter_id="SHELTER-B",
                resource_type="blankets",
                urgency=4,
                required_quantity=100,
                available_quantity=0,
                affected_people=10,
                previous_allocations=1000,
                distance_km=10,
            ),
        ]

        scores = calculate_fairness_scores(requests)

        for score in scores.values():
            self.assertGreaterEqual(score, 0)
            self.assertLessEqual(score, 100)


if __name__ == "__main__":
    unittest.main()
