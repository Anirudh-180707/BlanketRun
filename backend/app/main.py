
"""
BlanketRun - Database Connected FastAPI Backend

Features:
1. Shelter request registration
2. Persistent shelter request storage
3. Central inventory management
4. Transaction-safe WNPE resource allocation
5. Allocation history
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.services.database import (
    initialize_database,
    get_connection,
)

from app.services.wnpe_engine import (
    ShelterRequest,
    calculate_priority,
    allocate_resources,
)


# =====================================================
# APPLICATION STARTUP
# =====================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    initialize_database()
    yield


app = FastAPI(
    title="BlanketRun API",
    description="Intelligent Winter Relief Distribution Network",
    version="2.1.0",
    lifespan=lifespan,
)


# =====================================================
# CORS CONFIGURATION
# =====================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =====================================================
# REQUEST SCHEMAS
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


# =====================================================
# CONVERSION HELPER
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


# =====================================================
# ROOT AND HEALTH ENDPOINTS
# =====================================================

@app.get("/")
def root():
    return {
        "project": "BlanketRun",
        "message": "Winter Relief Distribution API is running.",
        "version": "2.1.0",
        "database": "SQLite",
        "docs": "/docs",
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "service": "BlanketRun API",
        "engine": "WNPE",
        "database": "connected",
    }


# =====================================================
# SHELTER REQUEST ENDPOINTS
# =====================================================

@app.post("/api/requests")
def create_shelter_request(data: ShelterRequestInput):

    request_data = data.model_dump()

    request_data["shelter_id"] = request_data["shelter_id"].strip()
    request_data["resource_type"] = (
        request_data["resource_type"].strip().lower()
    )

    if not request_data["shelter_id"]:
        raise HTTPException(400, "Shelter ID cannot be empty.")

    if not request_data["resource_type"]:
        raise HTTPException(400, "Resource type cannot be empty.")

    connection = get_connection()

    try:
        # For now, retain the existing one-request-per-shelter rule.
        existing = connection.execute(
            """
            SELECT id FROM shelter_requests
            WHERE shelter_id = ?
            """,
            (request_data["shelter_id"],),
        ).fetchone()

        if existing:
            raise HTTPException(
                status_code=409,
                detail="This shelter already has a registered request.",
            )

        cursor = connection.execute(
            """
            INSERT INTO shelter_requests (
                shelter_id,
                resource_type,
                urgency,
                required_quantity,
                available_quantity,
                affected_people,
                previous_allocations,
                distance_km
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request_data["shelter_id"],
                request_data["resource_type"],
                request_data["urgency"],
                request_data["required_quantity"],
                request_data["available_quantity"],
                request_data["affected_people"],
                request_data["previous_allocations"],
                request_data["distance_km"],
            ),
        )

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
        rows = connection.execute(
            """
            SELECT * FROM shelter_requests
            ORDER BY created_at DESC
            """
        ).fetchall()

        return {
            "success": True,
            "total": len(rows),
            "requests": [dict(row) for row in rows],
        }

    finally:
        connection.close()


# =====================================================
# INVENTORY ENDPOINTS
# =====================================================

@app.get("/api/inventory")
def get_inventory():

    connection = get_connection()

    try:
        rows = connection.execute(
            """
            SELECT * FROM inventory
            ORDER BY resource_type
            """
        ).fetchall()

        return {
            "success": True,
            "inventory": [dict(row) for row in rows],
        }

    finally:
        connection.close()


@app.put("/api/inventory/{resource_type}")
def update_inventory(
    resource_type: str,
    data: InventoryInput,
):

    resource_type = resource_type.strip().lower()

    if not resource_type:
        raise HTTPException(400, "Resource type cannot be empty.")

    connection = get_connection()

    try:
        connection.execute(
            """
            INSERT INTO inventory (resource_type, quantity)
            VALUES (?, ?)
            ON CONFLICT(resource_type)
            DO UPDATE SET
                quantity = excluded.quantity,
                updated_at = CURRENT_TIMESTAMP
            """,
            (resource_type, data.quantity),
        )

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
# PRIORITY CALCULATION ENDPOINT
# =====================================================

@app.post("/api/requests/priority")
def calculate_shelter_priority(data: ShelterRequestInput):

    try:
        request = convert_to_shelter_request(
            data.model_dump()
        )

        connection = get_connection()

        try:
            maximums = connection.execute(
                """
                SELECT
                    MAX(affected_people) AS max_people,
                    MAX(required_quantity - available_quantity)
                        AS max_shortage
                FROM shelter_requests
                """
            ).fetchone()

        finally:
            connection.close()

        result = calculate_priority(
            request=request,
            max_people=max(
                maximums["max_people"] or 1,
                request.affected_people,
                1,
            ),
            max_distance=100,
            max_shortage=max(
                maximums["max_shortage"] or 1,
                request.required_quantity - request.available_quantity,
                1,
            ),
        )

        return {
            "success": True,
            "result": result,
        }

    except ValueError as error:
        raise HTTPException(400, str(error))


