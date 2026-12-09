"""SQLite database access shared by the orchestrator and all agents.

Run this file directly to create (or update) the database:

    .venv\\Scripts\\python.exe -m agents.common.db
"""

import sqlite3
from contextlib import closing
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "career.db"
SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def connect(db_path: Path = DEFAULT_DB_PATH) -> sqlite3.Connection:
    """Open a connection to the database, creating the folder if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["title"]
    conn.execute("PRAGMA foreign_keys = ON")  # SQLite does not enforce them by default
    return conn


# Columns added after a table was first created. "CREATE TABLE IF NOT EXISTS" does not
# change a table that already exists, so init_db() adds these if they are missing.
# Each column must also be in schema.sql (for new databases).
_ADDED_COLUMNS = [
    ("jobs", "prefilter_reasons", "TEXT"),
]


def init_db(conn: sqlite3.Connection) -> None:
    """Create every table from schema.sql and add missing columns. Safe to run more than once."""
    conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    for table, column, column_type in _ADDED_COLUMNS:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")
    conn.commit()


def list_tables(conn: sqlite3.Connection) -> list[str]:
    """Return the names of the tables in the database."""
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    ).fetchall()
    return [row["name"] for row in rows]


if __name__ == "__main__":
    with closing(connect()) as connection:
        init_db(connection)
        print(f"Database ready: {DEFAULT_DB_PATH}")
        print("Tables:", ", ".join(list_tables(connection)))
