
"""
WNPE - Winter Need Priority Engine
Project: BlanketRun

Features:
1. Shelter request validation.
2. Supply shortage calculation.
3. Transparent priority scoring.
4. Resource-specific FairShare scoring.
5. Explainable allocation decisions.
6. Stock-safe resource allocation.
"""

from dataclasses import dataclass
from typing import Any


# =========================================================
# 1. PRIORITY WEIGHTS
# =========================================================

WEIGHTS = {
    "urgency": 0.30,
    "shortage": 0.25,
    "people_affected": 0.20,
    "fairness": 0.15,
    "distance": 0.10,
}


# =========================================================
# 2. SHELTER REQUEST DATA MODEL
# =========================================================

@dataclass
class ShelterRequest:
    shelter_id: str
    resource_type: str
    urgency: int
    required_quantity: int
    available_quantity: int
    affected_people: int
    previous_allocations: int
    distance_km: float


# =========================================================
# 3. REQUEST VALIDATION
# =========================================================

def validate_request(request: ShelterRequest) -> None:

    if not request.shelter_id.strip():
        raise ValueError("Shelter ID cannot be empty.")

    if not request.resource_type.strip():
        raise ValueError("Resource type cannot be empty.")

    if not 1 <= request.urgency <= 5:
        raise ValueError("Urgency must be between 1 and 5.")

    if request.required_quantity <= 0:
        raise ValueError("Required quantity must be positive.")

    if request.available_quantity < 0:
        raise ValueError("Available quantity cannot be negative.")

    if request.affected_people < 0:
        raise ValueError("Affected people cannot be negative.")

    if request.previous_allocations < 0:
        raise ValueError("Previous allocations cannot be negative.")

    if request.distance_km < 0:
        raise ValueError("Distance cannot be negative.")


# =========================================================
# 4. SHORTAGE CALCULATION
# =========================================================

def calculate_shortage(request: ShelterRequest) -> int:

    return max(
        0,
        request.required_quantity - request.available_quantity,
    )


# =========================================================
# 5. NORMALISATION
# =========================================================

def normalize(value: float, maximum: float) -> float:

    if maximum <= 0:
        return 0.0

    return min(
        100.0,
        max(0.0, (value / maximum) * 100),
    )


# =========================================================
# 6. FAIRSHARE SCORING
# =========================================================

def calculate_fairness_scores(
    requests: list[ShelterRequest],
) -> dict[tuple[str, str], float]:
    """
    Calculate fairness scores independently for each resource.

    Historical allocation rate:
        previous_allocations / max(1, affected_people)

    A lower historical allocation rate receives a higher
    fairness score.

    If all shelters have the same historical allocation rate,
    every shelter receives a fairness score of 100.

    Returns:
        Dictionary keyed by (shelter_id, resource_type).
    """

    grouped_requests = {}

    for request in requests:
        validate_request(request)

        resource_type = request.resource_type

        grouped_requests.setdefault(
            resource_type, []
        ).append(request)

    fairness_scores = {}

    for resource_type, resource_requests in grouped_requests.items():

        allocation_rates = {}

        for request in resource_requests:

            rate = (
                request.previous_allocations
                / max(1, request.affected_people)
            )

            allocation_rates[
                (request.shelter_id, resource_type)
            ] = rate

        minimum_rate = min(allocation_rates.values())
        maximum_rate = max(allocation_rates.values())

        rate_range = maximum_rate - minimum_rate

        for key, rate in allocation_rates.items():

            if rate_range == 0:
                score = 100.0

            else:
                score = (
                    (maximum_rate - rate)
                    / rate_range
                ) * 100

            fairness_scores[key] = round(score, 2)

    return fairness_scores


# =========================================================
# 7. PRIORITY FACTOR SCORING
# =========================================================

