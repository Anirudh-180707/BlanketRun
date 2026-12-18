
"""
BlanketRun API v2.3.0

Features:
- Shelter request registration
- Central inventory management
- WNPE priority calculations
- Historical FairShare
- Transaction-safe allocation
- Admin allocation proposals
- Approval and rejection workflow
- Allocation and decision history
"""
import os
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.services.database import initialize_database, get_connection
from app.services.wnpe_engine import (
    ShelterRequest,
    calculate_priority,
    calculate_fairness_scores,
    allocate_resources,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="BlanketRun API",
    description="Intelligent Winter Relief Distribution Network",
    version="2.3.0",
    lifespan=lifespan,
)

frontend_origin = os.getenv(
    "FRONTEND_ORIGIN",
    "https://blanketrun-frontend.onrender.com",
).rstrip("/")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        frontend_origin,
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================================================
# SCHEMAS
# =====================================================

class ShelterRequestInput(BaseModel):
    shelter_id: str = Field(min_length=1, max_length=100)
    resource_type: str = Field(min_length=1, max_length=50)
    urgency: int = Field(ge=1, le=5)
    required_quantity: int = Field(gt=0)
    available_quantity: int = Field(ge=0)
    affected_people: int = Field(ge=0)
    previous_allocations: int = Field(ge=0)
    distance_km: float = Field(ge=0)


class InventoryInput(BaseModel):
    quantity: int = Field(ge=0)


class AllocationSettings(BaseModel):
    max_delivery_distance: float = Field(default=100, ge=0)


class ProposalDecisionInput(BaseModel):
    note: str = Field(default="", max_length=500)


# =====================================================
# SHARED HELPERS
# =====================================================

def convert_to_shelter_request(data: dict) -> ShelterRequest:
    return ShelterRequest(
        shelter_id=data["shelter_id"],
        resource_type=data["resource_type"],
        urgency=data["urgency"],
        required_quantity=data["required_quantity"],
        available_quantity=data["available_quantity"],
        affected_people=data["affected_people"],
        previous_allocations=data["previous_allocations"],
        distance_km=data["distance_km"],
    )


def load_historical_allocation_totals(connection) -> dict:
    rows = connection.execute("""
        SELECT
            shelter_id,
            resource_type,
            COALESCE(SUM(allocated_quantity), 0)
                AS historical_allocations
        FROM allocation_items
        GROUP BY shelter_id, resource_type
    """).fetchall()

    return {
        (row["shelter_id"], row["resource_type"]):
            int(row["historical_allocations"])
        for row in rows
    }


def effective_previous_allocations(request_data: dict, history_totals: dict) -> int:
    key = (
        request_data["shelter_id"],
        request_data["resource_type"],
    )
    stored_total = int(request_data.get("previous_allocations", 0))
    recorded_total = int(history_totals.get(key, 0))
    return max(stored_total, recorded_total)


def build_fairness_cohort(connection, candidate, history_totals):
    rows = connection.execute("""
        SELECT *
        FROM shelter_requests
        ORDER BY id
    """).fetchall()

    cohort_by_key = {}

    for row in rows:
        data = dict(row)
        data["previous_allocations"] = effective_previous_allocations(
            data,
            history_totals,
        )
        request = convert_to_shelter_request(data)
        key = (request.shelter_id, request.resource_type)
        cohort_by_key[key] = request

    candidate_key = (candidate.shelter_id, candidate.resource_type)
    cohort_by_key[candidate_key] = candidate
    return list(cohort_by_key.values())


def load_allocation_inputs(connection, max_delivery_distance):
    request_rows = connection.execute("""
        SELECT *
        FROM shelter_requests
        ORDER BY id
    """).fetchall()

    if not request_rows:
        raise HTTPException(400, "No shelter requests are registered yet.")

    history_totals = load_historical_allocation_totals(connection)
    requests = []

    for row in request_rows:
        data = dict(row)
        data["previous_allocations"] = effective_previous_allocations(
            data,
            history_totals,
        )
        requests.append(convert_to_shelter_request(data))

    inventory_rows = connection.execute("""
        SELECT resource_type, quantity
        FROM inventory
    """).fetchall()

    inventory = {
        row["resource_type"]: int(row["quantity"])
        for row in inventory_rows
    }

    if not inventory:
        raise HTTPException(400, "Central inventory is empty. Add stock first.")

    results = allocate_resources(
        requests=requests,
        inventory=inventory,
        max_delivery_distance=max_delivery_distance,
    )

    return requests, inventory, results


