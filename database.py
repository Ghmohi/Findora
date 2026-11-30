import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_PATH = BASE_DIR / "findora.db"

ITEM_CATEGORIES = [
    "Electronics",
    "Books and Stationery",
    "Bags",
    "Clothing",
    "Accessories",
    "ID Cards",
    "Keys",
    "Water Bottles",
    "Other",
]

ITEM_TYPES = ["Lost", "Found"]

ITEM_STATUSES = [
    "Lost",
    "Found",
    "Claim Pending",
    "Recovered",
    "Closed",
]

CLAIM_STATUSES = [
    "Pending",
    "Approved",
    "Rejected",
]


def get_db():
    """Return a SQLite database connection with Row factory and foreign keys enabled."""
    db = sqlite3.connect(DATABASE_PATH)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def _ensure_column(db, table_name, column_name, column_def):
    """Safely add a column to an existing SQLite table if it does not already exist."""
    columns = {
        row["name"]
        for row in db.execute(f"PRAGMA table_info({table_name})").fetchall()
    }
    if column_name not in columns:
        db.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_def}")
        return True
    return False


def init_db():
    """Initialize required database tables, safe migrations, and indexes."""
    db = get_db()

    try:
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                role TEXT DEFAULT 'student'
            )
            """
        )

        # Safely migrate existing users table without removing existing records
        added_created_at = _ensure_column(db, "users", "created_at", "TEXT")
        _ensure_column(db, "users", "student_id", "TEXT")
        _ensure_column(db, "users", "department", "TEXT")
        if added_created_at:
            db.execute(
                "UPDATE users SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"
            )
        else:
            db.execute(
                "UPDATE users SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"
            )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                item_name TEXT NOT NULL,
                category TEXT NOT NULL,
                description TEXT NOT NULL,
                location TEXT NOT NULL,
                item_date TEXT NOT NULL,
                item_type TEXT NOT NULL CHECK (item_type IN ('Lost', 'Found')),
                image TEXT,
                status TEXT NOT NULL CHECK (
                    status IN ('Lost', 'Found', 'Claim Pending', 'Recovered', 'Closed')
                ),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS claims (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                item_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                description TEXT NOT NULL,
                identifying_details TEXT NOT NULL,
                verification_info TEXT,
                status TEXT NOT NULL DEFAULT 'Pending' CHECK (
                    status IN ('Pending', 'Approved', 'Rejected')
                ),
                admin_remarks TEXT,
                reviewed_by INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (item_id) REFERENCES items (id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE,
                FOREIGN KEY (reviewed_by) REFERENCES users (id) ON DELETE SET NULL,
                UNIQUE (item_id, user_id)
            )
            """
        )

        # Helpful indexes for search, filtering, and joins
        db.execute("CREATE INDEX IF NOT EXISTS idx_users_role ON users (role)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_items_user_id ON items (user_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_items_status ON items (status)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_items_type ON items (item_type)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_items_category ON items (category)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_items_created_at ON items (created_at)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_claims_item_id ON claims (item_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_claims_user_id ON claims (user_id)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_claims_status ON claims (status)")

        db.commit()

    finally:
        db.close()
