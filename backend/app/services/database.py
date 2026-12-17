
"""
BlanketRun Database Service

Uses SQLite to persist:
1. Shelter requests
2. Central inventory
3. Allocation history
"""

import sqlite3
from pathlib import Path


# Database location:
# BlanketRun/backend/data/blanketrun.db

BACKEND_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BACKEND_DIR / "data"
DATABASE_PATH = DATA_DIR / "blanketrun.db"

DATABASE_TIMEOUT_SECONDS = 15


def get_connection():
    """Create a configured SQLite database connection."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DATABASE_PATH,
        timeout=DATABASE_TIMEOUT_SECONDS,
    )

    connection.row_factory = sqlite3.Row

    # Enforce foreign-key constraints on this connection.
    connection.execute("PRAGMA foreign_keys = ON")

    # Wait for another transaction instead of failing immediately.
    connection.execute("PRAGMA busy_timeout = 15000")

    return connection


def initialize_database():
    """Create required tables and configure SQLite journaling."""

    connection = get_connection()

    try:
        # WAL improves concurrent read/write behaviour.
        connection.execute("PRAGMA journal_mode = WAL")

        cursor = connection.cursor()

        # -------------------------------------------------
        # TABLE 1: SHELTER REQUESTS
        # -------------------------------------------------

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

        # -------------------------------------------------
        # TABLE 2: CENTRAL INVENTORY
        # -------------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                resource_type TEXT NOT NULL UNIQUE,
                quantity INTEGER NOT NULL DEFAULT 0,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # -------------------------------------------------
        # TABLE 3: ALLOCATION RUNS
        # -------------------------------------------------

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS allocation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                total_shelters INTEGER NOT NULL,
                total_allocated INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # -------------------------------------------------
        # TABLE 4: INDIVIDUAL ALLOCATION RESULTS
        # -------------------------------------------------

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

        # Useful indexes for frequently accessed records.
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

        connection.commit()

        print("BlanketRun database initialized successfully.")
        print(f"Database location: {DATABASE_PATH}")

    finally:
        connection.close()


def execute_query(query, parameters=()):
    """Execute a database query and return its results."""

    connection = get_connection()

    try:
        cursor = connection.execute(query, parameters)
        connection.commit()
        return cursor

    finally:
        connection.close()


def fetch_all(query, parameters=()):
    """Fetch multiple database records."""

    connection = get_connection()

    try:
        cursor = connection.execute(query, parameters)
        return [dict(row) for row in cursor.fetchall()]

    finally:
        connection.close()


def fetch_one(query, parameters=()):
    """Fetch a single database record."""

    connection = get_connection()

    try:
        cursor = connection.execute(query, parameters)
        row = cursor.fetchone()
        return dict(row) if row else None

    finally:
        connection.close()


if __name__ == "__main__":
    initialize_database()
