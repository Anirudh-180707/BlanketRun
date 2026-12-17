"""
BlanketRun Volunteer Delivery API

Creates delivery tasks from approved allocation proposals.
Supports exclusive volunteer claiming and delivery tracking.

DynamoDB ClaimLock:
- DynamoDB is the atomic claim authority.
- A conditional PutItem allows only one claim per delivery.
- SQLite remains the operational delivery/status store.
- If the SQLite claim update fails, the DynamoDB claim is compensated
  with a conditional delete.
- Volunteer identity is still client-supplied; authentication is required
  before production deployment.
"""

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.main import app
from app.services.database import get_connection, initialize_database
from app.services.dynamodb_claim_lock import (
    ClaimAlreadyExists,
    ClaimLockUnavailable,
    claim_delivery_in_dynamodb,
    release_delivery_claim,
)


# =========================================================
# DATABASE INITIALIZATION
# =========================================================

def initialize_delivery_database():
    """Create delivery tables without deleting existing data."""
    initialize_database()
    connection = get_connection()

    try:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS delivery_tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                allocation_item_id INTEGER NOT NULL UNIQUE,
                allocation_run_id INTEGER NOT NULL,
                shelter_id TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                affected_people INTEGER NOT NULL DEFAULT 0,

                status TEXT NOT NULL DEFAULT 'AVAILABLE'
                    CHECK(status IN (
                        'AVAILABLE',
                        'CLAIMED',
                        'IN_TRANSIT',
                        'DELIVERED'
                    )),

                volunteer_id TEXT,
                volunteer_name TEXT,
                volunteer_phone TEXT,

                claimed_at TEXT,
                picked_up_at TEXT,
                delivered_at TEXT,
                delivery_note TEXT,

                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (allocation_item_id)
                    REFERENCES allocation_items(id),

                FOREIGN KEY (allocation_run_id)
                    REFERENCES allocation_runs(id)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_delivery_tasks_status
            ON delivery_tasks(status)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_delivery_tasks_volunteer
            ON delivery_tasks(volunteer_id)
        """)

        connection.commit()
        print("BlanketRun delivery database initialized.")

    finally:
        connection.close()


initialize_delivery_database()


# =========================================================
# REQUEST MODELS
# =========================================================

class VolunteerClaimInput(BaseModel):
    volunteer_id: str = Field(min_length=1, max_length=100)
    volunteer_name: str = Field(min_length=1, max_length=100)
    volunteer_phone: str = Field(default="", max_length=30)


class DeliveryStatusInput(BaseModel):
    volunteer_id: str = Field(min_length=1, max_length=100)
    status: str
    note: str = Field(default="", max_length=500)


# =========================================================
# HELPERS
# =========================================================

def get_delivery_or_404(connection, delivery_id: int):
    row = connection.execute(
        "SELECT * FROM delivery_tasks WHERE id = ?",
        (delivery_id,),
    ).fetchone()

    if not row:
        raise HTTPException(404, "Delivery task not found.")

    return dict(row)


# =========================================================
# SYNCHRONIZE APPROVED ALLOCATIONS
# =========================================================

@app.post("/api/deliveries/sync")
def sync_approved_deliveries():
    """Create delivery tasks only from approved allocations."""
    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        approved_items = connection.execute("""
            SELECT
                ai.id AS allocation_item_id,
                ai.run_id AS allocation_run_id,
                ai.shelter_id,
                ai.resource_type,
                ai.allocated_quantity,
                sr.affected_people

            FROM allocation_items ai

            INNER JOIN allocation_proposals ap
                ON ap.allocation_run_id = ai.run_id

            LEFT JOIN shelter_requests sr
                ON sr.shelter_id = ai.shelter_id
                AND sr.resource_type = ai.resource_type

            WHERE ap.status = 'APPROVED'
              AND ai.allocated_quantity > 0

            ORDER BY ai.id
        """).fetchall()

        created_count = 0

        for item in approved_items:
            cursor = connection.execute("""
                INSERT OR IGNORE INTO delivery_tasks (
                    allocation_item_id,
                    allocation_run_id,
                    shelter_id,
                    resource_type,
                    quantity,
                    affected_people
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                item["allocation_item_id"],
                item["allocation_run_id"],
                item["shelter_id"],
                item["resource_type"],
                item["allocated_quantity"],
                item["affected_people"] or 0,
            ))

            created_count += cursor.rowcount

        total = connection.execute("""
            SELECT COUNT(*) AS total
            FROM delivery_tasks
        """).fetchone()["total"]

        connection.commit()

        return {
            "success": True,
            "message": "Approved allocations synchronized.",
            "eligible_allocation_items": len(approved_items),
            "new_delivery_tasks": created_count,
            "total_delivery_tasks": total,
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# =========================================================
# DELIVERY SUMMARY
# =========================================================

@app.get("/api/delivery-summary")
def delivery_summary():
    connection = get_connection()

    try:
        rows = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM delivery_tasks
            GROUP BY status
        """).fetchall()

        summary = {
            "AVAILABLE": 0,
            "CLAIMED": 0,
            "IN_TRANSIT": 0,
            "DELIVERED": 0,
        }

        for row in rows:
            summary[row["status"]] = row["total"]

        summary["TOTAL"] = sum(summary.values())

        delivered = connection.execute("""
            SELECT COALESCE(SUM(quantity), 0) AS quantity
            FROM delivery_tasks
            WHERE status = 'DELIVERED'
        """).fetchone()

        summary["DELIVERED_QUANTITY"] = delivered["quantity"]

        return {"success": True, "summary": summary}

    finally:
        connection.close()


# =========================================================
# LIST DELIVERY TASKS
# =========================================================

@app.get("/api/deliveries")
def list_deliveries(status: str | None = None):
    connection = get_connection()

    try:
        if status:
            normalized_status = status.strip().upper()
            allowed = {"AVAILABLE", "CLAIMED", "IN_TRANSIT", "DELIVERED"}

            if normalized_status not in allowed:
                raise HTTPException(400, "Invalid delivery status.")

            rows = connection.execute("""
                SELECT *
                FROM delivery_tasks
                WHERE status = ?
                ORDER BY id DESC
            """, (normalized_status,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT *
                FROM delivery_tasks
                ORDER BY id DESC
            """).fetchall()

        return {
            "success": True,
            "total": len(rows),
            "deliveries": [dict(row) for row in rows],
        }

    finally:
        connection.close()