def calculate_factor_scores(
    request: ShelterRequest,
    max_people: int,
    max_distance: float,
    max_shortage: int,
    fairness_score: float = 100.0,
) -> dict[str, float]:

    validate_request(request)

    if not 0 <= fairness_score <= 100:
        raise ValueError(
            "Fairness score must be between 0 and 100."
        )

    # Factor 1: Urgency
    urgency_score = (
        (request.urgency - 1) / 4
    ) * 100

    # Factor 2: Supply shortage
    shortage = calculate_shortage(request)

    shortage_score = normalize(
        shortage,
        max_shortage,
    )

    # Factor 3: Number of people affected
    people_score = normalize(
        request.affected_people,
        max_people,
    )

    # Factor 4: FairShare
    fairness_score = float(fairness_score)

    # Factor 5: Delivery distance
    if max_distance <= 0:

        distance_score = (
            100.0 if request.distance_km == 0 else 0.0
        )

    else:

        distance_score = max(
            0.0,
            100 - (
                request.distance_km / max_distance
            ) * 100,
        )

    return {
        "urgency": round(urgency_score, 2),
        "shortage": round(shortage_score, 2),
        "people_affected": round(people_score, 2),
        "fairness": round(fairness_score, 2),
        "distance": round(distance_score, 2),
    }


# =========================================================
# 8. FINAL PRIORITY CALCULATION
# =========================================================

def calculate_priority(
    request: ShelterRequest,
    max_people: int = 100,
    max_distance: float = 100,
    max_shortage: int = 100,
    fairness_score: float = 100.0,
) -> dict[str, Any]:

    scores = calculate_factor_scores(
        request=request,
        max_people=max_people,
        max_distance=max_distance,
        max_shortage=max_shortage,
        fairness_score=fairness_score,
    )

    final_score = sum(
        scores[factor] * weight
        for factor, weight in WEIGHTS.items()
    )

    return {
        "shelter_id": request.shelter_id,
        "resource_type": request.resource_type,
        "priority_score": round(final_score, 2),
        "factor_scores": scores,
        "shortage": calculate_shortage(request),
    }


# =========================================================
# 9. PRIORITY EXPLANATION
# =========================================================

def explain_priority(result: dict[str, Any]) -> str:

    factors = result["factor_scores"]

    strongest_factor = max(
        factors,
        key=factors.get,
    )

    explanations = {
        "urgency": "high emergency urgency",
        "shortage": "a significant shortage of supplies",
        "people_affected": "a large number of affected people",
        "fairness": (
            "a relatively lower historical allocation "
            "per affected person"
        ),
        "distance": "a relatively short delivery distance",
    }

    return (
        f"{result['shelter_id']} received a priority score of "
        f"{result['priority_score']}/100. "
        f"The strongest contributing factor was "
        f"{explanations[strongest_factor]}."
    )


# =========================================================
# 10. RESOURCE ALLOCATION
# =========================================================