# =====================================================
# TRANSACTION-SAFE WNPE ALLOCATION
# =====================================================

@app.post("/api/allocations/run")
def run_resource_allocation(
    settings: AllocationSettings = AllocationSettings(),
):

    connection = get_connection()

    try:
        # Acquire the write lock BEFORE reading inventory or requests.
        # Another allocation run must wait for this transaction.
        connection.execute("BEGIN IMMEDIATE")

        # Read current shelter requests inside the transaction.
        request_rows = connection.execute(
            """
            SELECT * FROM shelter_requests
            ORDER BY id
            """
        ).fetchall()

        if not request_rows:
            raise HTTPException(
                status_code=400,
                detail="No shelter requests are registered yet.",
            )

        requests = [
            convert_to_shelter_request(dict(row))
            for row in request_rows
        ]

        # Read the latest inventory inside the same transaction.
        inventory_rows = connection.execute(
            """
            SELECT resource_type, quantity FROM inventory
            """
        ).fetchall()

        inventory = {
            row["resource_type"]: row["quantity"]
            for row in inventory_rows
        }

        if not inventory:
            raise HTTPException(
                status_code=400,
                detail="Central inventory is empty. Add stock first.",
            )

        # Calculate allocations while holding the write lock.
        results = allocate_resources(
            requests=requests,
            inventory=inventory,
            max_delivery_distance=settings.max_delivery_distance,
        )

        total_allocated = sum(
            item["allocated_quantity"]
            for item in results
        )

        # Create the allocation run.
        run_cursor = connection.execute(
            """
            INSERT INTO allocation_runs (
                total_shelters,
                total_allocated
            )
            VALUES (?, ?)
            """,
            (len(requests), total_allocated),
        )

        run_id = run_cursor.lastrowid

        for result in results:

            allocated = result["allocated_quantity"]

            # Deduct stock conditionally.
            # The database refuses to deduct more than is available.
            if allocated > 0:

                inventory_update = connection.execute(
                    """
                    UPDATE inventory
                    SET quantity = quantity - ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE resource_type = ?
                      AND quantity >= ?
                    """,
                    (
                        allocated,
                        result["resource_type"],
                        allocated,
                    ),
                )

                if inventory_update.rowcount != 1:
                    raise RuntimeError(
                        "Inventory changed or became insufficient "
                        f"for resource: {result['resource_type']}"
                    )

                # Update only the exact shelter/resource request.
                shelter_update = connection.execute(
                    """
                    UPDATE shelter_requests
                    SET available_quantity = available_quantity + ?,
                        previous_allocations = previous_allocations + ?
                    WHERE shelter_id = ?
                      AND resource_type = ?
                    """,
                    (
                        allocated,
                        allocated,
                        result["shelter_id"],
                        result["resource_type"],
                    ),
                )

                if shelter_update.rowcount != 1:
                    raise RuntimeError(
                        "Could not identify exactly one shelter request "
                        f"for {result['shelter_id']} "
                        f"and {result['resource_type']}."
                    )

            # Record every result, including zero allocations.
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
                    result["shelter_id"],
                    result["resource_type"],
                    result["priority_score"],
                    result["requested_shortage"],
                    allocated,
                    result["remaining_shortage"],
                    result["status"],
                    result["explanation"],
                ),
            )

        # Commit inventory, shelter updates and history together.
        connection.commit()

        return {
            "success": True,
            "run_id": run_id,
            "total_shelters": len(requests),
            "total_allocated": total_allocated,
            "allocations": results,
            "message": "Allocation completed and saved successfully.",
        }

    except HTTPException:
        connection.rollback()
        raise

    except Exception as error:
        connection.rollback()

        raise HTTPException(
            status_code=500,
            detail=f"Allocation failed: {str(error)}",
        )

    finally:
        connection.close()


# =====================================================
# ALLOCATION HISTORY
# =====================================================

@app.get("/api/allocations/history")
def get_allocation_history():

    connection = get_connection()

    try:
        runs = connection.execute(
            """
            SELECT * FROM allocation_runs
            ORDER BY created_at DESC, id DESC
            """
        ).fetchall()

        history = []

        for run in runs:

            items = connection.execute(
                """
                SELECT * FROM allocation_items
                WHERE run_id = ?
                ORDER BY id
                """,
                (run["id"],),
            ).fetchall()

            history.append({
                "run": dict(run),
                "allocations": [
                    dict(item) for item in items
                ],
            })

        return {
            "success": True,
            "total_runs": len(history),
            "history": history,
        }

    finally:
        connection.close()