# =========================================================
# GET DELIVERY DETAILS
# =========================================================

@app.get("/api/deliveries/{delivery_id}")
def get_delivery(delivery_id: int):
    connection = get_connection()

    try:
        return {
            "success": True,
            "delivery": get_delivery_or_404(connection, delivery_id),
        }

    finally:
        connection.close()


# =========================================================
# CLAIM DELIVERY — DYNAMODB CLAIMLOCK
# =========================================================

@app.post("/api/deliveries/{delivery_id}/claim")
def claim_delivery(delivery_id: int, data: VolunteerClaimInput):
    """
    Atomically claim a delivery using DynamoDB conditional PutItem.

    DynamoDB is the cross-instance lock authority. SQLite stores the
    application's delivery details and volunteer assignment.
    """
    volunteer_id = data.volunteer_id.strip()
    volunteer_name = data.volunteer_name.strip()
    volunteer_phone = data.volunteer_phone.strip()

    if not volunteer_id or not volunteer_name:
        raise HTTPException(
            422,
            "Volunteer ID and name cannot be blank.",
        )

    connection = get_connection()
    dynamodb_claim_created = False

    try:
        # Validate that this task exists and is currently available before
        # attempting to acquire the distributed claim lock.
        connection.execute("BEGIN IMMEDIATE")
        delivery = get_delivery_or_404(connection, delivery_id)

        if delivery["status"] != "AVAILABLE":
            raise HTTPException(
                409,
                "This delivery has already been claimed or completed.",
            )

        # The conditional DynamoDB write is the atomic cross-instance gate.
        try:
            claim_delivery_in_dynamodb(
                delivery_id=delivery_id,
                volunteer_id=volunteer_id,
                volunteer_name=volunteer_name,
                volunteer_phone=volunteer_phone,
            )
            dynamodb_claim_created = True
        except ClaimAlreadyExists:
            raise HTTPException(
                409,
                "Another volunteer has already claimed this delivery.",
            )
        except ClaimLockUnavailable as error:
            raise HTTPException(
                503,
                f"DynamoDB ClaimLock is unavailable: {error}",
            )

        cursor = connection.execute("""
            UPDATE delivery_tasks
            SET
                status = 'CLAIMED',
                volunteer_id = ?,
                volunteer_name = ?,
                volunteer_phone = ?,
                claimed_at = CURRENT_TIMESTAMP,
                updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
              AND status = 'AVAILABLE'
        """, (
            volunteer_id,
            volunteer_name,
            volunteer_phone,
            delivery_id,
        ))

        if cursor.rowcount != 1:
            raise HTTPException(
                409,
                "Delivery was claimed by another request.",
            )

        connection.commit()
        dynamodb_claim_created = False

        return {
            "success": True,
            "message": "Delivery successfully claimed using DynamoDB ClaimLock.",
            "claim_lock": "DynamoDB conditional write",
            "delivery": get_delivery_or_404(connection, delivery_id),
        }

    except Exception:
        connection.rollback()

        # Compensating action: if the distributed lock was acquired but
        # SQLite did not commit, release only the claim owned by this caller.
        if dynamodb_claim_created:
            try:
                release_delivery_claim(
                    delivery_id=delivery_id,
                    volunteer_id=volunteer_id,
                )
            except Exception:
                # Preserve the original failure. An orphaned lock is safer
                # than deleting a claim belonging to another volunteer.
                pass

        raise

    finally:
        connection.close()


