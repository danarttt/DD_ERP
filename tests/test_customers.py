import sqlite3
from contextlib import closing

from helpers import AppTestCase


class CustomersTest(AppTestCase):
    def add(self, **fields):
        data = {"name": "Marta Lind", "company": "FixPoint Repairs",
                "email": "marta@fixpoint.example", "phone": "+1 (555) 010-1"}
        data.update(fields)
        return self.client.post("/customers", data=data)

    def customers(self):
        return self.query("SELECT name, company, email, phone FROM customers ORDER BY id")

    def test_empty_list_renders(self):
        page = self.client.get("/customers")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"No customers yet.", page.data)

    def test_create_redirects_to_the_new_customer(self):
        created = self.add(name="  Marta Lind ")
        self.assertEqual(created.status_code, 303)
        self.assertEqual(created.headers["Location"], "/customers/1")
        self.assertEqual(
            self.customers(),
            [("Marta Lind", "FixPoint Repairs", "marta@fixpoint.example", "+1 (555) 010-1")],
        )
        page = self.client.get("/customers/1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"<title>Marta Lind |", page.data)
        self.assertIn(b"Customer added.", page.data)

    def test_only_the_name_is_required(self):
        self.assertEqual(self.add(company="", email="", phone="").status_code, 303)
        self.assertEqual(self.customers(), [("Marta Lind", "", "", "")])

    def test_invalid_input_is_rejected_and_kept_in_the_form(self):
        cases = [
            ({"name": " "}, b"Enter a customer name."),
            ({"name": "x" * 101}, b"within 100 characters"),
            ({"email": "marta.example"}, b"Enter an email address"),
            ({"email": "marta @fixpoint.example"}, b"Enter an email address"),
            ({"phone": "555-CALL"}, b"Use only digits"),
            ({"phone": "+-()"}, b"Use only digits"),
        ]
        for fields, message in cases:
            with self.subTest(fields=fields):
                rejected = self.add(company="Kept Company", **fields)
                self.assertEqual(rejected.status_code, 400)
                self.assertIn(message, rejected.data)
                self.assertIn(b'value="Kept Company"', rejected.data)
        self.assertEqual(self.customers(), [])

    def test_search_matches_name_company_and_email(self):
        self.add()
        self.add(name="Oleh Bondar", company="Bondar Mobile Service", email="oleh@bondar.example")
        self.add(name="Олена Шевченко", company="", email="")
        for search, found, hidden in [
            ("marta", b"Marta Lind", b"Oleh Bondar"),
            ("MOBILE", b"Oleh Bondar", b"Marta Lind"),
            ("fixpoint.example", b"Marta Lind", b"Oleh Bondar"),
            ("олена", "Олена Шевченко".encode(), b"Marta Lind"),
        ]:
            with self.subTest(search=search):
                page = self.client.get("/customers", query_string={"q": search})
                self.assertEqual(page.status_code, 200)
                self.assertIn(found, page.data)
                self.assertNotIn(hidden, page.data)
        page = self.client.get("/customers?q=nobody")
        self.assertIn(b"No customers match", page.data)
        self.assertIn(b"3 customers", page.data)

    def test_list_counts_open_deals_only(self):
        self.add()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.executemany(
                "INSERT INTO deals (customer_id, title, amount, stage) VALUES (1, ?, 100, ?)",
                [("Batteries", "lead"), ("Screens", "proposal"), ("Covers", "won")],
            )
        page = self.client.get("/customers")
        self.assertIn(b'<td class="number">2</td>', page.data)

    def test_detail_lists_deals_and_tasks(self):
        self.add()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO deals (customer_id, title, amount, stage) "
                       "VALUES (1, 'Battery restock', 1800, 'proposal')")
            db.execute("INSERT INTO tasks (title, due_date, customer_id) "
                       "VALUES ('Send the quote', '2000-01-01', 1)")
        page = self.client.get("/customers/1")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Battery restock", page.data)
        self.assertIn(b"$1,800", page.data)
        self.assertIn(b"Proposal", page.data)
        self.assertIn(b"Send the quote", page.data)
        self.assertIn(b"overdue", page.data)
        self.assertIn(b'href="/deals?customer_id=1"', page.data)

    def test_update_saves_changes(self):
        self.add()
        updated = self.client.post("/customers/1", data={
            "name": "Marta Lindqvist", "company": "", "email": "m@fixpoint.example", "phone": "",
        })
        self.assertEqual(updated.status_code, 303)
        self.assertEqual(updated.headers["Location"], "/customers/1")
        self.assertEqual(self.customers(), [("Marta Lindqvist", "", "m@fixpoint.example", "")])

    def test_update_rejects_invalid_input(self):
        self.add()
        before = self.customers()
        rejected = self.client.post("/customers/1", data={"name": "", "email": "new@mail.example"})
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b"Enter a customer name.", rejected.data)
        self.assertIn(b'value="new@mail.example"', rejected.data)
        self.assertEqual(self.customers(), before)

    def test_notes_keep_the_author_and_show_newest_first(self):
        self.add()
        first = self.client.post("/customers/1/notes", data={"body": "Prefers invoices\nby email."})
        self.assertEqual(first.status_code, 303)
        self.assertEqual(first.headers["Location"], "/customers/1")

        other = self.app.test_client()
        self.sign_in(other, "dana@example.com", "Dana")
        other.post("/customers/1/notes", data={"body": "Asked for a discount."})

        self.assertEqual(
            self.query("SELECT customer_id, author, body FROM notes ORDER BY id"),
            [(1, "Tester", "Prefers invoices by email."), (1, "Dana", "Asked for a discount.")],
        )
        page = self.client.get("/customers/1").get_data(as_text=True)
        self.assertLess(page.index("Asked for a discount."), page.index("Prefers invoices"))
        self.assertIn("Dana,", page)
        self.assertIn("Tester,", page)

    def test_empty_or_long_note_is_rejected(self):
        self.add()
        for body in ("  \n ", "x" * 1001):
            with self.subTest(length=len(body)):
                rejected = self.client.post("/customers/1/notes", data={"body": body})
                self.assertEqual(rejected.status_code, 400)
        self.assertEqual(self.query("SELECT COUNT(*) FROM notes"), [(0,)])

    def test_unknown_customer_is_not_found(self):
        valid = {"name": "Marta Lind"}
        self.assertEqual(self.client.get("/customers/7").status_code, 404)
        self.assertEqual(self.client.post("/customers/7", data=valid).status_code, 404)
        self.assertEqual(self.client.post("/customers/7", data={"name": ""}).status_code, 404)
        self.assertEqual(self.client.post("/customers/7/notes", data={"body": "Hi"}).status_code, 404)
        self.assertEqual(self.client.post("/customers/7/notes", data={"body": ""}).status_code, 404)
        self.assertEqual(self.query("SELECT COUNT(*) FROM notes"), [(0,)])
