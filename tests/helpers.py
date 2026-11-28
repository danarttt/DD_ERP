import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app import create_app


class AppTestCase(unittest.TestCase):
    """Starts the app on a temporary database with one signed-in user."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.database = self.directory / "test.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = self.app.test_client()
        self.sign_in(self.client)

    def sign_in(self, client, email="tester@example.com", name="Tester"):
        client.get("/login")  # creates the schema
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute(
                "INSERT OR IGNORE INTO users (email, name, password_hash) VALUES (?, ?, 'x')",
                (email, name),
            )
            user_id = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()[0]
        with client.session_transaction() as session:
            session["user_id"] = user_id
        return user_id

    def query(self, sql, parameters=()):
        with closing(sqlite3.connect(self.database)) as db:
            return db.execute(sql, parameters).fetchall()