# =========================================================
# UPDATE DELIVERY STATUS
# =========================================================

@app.post("/api/deliveries/{delivery_id}/status")
def update_delivery_status(delivery_id: int, data: DeliveryStatusInput):
    """
    Allowed transitions:
    CLAIMED -> IN_TRANSIT
    IN_TRANSIT -> DELIVERED
    """
    requested_status = data.status.strip().upper()

    if requested_status not in {"IN_TRANSIT", "DELIVERED"}:
        raise HTTPException(
            400,
            "Status must be IN_TRANSIT or DELIVERED.",
        )

    connection = get_connection()

    try:
        connection.execute("BEGIN IMMEDIATE")

        delivery = get_delivery_or_404(connection, delivery_id)

        if delivery["volunteer_id"] != data.volunteer_id.strip():
            raise HTTPException(
                403,
                "Only the assigned volunteer can update this delivery.",
            )

        current_status = delivery["status"]

        if current_status == "CLAIMED" and requested_status == "IN_TRANSIT":
            connection.execute("""
                UPDATE delivery_tasks
                SET
                    status = 'IN_TRANSIT',
                    picked_up_at = CURRENT_TIMESTAMP,
                    delivery_note = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                  AND status = 'CLAIMED'
            """, (data.note.strip(), delivery_id))

        elif current_status == "IN_TRANSIT" and requested_status == "DELIVERED":
            connection.execute("""
                UPDATE delivery_tasks
                SET
                    status = 'DELIVERED',
                    delivered_at = CURRENT_TIMESTAMP,
                    delivery_note = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                  AND status = 'IN_TRANSIT'
            """, (data.note.strip(), delivery_id))

        else:
            raise HTTPException(
                409,
                f"Cannot change delivery from {current_status} "
                f"to {requested_status}.",
            )

        connection.commit()

        return {
            "success": True,
            "message": f"Delivery status updated to {requested_status}.",
            "delivery": get_delivery_or_404(connection, delivery_id),
        }

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()
