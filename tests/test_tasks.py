import sqlite3
from contextlib import closing
from datetime import date, timedelta

from helpers import AppTestCase


class TasksTest(AppTestCase):
    def setUp(self):
        super().setUp()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT INTO customers (name) VALUES ('Marta Lind')")

    def add(self, **fields):
        data = {"title": "Send the quote"}
        data.update(fields)
        return self.client.post("/tasks", data=data)

    def tasks(self):
        return self.query("SELECT title, due_date, done, customer_id FROM tasks ORDER BY id")

    def test_empty_list_renders(self):
        page = self.client.get("/tasks")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"No tasks yet.", page.data)

    def test_create_without_date_and_customer(self):
        created = self.add(title="  Order back covers ", due_date="", customer_id="")
        self.assertEqual(created.status_code, 303)
        self.assertEqual(created.headers["Location"], "/tasks")
        self.assertEqual(self.tasks(), [("Order back covers", None, 0, None)])

    def test_create_with_date_and_customer(self):
        self.assertEqual(self.add(due_date="2030-02-28", customer_id="1").status_code, 303)
        self.assertEqual(self.tasks(), [("Send the quote", "2030-02-28", 0, 1)])
        page = self.client.get("/tasks")
        self.assertIn(b"2030-02-28", page.data)
        self.assertIn(b'<a href="/customers/1">Marta Lind</a>', page.data)

    def test_invalid_input_is_rejected(self):
        cases = [
            ({"title": " "}, b"Enter a task title."),
            ({"title": "x" * 141}, b"within 140 characters"),
            ({"due_date": "2030-02-30"}, b"Enter the due date as YYYY-MM-DD."),
            ({"due_date": "tomorrow"}, b"Enter the due date as YYYY-MM-DD."),
            ({"customer_id": "7"}, b"Choose an existing customer."),
            ({"customer_id": "one"}, b"Choose an existing customer."),
        ]
        for fields, message in cases:
            with self.subTest(fields=fields):
                rejected = self.add(**fields)
                self.assertEqual(rejected.status_code, 400)
                self.assertIn(message, rejected.data)
        self.assertEqual(self.tasks(), [])

    def test_rejected_form_keeps_its_values(self):
        rejected = self.add(title="Call Marta", due_date="soon", customer_id="1",
                            next="/customers/1")
        self.assertEqual(rejected.status_code, 400)
        self.assertIn(b'value="Call Marta"', rejected.data)
        self.assertIn(b'<option value="1" selected>', rejected.data)
        self.assertIn(b'name="next" value="/customers/1"', rejected.data)

    def test_toggle_twice_returns_to_open(self):
        self.add()
        self.assertEqual(self.client.post("/tasks/1/toggle").status_code, 303)
        self.assertEqual(self.tasks(), [("Send the quote", None, 1, None)])
        self.assertEqual(self.client.post("/tasks/1/toggle").status_code, 303)
        self.assertEqual(self.tasks(), [("Send the quote", None, 0, None)])

    def test_delete_removes_the_task(self):
        self.add()
        self.add(title="Call Oleh")
        deleted = self.client.post("/tasks/1/delete")
        self.assertEqual(deleted.status_code, 303)
        self.assertEqual(self.tasks(), [("Call Oleh", None, 0, None)])

    def test_unknown_task_is_not_found(self):
        self.assertEqual(self.client.post("/tasks/7/toggle").status_code, 404)
        self.assertEqual(self.client.post("/tasks/7/delete").status_code, 404)

    def test_views_filter_and_count_tasks(self):
        self.add(title="Open task")
        self.add(title="Finished task")
        self.add(title="Another open task")
        self.client.post("/tasks/2/toggle")

        for path in ("/tasks", "/tasks?show=open", "/tasks?show=unknown"):
            with self.subTest(path=path):
                page = self.client.get(path)
                self.assertIn(b"Open task", page.data)
                self.assertIn(b"Another open task", page.data)
                self.assertNotIn(b"Finished task", page.data)
        done = self.client.get("/tasks?show=done")
        self.assertIn(b"Finished task", done.data)
        self.assertNotIn(b"Open task", done.data)
        self.assertIn(b'<td class="done">Finished task</td>', done.data)
        everything = self.client.get("/tasks?show=all")
        self.assertIn(b"Finished task", everything.data)
        self.assertIn(b"Open task", everything.data)
        for label in (b"Open (2)", b"Done (1)", b"All (3)"):
            self.assertIn(label, everything.data)

    def test_only_unfinished_past_tasks_are_overdue(self):
        yesterday = (date.today() - timedelta(days=1)).isoformat()
        self.add(title="Late task", due_date=yesterday)
        self.assertIn(b"overdue", self.client.get("/tasks").data)
        self.client.post("/tasks/1/toggle")
        self.assertNotIn(b"overdue", self.client.get("/tasks?show=all").data)

        self.add(title="Due today", due_date=date.today().isoformat())
        self.assertNotIn(b"overdue", self.client.get("/tasks").data)

    def test_actions_keep_the_current_view(self):
        self.add()
        toggled = self.client.post("/tasks/1/toggle", data={"show": "all"})
        self.assertEqual(toggled.headers["Location"], "/tasks?show=all")
        deleted = self.client.post("/tasks/1/delete", data={"show": "done"})
        self.assertEqual(deleted.headers["Location"], "/tasks?show=done")
        created = self.add(show="nonsense")
        self.assertEqual(created.headers["Location"], "/tasks")

    def test_local_next_is_followed(self):
        created = self.add(customer_id="1", next="/customers/1")
        self.assertEqual(created.status_code, 303)
        self.assertEqual(created.headers["Location"], "/customers/1")
        toggled = self.client.post("/tasks/1/toggle", data={"next": "/customers/1"})
        self.assertEqual(toggled.headers["Location"], "/customers/1")
        deleted = self.client.post("/tasks/1/delete", data={"next": "/customers/1"})
        self.assertEqual(deleted.headers["Location"], "/customers/1")

    def test_external_next_is_ignored(self):
        for target in ("https://evil.example/", "//evil.example/", "/\\evil.example", "evil"):
            with self.subTest(target=target):
                created = self.add(next=target)
                self.assertEqual(created.status_code, 303)
                self.assertEqual(created.headers["Location"], "/tasks")
