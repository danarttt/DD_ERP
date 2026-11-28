import sqlite3
from contextlib import closing
from datetime import date, timedelta

from helpers import AppTestCase


class DashboardTest(AppTestCase):
    def insert(self, statements):
        with closing(sqlite3.connect(self.database)) as db, db:
            for sql, parameters in statements:
                db.execute(sql, parameters)

    def tile(self, page, label):
        """Return the value shown in the tile with this label."""
        tail = page.split(f'<span class="tile-label">{label}</span>')[1]
        return tail.split('<span class="tile-value">')[1].split("</span>")[0]

    def test_empty_dashboard_renders(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        page = response.get_data(as_text=True)
        for label in ("Parts in catalog", "Units on hand", "Low stock", "Customers",
                      "Open deals", "Open tasks"):
            with self.subTest(label=label):
                self.assertEqual(self.tile(page, label), "0")
        self.assertEqual(self.tile(page, "Won"), "$0")
        self.assertIn("No parts yet.", page)
        self.assertIn("No open tasks.", page)
        self.assertIn("No movements yet.", page)
        self.assertEqual(page.count('<span style="width: 0%"></span>'), 5)

    def test_dashboard_requires_sign_in(self):
        response = self.app.test_client().get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_numbers_reflect_parts_deals_and_tasks(self):
        today = date.today()
        yesterday = (today - timedelta(days=1)).isoformat()
        tomorrow = (today + timedelta(days=1)).isoformat()
        part = "INSERT INTO parts (sku, name, stock) VALUES (?, ?, ?)"
        deal = "INSERT INTO deals (customer_id, title, amount, stage) VALUES (?, ?, ?, ?)"
        task = "INSERT INTO tasks (title, due_date, customer_id, done) VALUES (?, ?, ?, ?)"
        self.insert([
            (part, ("SCR-01", "Phone screen", 12)),
            (part, ("BAT-01", "Battery", 5)),
            (part, ("CBL-01", "Cable", 0)),
            ("INSERT INTO movements (part_id, quantity) VALUES (1, 12)", ()),
            ("INSERT INTO customers (name) VALUES (?)", ("Marta Lind",)),
            ("INSERT INTO customers (name) VALUES (?)", ("Oleh Bondar",)),
            (deal, (1, "Screens", 1000, "lead")),
            (deal, (1, "Batteries", 500, "lead")),
            (deal, (2, "Cables", 3000, "proposal")),
            (deal, (2, "Repair kit", 750, "won")),
            (deal, (2, "Bulk order", 9000, "lost")),
            ("INSERT INTO movements (part_id, quantity, deal_id) VALUES (1, -2, 4)", ()),
            (task, ("Call Marta", yesterday, 1, 0)),
            (task, ("Order cables", tomorrow, None, 0)),
            (task, ("Tidy the shelf", None, None, 0)),
            (task, ("Old task", yesterday, None, 1)),
        ])
        page = self.client.get("/").get_data(as_text=True)

        self.assertEqual(self.tile(page, "Parts in catalog"), "3")
        self.assertEqual(self.tile(page, "Units on hand"), "17")
        self.assertEqual(self.tile(page, "Low stock"), "2")
        self.assertEqual(self.tile(page, "Customers"), "2")
        self.assertEqual(self.tile(page, "Open deals"), "3")
        self.assertIn("$4,500 in pipeline", page)
        self.assertEqual(self.tile(page, "Won"), "$750")
        self.assertEqual(self.tile(page, "Open tasks"), "3")
        self.assertIn("1 overdue", page)

        # Bars are scaled to the largest stage, which here is the lost one.
        self.assertIn('<span style="width: 17%"></span>', page)
        self.assertIn('<span style="width: 33%"></span>', page)
        self.assertIn('<span style="width: 100%"></span>', page)

        self.assertLess(page.index("0 left"), page.index("5 left"))
        self.assertNotIn("12 left", page)

        self.assertNotIn("Old task", page)
        self.assertLess(page.index("Call Marta"), page.index("Order cables"))
        self.assertLess(page.index("Order cables"), page.index("Tidy the shelf"))
        self.assertIn(f'overdue">{yesterday}<', page)
        self.assertNotIn(f'overdue">{tomorrow}<', page)
        self.assertIn('href="/customers/1"', page)
        self.assertIn('href="/deals/4">Deal #4</a>', page)

    def test_lists_stop_at_six_rows(self):
        statements = []
        for number in range(1, 9):
            statements.append(
                ("INSERT INTO parts (sku, name, stock) VALUES (?, ?, ?)",
                 (f"P-{number}", f"Part {number}", number % 3))
            )
            statements.append(("INSERT INTO movements (part_id, quantity) VALUES (?, 1)", (number,)))
            statements.append(("INSERT INTO tasks (title) VALUES (?)", (f"Task {number}",)))
        self.insert(statements)
        page = self.client.get("/").get_data(as_text=True)
        self.assertEqual(page.count(" left</span>"), 6)
        self.assertEqual(page.count("No date"), 6)
        self.assertEqual(page.count(">+1<"), 6)
