
"""
BlanketRun Database Service

Persistent storage for shelter requests, inventory, allocation history,
and the admin approval workflow.
"""

import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"
DATABASE_PATH = DATA_DIR / "blanketrun.db"

DATABASE_TIMEOUT_SECONDS = 15


def get_connection():
    """Create a configured SQLite connection."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=DATABASE_TIMEOUT_SECONDS,
    )
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 15000")
    return connection


def initialize_database():
    """Create missing tables without deleting existing records."""
    connection = get_connection()

    try:
        connection.execute("PRAGMA journal_mode = WAL")
        cursor = connection.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS shelter_requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shelter_id TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                urgency INTEGER NOT NULL,
                required_quantity INTEGER NOT NULL,
                available_quantity INTEGER NOT NULL DEFAULT 0,
                affected_people INTEGER NOT NULL,
                previous_allocations INTEGER NOT NULL DEFAULT 0,
                distance_km REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resource_type TEXT NOT NULL UNIQUE,
                quantity INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS allocation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                total_shelters INTEGER NOT NULL,
                total_allocated INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS allocation_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                shelter_id TEXT NOT NULL,
                resource_type TEXT NOT NULL,
                priority_score REAL,
                requested_shortage INTEGER NOT NULL,
                allocated_quantity INTEGER NOT NULL,
                remaining_shortage INTEGER NOT NULL,
                status TEXT NOT NULL,
                explanation TEXT,
                FOREIGN KEY (run_id)
                    REFERENCES allocation_runs(id)
                    ON DELETE CASCADE
            )
        """)

        # New table: a proposal is only a recommendation until approved.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS allocation_proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                status TEXT NOT NULL DEFAULT 'PENDING'
                    CHECK (status IN ('PENDING', 'APPROVED', 'REJECTED')),
                payload_json TEXT NOT NULL,
                total_shelters INTEGER NOT NULL,
                proposed_quantity INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                decided_at TIMESTAMP,
                decision_note TEXT,
                allocation_run_id INTEGER,
                FOREIGN KEY (allocation_run_id)
                    REFERENCES allocation_runs(id)
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_shelter_requests_shelter
            ON shelter_requests(shelter_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_shelter_requests_resource
            ON shelter_requests(resource_type)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_allocation_items_run
            ON allocation_items(run_id)
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_allocation_proposals_status
            ON allocation_proposals(status, created_at)
        """)

        connection.commit()
        print("BlanketRun database initialized successfully.")
        print(f"Database location: {DATABASE_PATH}")

    finally:
        connection.close()


def execute_query(query, parameters=()):
    connection = get_connection()
    try:
        cursor = connection.execute(query, parameters)
        connection.commit()
        return cursor
    finally:
        connection.close()


def fetch_all(query, parameters=()):
    connection = get_connection()
    try:
        cursor = connection.execute(query, parameters)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        connection.close()


def fetch_one(query, parameters=()):
    connection = get_connection()
    try:
        cursor = connection.execute(query, parameters)
        row = cursor.fetchone()
        return dict(row) if row else None
    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
