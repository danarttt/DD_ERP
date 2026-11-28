import sqlite3
from pathlib import Path

from flask import current_app, g

SCHEMA = """
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS parts (
        id INTEGER PRIMARY KEY,
        sku TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        stock INTEGER NOT NULL DEFAULT 0 CHECK (stock >= 0)
    );
    CREATE TABLE IF NOT EXISTS customers (
        id INTEGER PRIMARY KEY,
        name TEXT NOT NULL,
        company TEXT NOT NULL DEFAULT '',
        email TEXT NOT NULL DEFAULT '',
        phone TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS deals (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers (id),
        title TEXT NOT NULL,
        amount INTEGER NOT NULL DEFAULT 0 CHECK (amount >= 0),
        stage TEXT NOT NULL DEFAULT 'lead'
            CHECK (stage IN ('lead', 'qualified', 'proposal', 'won', 'lost')),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS deal_items (
        id INTEGER PRIMARY KEY,
        deal_id INTEGER NOT NULL REFERENCES deals (id) ON DELETE CASCADE,
        part_id INTEGER NOT NULL REFERENCES parts (id),
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        UNIQUE (deal_id, part_id)
    );
    CREATE TABLE IF NOT EXISTS movements (
        id INTEGER PRIMARY KEY,
        part_id INTEGER NOT NULL REFERENCES parts (id),
        quantity INTEGER NOT NULL CHECK (quantity != 0),
        deal_id INTEGER REFERENCES deals (id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY,
        title TEXT NOT NULL,
        due_date TEXT,
        done INTEGER NOT NULL DEFAULT 0 CHECK (done IN (0, 1)),
        customer_id INTEGER REFERENCES customers (id),
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
    CREATE TABLE IF NOT EXISTS notes (
        id INTEGER PRIMARY KEY,
        customer_id INTEGER NOT NULL REFERENCES customers (id),
        author TEXT NOT NULL,
        body TEXT NOT NULL,
        created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    );
"""

DEFAULT_SETTINGS = {"company": "DD ERP", "currency": "$", "low_stock": "5"}


def open_database(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    with db:
        db.executescript(SCHEMA)
        # Databases created by the first version have no link from movements to deals.
        columns = {row["name"] for row in db.execute("PRAGMA table_info(movements)")}
        if "deal_id" not in columns:
            db.execute("ALTER TABLE movements ADD COLUMN deal_id INTEGER REFERENCES deals (id)")
    return db


def get_db():
    if "db" not in g:
        path = Path(current_app.config["DATABASE"])
        path.parent.mkdir(parents=True, exist_ok=True)
        g.db = open_database(path)
    return g.db


def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def get_settings(db):
    values = dict(DEFAULT_SETTINGS)
    values.update({row["key"]: row["value"] for row in db.execute("SELECT key, value FROM settings")})
    values["low_stock"] = int(values["low_stock"])
    return values


def save_settings(db, values):
    for key, value in values.items():
        db.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