def save_allocation_run(connection, results, total_shelters):
    """Persist a previously validated allocation inside the caller's transaction."""
    total_allocated = sum(
        int(item["allocated_quantity"])
        for item in results
    )

    run_cursor = connection.execute("""
        INSERT INTO allocation_runs (total_shelters, total_allocated)
        VALUES (?, ?)
    """, (total_shelters, total_allocated))

    run_id = run_cursor.lastrowid

    for result in results:
        allocated = int(result["allocated_quantity"])

        if allocated > 0:
            inventory_update = connection.execute("""
                UPDATE inventory
                SET quantity = quantity - ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE resource_type = ?
                  AND quantity >= ?
            """, (
                allocated,
                result["resource_type"],
                allocated,
            ))

            if inventory_update.rowcount != 1:
                raise HTTPException(
                    409,
                    f"Insufficient or changed inventory for {result['resource_type']}.",
                )

            shelter_update = connection.execute("""
                UPDATE shelter_requests
                SET available_quantity = available_quantity + ?,
                    previous_allocations = previous_allocations + ?
                WHERE shelter_id = ?
                  AND resource_type = ?
                  AND required_quantity - available_quantity >= ?
            """, (
                allocated,
                allocated,
                result["shelter_id"],
                result["resource_type"],
                allocated,
            ))

            if shelter_update.rowcount != 1:
                raise HTTPException(
                    409,
                    f"Request changed or shortage is no longer sufficient for "
                    f"{result['shelter_id']}. Generate a new proposal.",
                )

        connection.execute("""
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
        """, (
            run_id,
            result["shelter_id"],
            result["resource_type"],
            result["priority_score"],
            result["requested_shortage"],
            allocated,
            result["remaining_shortage"],
            result["status"],
            result["explanation"],
        ))

    return run_id, total_allocated


def proposal_to_dict(row):
    proposal = dict(row)
    proposal["allocations"] = json.loads(proposal.pop("payload_json"))
    return proposal


# =====================================================
# ROOT AND HEALTH
# =====================================================

@app.get("/")
def root():
    return {
        "project": "BlanketRun",
        "message": "Winter Relief Distribution API is running.",
        "version": "2.3.0",
        "database": "SQLite",
        "intelligence": "Historical FairShare enabled",
        "approval_workflow": "Enabled",
        "docs": "/docs",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "BlanketRun API",
        "engine": "WNPE",
        "database": "connected",
        "fairness": "historical allocation intelligence enabled",
        "approval_workflow": "enabled",
    }


# =====================================================
# SHELTER REQUESTS
# =====================================================

@app.post("/api/requests")
def create_shelter_request(data: ShelterRequestInput):
    request_data = data.model_dump()
    request_data["shelter_id"] = request_data["shelter_id"].strip()
    request_data["resource_type"] = request_data["resource_type"].strip().lower()

    if not request_data["shelter_id"]:
        raise HTTPException(400, "Shelter ID cannot be empty.")
    if not request_data["resource_type"]:
        raise HTTPException(400, "Resource type cannot be empty.")

    connection = get_connection()
    try:
        existing = connection.execute("""
            SELECT id FROM shelter_requests WHERE shelter_id = ?
        """, (request_data["shelter_id"],)).fetchone()

        if existing:
            raise HTTPException(
                409,
                "This shelter already has a registered request.",
            )

        cursor = connection.execute("""
            INSERT INTO shelter_requests (
                shelter_id, resource_type, urgency,
                required_quantity, available_quantity,
                affected_people, previous_allocations, distance_km
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            request_data["shelter_id"],
            request_data["resource_type"],
            request_data["urgency"],
            request_data["required_quantity"],
            request_data["available_quantity"],
            request_data["affected_people"],
            request_data["previous_allocations"],
            request_data["distance_km"],
        ))
        connection.commit()

        return {
            "success": True,
            "message": "Shelter request registered successfully.",
            "request_id": cursor.lastrowid,
            "shelter": request_data,
        }
    finally:
        connection.close()


@app.get("/api/requests")
def get_shelter_requests():
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT * FROM shelter_requests ORDER BY created_at DESC
        """).fetchall()
        return {
            "success": True,
            "total": len(rows),
            "requests": [dict(row) for row in rows],
        }
    finally:
        connection.close()


