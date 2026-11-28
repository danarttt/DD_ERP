import sqlite3
from contextlib import closing

from helpers import AppTestCase

CLOSED = b"A won deal is closed and cannot be changed."


class DealsTest(AppTestCase):
    def setUp(self):
        super().setUp()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO customers (name, company) VALUES ('Marta Lind', 'FixPoint')")
            db.execute("INSERT INTO customers (name) VALUES ('Tom Reyes')")

    def add_deal(self, title="Battery restock", amount="1800", customer_id=1):
        response = self.client.post(
            "/deals", data={"customer_id": customer_id, "title": title, "amount": amount}
        )
        self.assertEqual(response.status_code, 303)
        return int(response.headers["Location"].rsplit("/", 1)[1])

    def add_part(self, sku, name, stock):
        self.assertEqual(self.client.post("/parts", data={"sku": sku, "name": name}).status_code, 303)
        part_id = self.query("SELECT id FROM parts WHERE sku = ?", (sku.upper(),))[0][0]
        if stock:
            received = self.client.post(
                "/movements", data={"part_id": part_id, "direction": "in", "quantity": stock}
            )
            self.assertEqual(received.status_code, 303)
        return part_id

    def add_item(self, deal_id, part_id, quantity):
        return self.client.post(
            f"/deals/{deal_id}/items", data={"part_id": part_id, "quantity": quantity}
        )

    def move(self, deal_id, stage, **extra):
        return self.client.post(f"/deals/{deal_id}/stage", data={"stage": stage, **extra})

    def stage(self, deal_id):
        return self.query("SELECT stage FROM deals WHERE id = ?", (deal_id,))[0][0]

    def stock(self):
        return dict(self.query("SELECT sku, stock FROM parts"))

    def deal_movements(self):
        return self.query(
            "SELECT part_id, quantity, deal_id FROM movements WHERE deal_id IS NOT NULL ORDER BY id"
        )

    def snapshot(self):
        return (
            self.query("SELECT customer_id, title, amount, stage FROM deals ORDER BY id"),
            self.query("SELECT deal_id, part_id, quantity FROM deal_items ORDER BY id"),
            self.query("SELECT part_id, quantity, deal_id FROM movements ORDER BY id"),
            self.stock(),
        )

    def test_create_deal_opens_its_page(self):
        deal_id = self.add_deal(title="  Battery restock ")
        self.assertEqual(
            self.query("SELECT customer_id, title, amount, stage FROM deals"),
            [(1, "Battery restock", 1800, "lead")],
        )
        page = self.client.get(f"/deals/{deal_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"<title>Battery restock |", page.data)
        self.assertIn(b"Marta Lind", page.data)
        self.assertIn(b"$1,800", page.data)
        self.assertIn(b"No parts on this deal.", page.data)

    def test_amount_defaults_to_zero(self):
        self.add_deal(amount="")
        self.assertEqual(self.query("SELECT amount FROM deals"), [(0,)])

    def test_create_rejects_invalid_input(self):
        cases = [
            ({"customer_id": "", "title": "Deal", "amount": "5"}, b"Choose an existing customer."),
            ({"customer_id": "99", "title": "Deal", "amount": "5"}, b"Choose an existing customer."),
            ({"customer_id": "1", "title": "  ", "amount": "5"}, b"Enter a deal title."),
            ({"customer_id": "1", "title": "x" * 121, "amount": "5"}, b"within 120 characters"),
            ({"customer_id": "1", "title": "Deal", "amount": "-5"}, b"whole number from 0 to"),
            ({"customer_id": "1", "title": "Deal", "amount": "1.5"}, b"whole number from 0 to"),
            ({"customer_id": "1", "title": "Deal", "amount": "100000001"}, b"whole number from 0 to"),
        ]
        for data, message in cases:
            with self.subTest(data=data):
                response = self.client.post("/deals", data=data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.data)
        self.assertEqual(self.query("SELECT COUNT(*) FROM deals"), [(0,)])

    def test_rejected_form_keeps_what_was_typed(self):
        response = self.client.post(
            "/deals", data={"customer_id": "2", "title": "Covers, trial batch", "amount": "abc"}
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn(b'value="Covers, trial batch"', response.data)
        self.assertRegex(response.data.decode(), r'<option value="2" selected>\s*Tom Reyes')

    def test_board_groups_deals_by_stage(self):
        first = self.add_deal("Battery restock", "1800")
        self.add_deal("Camera modules", "200", customer_id=2)
        second = self.add_deal("Charging ports", "950")
        self.assertEqual(self.move(second, "qualified").status_code, 303)

        page = self.client.get("/deals")
        self.assertEqual(page.status_code, 200)
        text = page.data.decode()
        for label in ("Lead", "Qualified", "Proposal", "Won", "Lost"):
            self.assertIn(f'aria-label="{label}"', text)
        lead, qualified = text.split('aria-label="Qualified"')
        self.assertIn("Battery restock", lead)
        self.assertIn("Camera modules", lead)
        self.assertIn("$2,000", lead)
        self.assertIn("Move to Qualified", lead)
        self.assertIn(f'href="/deals/{first}"', lead)
        self.assertIn("Charging ports", qualified)
        self.assertIn("$950", qualified)
        self.assertIn("Move to Proposal", qualified)

    def test_list_view_shows_a_table(self):
        deal_id = self.add_deal()
        page = self.client.get("/deals?view=list")
        self.assertEqual(page.status_code, 200)
        text = page.data.decode()
        self.assertIn("<table>", text)
        self.assertNotIn('class="board"', text)
        self.assertIn(f'href="/deals/{deal_id}"', text)
        self.assertIn('href="/customers/1"', text)
        self.assertIn("stage-lead", text)

    def test_new_deal_form_preselects_customer(self):
        page = self.client.get("/deals?customer_id=2")
        self.assertRegex(page.data.decode(), r'<option value="2" selected>\s*Tom Reyes')

    def test_no_customers_shows_a_link_instead_of_the_form(self):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("DELETE FROM customers")
        page = self.client.get("/deals")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b'href="/customers"', page.data)
        self.assertNotIn(b'name="title"', page.data)

    def test_unknown_deal_is_not_found(self):
        self.assertEqual(self.client.get("/deals/99").status_code, 404)
        self.assertEqual(self.move(99, "qualified").status_code, 404)
        deal_id = self.add_deal()
        self.assertEqual(self.client.post(f"/deals/{deal_id}/items/7/delete").status_code, 404)

    def test_update_changes_the_fields(self):
        deal_id = self.add_deal()
        response = self.client.post(
            f"/deals/{deal_id}", data={"customer_id": "2", "title": "Monthly restock", "amount": "75"}
        )
        self.assertEqual(response.status_code, 303)
        self.assertEqual(
            self.query("SELECT customer_id, title, amount FROM deals"), [(2, "Monthly restock", 75)]
        )
        rejected = self.client.post(
            f"/deals/{deal_id}", data={"customer_id": "2", "title": "", "amount": "75"}
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.query("SELECT title FROM deals"), [("Monthly restock",)])

    def test_stage_moves(self):
        deal_id = self.add_deal()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("UPDATE deals SET updated_at = '2020-01-01 00:00:00'")

        moved = self.move(deal_id, "qualified")
        self.assertEqual(moved.status_code, 303)
        self.assertEqual(moved.headers["Location"], f"/deals/{deal_id}")
        self.assertEqual(self.stage(deal_id), "qualified")
        self.assertNotEqual(self.query("SELECT updated_at FROM deals")[0][0], "2020-01-01 00:00:00")

        page = self.client.get(f"/deals/{deal_id}").data.decode()
        for label in ("Move to Lead", "Move to Proposal", "Mark as won", "Mark as lost"):
            self.assertIn(label, page)
        self.assertNotIn("Move to Qualified", page)

        rejected = self.move(deal_id, "archived")
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b"Choose a stage from the list.", rejected.data)
        self.assertEqual(self.stage(deal_id), "qualified")

    def test_stage_move_returns_to_a_local_page_only(self):
        deal_id = self.add_deal()
        stay = self.move(deal_id, "qualified", next="/deals")
        self.assertEqual(stay.headers["Location"], "/deals")
        for target in ("//example.com", "https://example.com", "/\\example.com", "deals"):
            with self.subTest(target=target):
                away = self.move(deal_id, "proposal", next=target)
                self.assertEqual(away.headers["Location"], f"/deals/{deal_id}")

    def test_winning_issues_every_part_and_locks_the_deal(self):
        battery = self.add_part("bat-400", "Battery", 10)
        camera = self.add_part("cam-130", "Camera module", 4)
        deal_id = self.add_deal()
        self.assertEqual(self.add_item(deal_id, battery, 6).status_code, 303)
        self.assertEqual(self.add_item(deal_id, camera, 4).status_code, 303)

        won = self.move(deal_id, "won")
        self.assertEqual(won.status_code, 303)
        self.assertEqual(self.stage(deal_id), "won")
        self.assertEqual(self.stock(), {"BAT-400": 4, "CAM-130": 0})
        self.assertEqual(self.deal_movements(), [(battery, -6, deal_id), (camera, -4, deal_id)])

        page = self.client.get(f"/deals/{deal_id}")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"This deal is won and closed.", page.data)
        self.assertIn(b'href="/inventory/movements"', page.data)
        self.assertIn(b"-6", page.data)
        self.assertNotIn(b"<form action=\"/deals/", page.data)

    def test_winning_with_a_short_part_changes_nothing(self):
        battery = self.add_part("bat-400", "Battery", 10)
        camera = self.add_part("cam-130", "Camera module", 3)
        deal_id = self.add_deal()
        self.add_item(deal_id, battery, 6)
        self.add_item(deal_id, camera, 4)
        self.move(deal_id, "proposal")
        self.assertIn(b"Short by 1", self.client.get(f"/deals/{deal_id}").data)
        before = self.snapshot()

        rejected = self.move(deal_id, "won", next="/deals")
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b"Not enough CAM-130 in stock: 4 needed, 3 available.", rejected.data)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.stage(deal_id), "proposal")
        self.assertEqual(self.stock(), {"BAT-400": 10, "CAM-130": 3})
        self.assertEqual(self.deal_movements(), [])

    def test_won_deal_rejects_every_change(self):
        battery = self.add_part("bat-400", "Battery", 10)
        camera = self.add_part("cam-130", "Camera module", 4)
        deal_id = self.add_deal()
        self.add_item(deal_id, battery, 2)
        item_id = self.query("SELECT id FROM deal_items")[0][0]
        self.assertEqual(self.move(deal_id, "won").status_code, 303)
        before = self.snapshot()

        attempts = [
            self.client.post(
                f"/deals/{deal_id}", data={"customer_id": "2", "title": "Changed", "amount": "1"}
            ),
            self.add_item(deal_id, camera, 1),
            self.add_item(deal_id, battery, 5),
            self.client.post(f"/deals/{deal_id}/items/{item_id}/delete"),
            self.move(deal_id, "lead"),
            self.move(deal_id, "lost"),
            self.move(deal_id, "won"),
        ]
        for response in attempts:
            self.assertEqual(response.status_code, 400)
            self.assertIn(CLOSED, response.data)
        self.assertEqual(self.snapshot(), before)

    def test_adding_the_same_part_again_replaces_the_quantity(self):
        battery = self.add_part("bat-400", "Battery", 10)
        deal_id = self.add_deal()
        self.assertEqual(self.add_item(deal_id, battery, 3).status_code, 303)
        self.assertEqual(self.add_item(deal_id, battery, 8).status_code, 303)
        self.assertEqual(
            self.query("SELECT deal_id, part_id, quantity FROM deal_items"), [(deal_id, battery, 8)]
        )
        # Planning parts on a deal does not reserve or move stock.
        self.assertEqual(self.stock(), {"BAT-400": 10})

    def test_item_validation_and_removal(self):
        battery = self.add_part("bat-400", "Battery", 10)
        deal_id = self.add_deal()
        cases = [
            (99, 1, b"Choose an existing part."),
            ("", 1, b"Choose an existing part."),
            (battery, 0, b"Enter a whole quantity between 1 and 1,000,000."),
            (battery, 1000001, b"Enter a whole quantity between 1 and 1,000,000."),
            (battery, "two", b"Enter a whole quantity between 1 and 1,000,000."),
        ]
        for part_id, quantity, message in cases:
            with self.subTest(part_id=part_id, quantity=quantity):
                response = self.add_item(deal_id, part_id, quantity)
                self.assertEqual(response.status_code, 400)
                self.assertIn(message, response.data)
        self.assertEqual(self.query("SELECT COUNT(*) FROM deal_items"), [(0,)])

        self.add_item(deal_id, battery, 2)
        item_id = self.query("SELECT id FROM deal_items")[0][0]
        other = self.add_deal("Other deal")
        self.assertEqual(self.client.post(f"/deals/{other}/items/{item_id}/delete").status_code, 404)
        removed = self.client.post(f"/deals/{deal_id}/items/{item_id}/delete")
        self.assertEqual(removed.status_code, 303)
        self.assertEqual(self.query("SELECT COUNT(*) FROM deal_items"), [(0,)])

    def test_lost_deal_can_be_reopened(self):
        battery = self.add_part("bat-400", "Battery", 1)
        deal_id = self.add_deal()
        self.add_item(deal_id, battery, 5)
        self.assertEqual(self.move(deal_id, "lost").status_code, 303)
        self.assertEqual(self.stage(deal_id), "lost")
        self.assertEqual(self.stock(), {"BAT-400": 1})

        page = self.client.get(f"/deals/{deal_id}").data.decode()
        self.assertIn("Move to Lead", page)
        self.assertNotIn("Mark as won", page)
        self.assertNotIn("Short by", page)

        self.assertEqual(self.move(deal_id, "qualified").status_code, 303)
        self.assertEqual(self.stage(deal_id), "qualified")
        self.assertIn(b"Short by 4", self.client.get(f"/deals/{deal_id}").data)
