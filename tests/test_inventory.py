import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app import create_app


class InventoryTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.database = self.directory / "test.sqlite3"
        self.app = create_app({"TESTING": True, "DATABASE": self.database})
        self.client = self.app.test_client()

    def add_screen(self):
        return self.client.post("/parts", data={"sku": "scr-01", "name": "Phone screen"})

    def move(self, direction, quantity, part_id=1):
        return self.client.post(
            "/movements", data={"part_id": part_id, "direction": direction, "quantity": quantity}
        )

    def snapshot(self):
        with closing(sqlite3.connect(self.database)) as db:
            parts = db.execute("SELECT sku, name, stock FROM parts ORDER BY id").fetchall()
            movements = db.execute("SELECT part_id, quantity FROM movements ORDER BY id").fetchall()
        return parts, movements

    def seed(self, rows):
        source = self.directory / "parts.json"
        source.write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
        return self.app.test_cli_runner().invoke(args=["seed-demo", str(source)])

    def test_empty_inventory_renders(self):
        page = self.client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"No parts yet.", page.data)
        self.assertIn(b"No movements yet.", page.data)

    def test_create_part_normalizes_code_and_rejects_duplicate(self):
        self.assertEqual(self.add_screen().status_code, 303)
        duplicate = self.client.post("/parts", data={"sku": " SCR-01 ", "name": "Other screen"})
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn(b"already exists", duplicate.data)
        self.assertEqual(self.snapshot(), ([("SCR-01", "Phone screen", 0)], []))

    def test_receive_issue_reject_and_reload(self):
        self.assertEqual(self.add_screen().status_code, 303)
        self.assertEqual(self.move("in", 10).status_code, 303)
        self.assertEqual(self.move("out", 2).status_code, 303)
        rejected = self.move("out", 9)
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b"Insufficient stock. Available quantity: 8.", rejected.data)
        self.assertEqual(self.snapshot(), ([("SCR-01", "Phone screen", 8)], [(1, 10), (1, -2)]))

        restarted = create_app({"TESTING": True, "DATABASE": self.database}).test_client()
        page = restarted.get("/")
        self.assertIn(b'<td class="number">8</td>', page.data)
        self.assertIn(b">Received<", page.data)
        self.assertIn(b">Issued<", page.data)

    def test_invalid_movements_leave_stock_and_history_unchanged(self):
        self.add_screen()
        for direction, quantity, part_id in (
            ("in", 0, 1), ("in", -2, 1), ("out", "1.5", 1),
            ("in", 1_000_001, 1), ("other", 2, 1), ("in", 1, 999), ("in", 1, 2**63),
        ):
            with self.subTest(direction=direction, quantity=quantity, part_id=part_id):
                self.assertEqual(self.move(direction, quantity, part_id).status_code, 400)
        self.assertEqual(self.snapshot(), ([("SCR-01", "Phone screen", 0)], []))

    def test_quantity_and_part_must_be_plain_digits(self):
        self.add_screen()
        for quantity, part_id in (("1_0", 1), ("+5", 1), (" 5 ", 1), ("٥", 1), (5, " 1"), ("9" * 5000, 1)):
            with self.subTest(quantity=quantity, part_id=part_id):
                self.assertEqual(self.move("in", quantity, part_id).status_code, 400)
        self.assertEqual(self.snapshot(), ([("SCR-01", "Phone screen", 0)], []))

    def test_part_name_needs_visible_characters(self):
        response = self.client.post("/parts", data={"sku": "scr-02", "name": "​"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.snapshot(), ([], []))

    def test_bundled_demo_catalog_loads(self):
        source = Path(__file__).resolve().parent.parent / "demo_parts.json"
        result = self.app.test_cli_runner().invoke(args=["seed-demo", str(source)])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Added 4 part(s)", result.output)
        parts, movements = self.snapshot()
        self.assertEqual([stock for _, _, stock in parts], [12, 25, 6, 0])
        self.assertEqual(movements, [(1, 12), (2, 25), (3, 6)])

    def test_seed_reports_deeply_nested_json(self):
        source = self.directory / "deep.json"
        source.write_text("[" * 100_000, encoding="utf-8")
        result = self.app.test_cli_runner().invoke(args=["seed-demo", str(source)])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("nested too deeply", result.output)

    def test_seed_rerun_preserves_existing_stock(self):
        rows = [{"sku": "scr-01", "name": "Экран", "stock": 10}, {"sku": "CBL-01", "name": "Cable"}]
        result = self.seed(rows)
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(self.move("out", 2).status_code, 303)
        result = self.seed(rows)
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Skipped 2 existing part(s)", result.output)
        self.assertEqual(
            self.snapshot(), ([("SCR-01", "Экран", 8), ("CBL-01", "Cable", 0)], [(1, 10), (1, -2)])
        )

    def test_seed_rolls_back_when_later_row_is_invalid(self):
        result = self.seed([
            {"sku": "SCR-01", "name": "Phone screen", "stock": 10},
            {"sku": "scr-01", "name": "Other screen"},
        ])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("Row 2: Duplicate part code SCR-01.", result.output)
        self.assertEqual(self.snapshot(), ([], []))