# =====================================================
# INVENTORY
# =====================================================

@app.get("/api/inventory")
def get_inventory():
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT * FROM inventory ORDER BY resource_type
        """).fetchall()
        return {
            "success": True,
            "inventory": [dict(row) for row in rows],
        }
    finally:
        connection.close()


@app.put("/api/inventory/{resource_type}")
def update_inventory(resource_type: str, data: InventoryInput):
    resource_type = resource_type.strip().lower()
    if not resource_type:
        raise HTTPException(400, "Resource type cannot be empty.")

    connection = get_connection()
    try:
        connection.execute("""
            INSERT INTO inventory (resource_type, quantity)
            VALUES (?, ?)
            ON CONFLICT(resource_type)
            DO UPDATE SET
                quantity = excluded.quantity,
                updated_at = CURRENT_TIMESTAMP
        """, (resource_type, data.quantity))
        connection.commit()

        return {
            "success": True,
            "message": "Inventory updated successfully.",
            "resource_type": resource_type,
            "quantity": data.quantity,
        }
    finally:
        connection.close()


# =====================================================
# PRIORITY CALCULATION
# =====================================================

@app.post("/api/requests/priority")
def calculate_shelter_priority(data: ShelterRequestInput):
    connection = get_connection()
    try:
        request_data = data.model_dump()
        request_data["shelter_id"] = request_data["shelter_id"].strip()
        request_data["resource_type"] = request_data["resource_type"].strip().lower()

        history_totals = load_historical_allocation_totals(connection)
        request_data["previous_allocations"] = effective_previous_allocations(
            request_data,
            history_totals,
        )

        candidate = convert_to_shelter_request(request_data)
        cohort = build_fairness_cohort(connection, candidate, history_totals)
        fairness_scores = calculate_fairness_scores(cohort)
        candidate_key = (candidate.shelter_id, candidate.resource_type)

        max_people = max(
            (item.affected_people for item in cohort),
            default=1,
        )
        max_shortage = max(
            (
                max(0, item.required_quantity - item.available_quantity)
                for item in cohort
            ),
            default=1,
        )

        result = calculate_priority(
            request=candidate,
            max_people=max(max_people, candidate.affected_people, 1),
            max_distance=100,
            max_shortage=max(max_shortage, 1),
            fairness_score=fairness_scores[candidate_key],
        )
        result["historical_allocations"] = request_data["previous_allocations"]

        return {"success": True, "result": result}
    except ValueError as error:
        raise HTTPException(400, str(error))
    finally:
        connection.close()


# =====================================================
# FAIRNESS OVERVIEW
# =====================================================

@app.get("/api/fairness/overview")
def get_fairness_overview():
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT * FROM shelter_requests ORDER BY shelter_id
        """).fetchall()

        history_totals = load_historical_allocation_totals(connection)
        requests = []

        for row in rows:
            data = dict(row)
            data["previous_allocations"] = effective_previous_allocations(
                data,
                history_totals,
            )
            requests.append(convert_to_shelter_request(data))

        scores = calculate_fairness_scores(requests)
        overview = []

        for request in requests:
            key = (request.shelter_id, request.resource_type)
            overview.append({
                "shelter_id": request.shelter_id,
                "resource_type": request.resource_type,
                "affected_people": request.affected_people,
                "historical_allocations": request.previous_allocations,
                "historical_allocation_per_person": round(
                    request.previous_allocations / max(1, request.affected_people),
                    4,
                ),
                "fairness_score": scores[key],
            })

        return {
            "success": True,
            "total_shelters": len(overview),
            "method": (
                "Historical allocation per affected person, normalised "
                "independently for each resource."
            ),
            "fairness": overview,
        }
    finally:
        connection.close()


# =====================================================
# ADMIN PROPOSAL WORKFLOW
# =====================================================