def allocate_resources(
    requests: list[ShelterRequest],
    inventory: dict[str, int],
    max_delivery_distance: float = 100,
) -> list[dict[str, Any]]:

    if max_delivery_distance < 0:
        raise ValueError(
            "Maximum delivery distance cannot be negative."
        )

    # Validate all requests and reject duplicate shelter IDs.
    seen_shelters = set()

    for request in requests:

        validate_request(request)

        if request.shelter_id in seen_shelters:
            raise ValueError(
                f"Duplicate shelter ID: {request.shelter_id}"
            )

        seen_shelters.add(request.shelter_id)

    # Validate central inventory.
    for resource, quantity in inventory.items():

        if quantity < 0:
            raise ValueError(
                f"Inventory for {resource} cannot be negative."
            )

    max_people = max(
        (r.affected_people for r in requests),
        default=1,
    )

    max_shortage = max(
        (calculate_shortage(r) for r in requests),
        default=1,
    )

    # Calculate resource-specific FairShare scores.
    fairness_scores = calculate_fairness_scores(requests)

    results = []
    eligible_by_resource = {}

    # Calculate priorities and separate eligible requests.
    for request in requests:

        shortage = calculate_shortage(request)

        if request.distance_km > max_delivery_distance:

            results.append({
                "shelter_id": request.shelter_id,
                "resource_type": request.resource_type,
                "priority_score": None,
                "requested_shortage": shortage,
                "allocated_quantity": 0,
                "remaining_shortage": shortage,
                "status": "MANUAL_REVIEW",
                "explanation": (
                    "Delivery distance exceeds the configured "
                    "automatic allocation limit."
                ),
            })

            continue

        fairness_score = fairness_scores[
            (request.shelter_id, request.resource_type)
        ]

        priority = calculate_priority(
            request,
            max_people=max_people,
            max_distance=max_delivery_distance,
            max_shortage=max_shortage,
            fairness_score=fairness_score,
        )

        if shortage == 0:

            results.append({
                "shelter_id": request.shelter_id,
                "resource_type": request.resource_type,
                "priority_score": priority["priority_score"],
                "requested_shortage": 0,
                "allocated_quantity": 0,
                "remaining_shortage": 0,
                "status": "NO_SHORTAGE",
                "explanation": (
                    "Shelter already has sufficient stock."
                ),
            })

            continue

        eligible_by_resource.setdefault(
            request.resource_type, []
        ).append({
            "request": request,
            "priority": priority,
        })

    # Allocate each resource independently.
    for resource_type, candidates in eligible_by_resource.items():

        candidates.sort(
            key=lambda item: (
                -item["priority"]["priority_score"],
                item["request"].shelter_id,
            )
        )

        remaining_stock = inventory.get(
            resource_type, 0
        )

        for candidate in candidates:

            request = candidate["request"]
            priority = candidate["priority"]

            shortage = calculate_shortage(request)

            allocated = min(
                shortage,
                remaining_stock,
            )

            remaining_stock -= allocated

            remaining_shortage = (
                shortage - allocated
            )

            if allocated == shortage:
                status = "FULLY_ALLOCATED"

            elif allocated > 0:
                status = "PARTIALLY_ALLOCATED"

            else:
                status = "WAITING_FOR_STOCK"

            results.append({
                "shelter_id": request.shelter_id,
                "resource_type": resource_type,
                "priority_score": priority["priority_score"],
                "requested_shortage": shortage,
                "allocated_quantity": allocated,
                "remaining_shortage": remaining_shortage,
                "status": status,
                "explanation": explain_priority(priority),
            })

    return results


# =========================================================
# 11. ALLOCATION REPORT
# =========================================================

def print_allocation_report(
    results: list[dict[str, Any]],
) -> None:

    print("\n" + "=" * 95)
    print("          BLANKETRUN - WINTER NEED PRIORITY ENGINE")
    print("=" * 95)

    print(
        f"{'Shelter':<16}"
        f"{'Resource':<13}"
        f"{'Priority':<12}"
        f"{'Allocated':<12}"
        f"{'Remaining':<12}"
        f"{'Status':<22}"
    )

    print("-" * 95)

    for result in results:

        score = result["priority_score"]

        score_display = (
            f"{score:.2f}"
            if score is not None
            else "N/A"
        )

        print(
            f"{result['shelter_id']:<16}"
            f"{result['resource_type']:<13}"
            f"{score_display:<12}"
            f"{result['allocated_quantity']:<12}"
            f"{result['remaining_shortage']:<12}"
            f"{result['status']:<22}"
        )

        print(
            f"  Explanation: {result['explanation']}"
        )

    print("=" * 95)


# =========================================================
# 12. SAMPLE EXECUTION
# =========================================================

def main() -> None:

    # Synthetic demonstration data.
    sample_requests = [

        ShelterRequest(
            shelter_id="SHELTER-001",
            resource_type="blankets",
            urgency=5,
            required_quantity=80,
            available_quantity=10,
            affected_people=65,
            previous_allocations=5,
            distance_km=8,
        ),

        ShelterRequest(
            shelter_id="SHELTER-002",
            resource_type="blankets",
            urgency=4,
            required_quantity=60,
            available_quantity=5,
            affected_people=45,
            previous_allocations=20,
            distance_km=15,
        ),

        ShelterRequest(
            shelter_id="SHELTER-003",
            resource_type="blankets",
            urgency=3,
            required_quantity=50,
            available_quantity=10,
            affected_people=30,
            previous_allocations=10,
            distance_km=25,
        ),
    ]

    inventory = {
        "blankets": 100,
    }

    results = allocate_resources(
        requests=sample_requests,
        inventory=inventory,
        max_delivery_distance=100,
    )

    print_allocation_report(results)


if __name__ == "__main__":
    main()