@app.post("/api/allocations/proposals")
def create_allocation_proposal(
    settings: AllocationSettings = AllocationSettings(),
):
    """Calculate a recommendation. This endpoint never changes inventory."""
    connection = get_connection()

    try:
        # Keep the input snapshot consistent while proposal is calculated.
        connection.execute("BEGIN IMMEDIATE")

        requests, inventory, results = load_allocation_inputs(
            connection,
            settings.max_delivery_distance,
        )

        payload = json.dumps(results)
        proposed_quantity = sum(
            int(item["allocated_quantity"])
            for item in results
        )

        cursor = connection.execute("""
            INSERT INTO allocation_proposals (
                status,
                payload_json,
                total_shelters,
                proposed_quantity
            )
            VALUES ('PENDING', ?, ?, ?)
        """, (
            payload,
            len(requests),
            proposed_quantity,
        ))

        proposal_id = cursor.lastrowid
        connection.commit()

        return {
            "success": True,
            "message": "Allocation proposal generated. No inventory was deducted.",
            "proposal_id": proposal_id,
            "status": "PENDING",
            "total_shelters": len(requests),
            "proposed_quantity": proposed_quantity,
            "allocations": results,
        }

    except HTTPException:
        connection.rollback()
        raise
    except ValueError as error:
        connection.rollback()
        raise HTTPException(400, str(error))
    except Exception as error:
        connection.rollback()
        raise HTTPException(500, f"Could not generate proposal: {error}")
    finally:
        connection.close()


@app.get("/api/allocations/proposals")
def list_allocation_proposals(status: str | None = None):
    connection = get_connection()
    try:
        if status:
            normalized_status = status.strip().upper()
            if normalized_status not in {"PENDING", "APPROVED", "REJECTED"}:
                raise HTTPException(400, "Invalid proposal status.")

            rows = connection.execute("""
                SELECT * FROM allocation_proposals
                WHERE status = ?
                ORDER BY id DESC
            """, (normalized_status,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT * FROM allocation_proposals
                ORDER BY id DESC
            """).fetchall()

        return {
            "success": True,
            "total": len(rows),
            "proposals": [proposal_to_dict(row) for row in rows],
        }
    finally:
        connection.close()


@app.get("/api/allocations/proposals/{proposal_id}")
def get_allocation_proposal(proposal_id: int):
    connection = get_connection()
    try:
        row = connection.execute("""
            SELECT * FROM allocation_proposals WHERE id = ?
        """, (proposal_id,)).fetchone()

        if not row:
            raise HTTPException(404, "Allocation proposal not found.")

        return {"success": True, "proposal": proposal_to_dict(row)}
    finally:
        connection.close()


@app.post("/api/allocations/proposals/{proposal_id}/approve")
def approve_allocation_proposal(
    proposal_id: int,
    decision: ProposalDecisionInput = ProposalDecisionInput(),
):
    """Approve exactly once, revalidate current needs and stock, then commit."""
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        proposal = connection.execute("""
            SELECT * FROM allocation_proposals WHERE id = ?
        """, (proposal_id,)).fetchone()

        if not proposal:
            raise HTTPException(404, "Allocation proposal not found.")

        if proposal["status"] != "PENDING":
            raise HTTPException(
                409,
                f"Proposal is already {proposal['status'].lower()}.",
            )

        results = json.loads(proposal["payload_json"])

        # Verify all proposed quantities against current inventory before
        # making any changes. The write lock prevents competing allocations.
        totals_by_resource = {}
        for item in results:
            resource = item["resource_type"]
            totals_by_resource[resource] = (
                totals_by_resource.get(resource, 0)
                + int(item["allocated_quantity"])
            )

        for resource, proposed in totals_by_resource.items():
            current = connection.execute("""
                SELECT quantity FROM inventory WHERE resource_type = ?
            """, (resource,)).fetchone()

            current_quantity = int(current["quantity"]) if current else 0

            if current_quantity < proposed:
                raise HTTPException(
                    409,
                    f"Proposal is stale: {resource} inventory is now "
                    f"{current_quantity}, but {proposed} was proposed. "
                    "Generate a new proposal.",
                )

        # Validate every shelter request still exists and has enough shortage.
        for item in results:
            allocated = int(item["allocated_quantity"])
            if allocated <= 0:
                continue

            shelter = connection.execute("""
                SELECT required_quantity, available_quantity
                FROM shelter_requests
                WHERE shelter_id = ? AND resource_type = ?
            """, (
                item["shelter_id"],
                item["resource_type"],
            )).fetchone()

            if not shelter:
                raise HTTPException(
                    409,
                    f"Request for {item['shelter_id']} no longer exists.",
                )

            current_shortage = max(
                0,
                int(shelter["required_quantity"])
                - int(shelter["available_quantity"]),
            )

            if current_shortage < allocated:
                raise HTTPException(
                    409,
                    f"Proposal is stale: shortage for {item['shelter_id']} "
                    "has changed. Generate a new proposal.",
                )

        run_id, total_allocated = save_allocation_run(
            connection,
            results,
            int(proposal["total_shelters"]),
        )

        update = connection.execute("""
            UPDATE allocation_proposals
            SET status = 'APPROVED',
                decided_at = CURRENT_TIMESTAMP,
                decision_note = ?,
                allocation_run_id = ?
            WHERE id = ? AND status = 'PENDING'
        """, (
            decision.note.strip(),
            run_id,
            proposal_id,
        ))

        if update.rowcount != 1:
            raise HTTPException(409, "Proposal was already decided.")

        connection.commit()

        return {
            "success": True,
            "message": "Proposal approved. Allocation committed successfully.",
            "proposal_id": proposal_id,
            "status": "APPROVED",
            "allocation_run_id": run_id,
            "total_allocated": total_allocated,
            "decision_note": decision.note.strip(),
        }

    except HTTPException:
        connection.rollback()
        raise
    except Exception as error:
        connection.rollback()
        raise HTTPException(500, f"Approval failed: {error}")
    finally:
        connection.close()


@app.post("/api/allocations/proposals/{proposal_id}/reject")
def reject_allocation_proposal(
    proposal_id: int,
    decision: ProposalDecisionInput = ProposalDecisionInput(),
):
    """Reject a pending proposal without changing stock."""
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        proposal = connection.execute("""
            SELECT status FROM allocation_proposals WHERE id = ?
        """, (proposal_id,)).fetchone()

        if not proposal:
            raise HTTPException(404, "Allocation proposal not found.")

        if proposal["status"] != "PENDING":
            raise HTTPException(
                409,
                f"Proposal is already {proposal['status'].lower()}.",
            )

        update = connection.execute("""
            UPDATE allocation_proposals
            SET status = 'REJECTED',
                decided_at = CURRENT_TIMESTAMP,
                decision_note = ?
            WHERE id = ? AND status = 'PENDING'
        """, (decision.note.strip(), proposal_id))

        if update.rowcount != 1:
            raise HTTPException(409, "Proposal was already decided.")

        connection.commit()

        return {
            "success": True,
            "message": "Proposal rejected. Inventory was not changed.",
            "proposal_id": proposal_id,
            "status": "REJECTED",
            "decision_note": decision.note.strip(),
        }

    except HTTPException:
        connection.rollback()
        raise
    except Exception as error:
        connection.rollback()
        raise HTTPException(500, f"Rejection failed: {error}")
    finally:
        connection.close()


# =====================================================
# RETIRED DIRECT ALLOCATION ENDPOINT
# =====================================================

@app.post("/api/allocations/run")
def run_resource_allocation():
    """
    Retired endpoint.

    Resource distribution must be initiated through an allocation proposal
    and committed only after an explicit admin approval.
    """
    raise HTTPException(
        status_code=410,
        detail=(
            "Direct allocation is no longer supported. Generate an allocation "
            "proposal with POST /api/allocations/proposals, review it, and "
            "approve it with POST /api/allocations/proposals/{proposal_id}/approve."
        ),
    )


# =====================================================
# ALLOCATION HISTORY
# =====================================================

@app.get("/api/allocations/history")
def get_allocation_history():
    connection = get_connection()
    try:
        runs = connection.execute("""
            SELECT * FROM allocation_runs
            ORDER BY created_at DESC, id DESC
        """).fetchall()

        history = []
        for run in runs:
            items = connection.execute("""
                SELECT * FROM allocation_items
                WHERE run_id = ?
                ORDER BY id
            """, (run["id"],)).fetchall()

            history.append({
                "run": dict(run),
                "allocations": [dict(item) for item in items],
            })

        return {
            "success": True,
            "total_runs": len(history),
            "history": history,
        }
    finally:
        connection.close()
