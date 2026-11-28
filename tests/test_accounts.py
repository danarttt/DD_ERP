from helpers import AppTestCase

import accounts


class AccountsTest(AppTestCase):
    def register(self, client, email="ann@example.com", password="secret1", name="Ann"):
        return client.post("/register", data={"name": name, "email": email, "password": password})

    def login(self, client, email="ann@example.com", password="secret1", target="/login"):
        return client.post(target, data={"email": email, "password": password})

    def users(self):
        return self.query("SELECT email, name FROM users ORDER BY id")

    def demo_client(self):
        client = self.app.test_client()
        self.assertEqual(client.post("/login/demo").status_code, 303)
        return client

    def test_anonymous_visitor_is_sent_to_login(self):
        visitor = self.app.test_client()
        response = visitor.get("/settings")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/login?next=/settings")
        page = visitor.get("/login")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"Continue as demo user", page.data)
        self.assertLess(page.data.index(b"Continue as demo user"), page.data.index(b'name="email"'))

    def test_signed_in_visitor_skips_the_login_page(self):
        response = self.client.get("/login")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/")

    def test_demo_sign_in_takes_one_post(self):
        visitor = self.app.test_client()
        response = visitor.post("/login/demo")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/")
        self.assertEqual(visitor.get("/settings").status_code, 200)
        self.assertIn((accounts.DEMO_EMAIL, "Demo User"), self.users())

        self.app.test_client().post("/login/demo")
        demo_rows = self.query("SELECT id FROM users WHERE email = ?", (accounts.DEMO_EMAIL,))
        self.assertEqual(len(demo_rows), 1)

    def test_register_sign_out_and_sign_in(self):
        visitor = self.app.test_client()
        response = self.register(visitor, email=" Ann@Example.com ")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/")
        self.assertIn(("ann@example.com", "Ann"), self.users())
        self.assertEqual(visitor.get("/settings").status_code, 200)

        response = visitor.post("/logout")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertEqual(visitor.get("/settings").status_code, 302)

        self.assertEqual(self.login(visitor, email="ANN@example.com").status_code, 303)
        self.assertEqual(visitor.get("/settings").status_code, 200)

    def test_password_is_stored_hashed(self):
        self.register(self.app.test_client())
        stored = self.query("SELECT password_hash FROM users WHERE email = 'ann@example.com'")
        self.assertNotIn("secret1", stored[0][0])

    def test_registration_rejects_bad_input(self):
        visitor = self.app.test_client()
        self.register(visitor)
        visitor.post("/logout")
        before = self.users()
        for data in (
            {"email": "ANN@example.com"},
            {"email": accounts.DEMO_EMAIL},
            {"email": "bob@example.com", "password": "12345"},
            {"email": "bob@example.com", "password": "x" * 129},
            {"email": "bob@example.com", "name": " "},
            {"email": "bob@example.com", "name": "n" * 61},
            {"email": "not-an-email"},
            {"email": "bob @example.com"},
        ):
            with self.subTest(data=data):
                response = self.register(visitor, **data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(b'role="alert"', response.data)
        self.assertEqual(self.users(), before)

        duplicate = self.register(visitor)
        self.assertIn(b"An account with this email already exists.", duplicate.data)
        self.assertEqual(visitor.get("/settings").status_code, 302)

    def test_wrong_password_gives_400(self):
        visitor = self.app.test_client()
        self.register(visitor)
        visitor.post("/logout")
        for email, password in (
            ("ann@example.com", "secret2"),
            ("nobody@example.com", "secret1"),
            # The helper's user and the demo account have no usable password.
            ("tester@example.com", "x"),
            (accounts.DEMO_EMAIL, ""),
        ):
            with self.subTest(email=email):
                response = self.login(visitor, email, password)
                self.assertEqual(response.status_code, 400)
                self.assertIn(b"Wrong email or password.", response.data)
        self.assertEqual(visitor.get("/settings").status_code, 302)

    def test_next_is_followed_only_inside_the_site(self):
        visitor = self.app.test_client()
        self.register(visitor)
        for target, expected in (
            ("/settings", "/settings"),
            ("https://evil.example/", "/"),
            ("//evil.example/", "/"),
            ("/\\evil.example/", "/"),
            ("settings", "/"),
        ):
            with self.subTest(target=target):
                visitor.post("/logout")
                response = visitor.post(
                    "/login",
                    query_string={"next": target},
                    data={"email": "ann@example.com", "password": "secret1"},
                )
                self.assertEqual(response.status_code, 303)
                self.assertEqual(response.headers["Location"], expected)

    def test_profile_update(self):
        self.sign_in(self.app.test_client(), "other@example.com", "Other")
        response = self.client.post(
            "/settings/profile", data={"name": "New Name", "email": "New@Example.com"}
        )
        self.assertEqual(response.status_code, 303)
        self.assertIn(("new@example.com", "New Name"), self.users())

        for data in (
            {"name": "New Name", "email": "other@example.com"},
            {"name": "New Name", "email": accounts.DEMO_EMAIL},
            {"name": "", "email": "new@example.com"},
            {"name": "New Name", "email": "nowhere"},
        ):
            with self.subTest(data=data):
                self.assertEqual(self.client.post("/settings/profile", data=data).status_code, 400)
        self.assertIn(("new@example.com", "New Name"), self.users())

    def test_password_change_requires_the_current_password(self):
        visitor = self.app.test_client()
        self.register(visitor)
        for current, new in (("wrong-one", "secret2"), ("", "secret2"), ("secret1", "short")):
            with self.subTest(current=current, new=new):
                response = visitor.post(
                    "/settings/password", data={"current_password": current, "new_password": new}
                )
                self.assertEqual(response.status_code, 400)
        visitor.post("/logout")
        self.assertEqual(self.login(visitor).status_code, 303)

        response = visitor.post(
            "/settings/password", data={"current_password": "secret1", "new_password": "secret2"}
        )
        self.assertEqual(response.status_code, 303)
        visitor.post("/logout")
        self.assertEqual(self.login(visitor).status_code, 400)
        self.assertEqual(self.login(visitor, password="secret2").status_code, 303)

    def test_workspace_settings_are_saved_and_validated(self):
        response = self.client.post(
            "/settings/workspace", data={"company": "Acme Parts", "currency": "€", "low_stock": "12"}
        )
        self.assertEqual(response.status_code, 303)
        saved = [("company", "Acme Parts"), ("currency", "€"), ("low_stock", "12")]
        self.assertEqual(self.query("SELECT key, value FROM settings ORDER BY key"), saved)
        page = self.client.get("/settings")
        self.assertIn(b'value="Acme Parts"', page.data)
        self.assertIn(b"| Acme Parts</title>", page.data)

        for data in (
            {"company": "", "currency": "$", "low_stock": "5"},
            {"company": "c" * 41, "currency": "$", "low_stock": "5"},
            {"company": "Acme", "currency": "", "low_stock": "5"},
            {"company": "Acme", "currency": "EURO", "low_stock": "5"},
            {"company": "Acme", "currency": "$", "low_stock": "1001"},
            {"company": "Acme", "currency": "$", "low_stock": "-1"},
            {"company": "Acme", "currency": "$", "low_stock": "2.5"},
            {"company": "Acme", "currency": "$", "low_stock": ""},
        ):
            with self.subTest(data=data):
                response = self.client.post("/settings/workspace", data=data)
                self.assertEqual(response.status_code, 400)
                self.assertIn(b'role="alert"', response.data)
        self.assertEqual(self.query("SELECT key, value FROM settings ORDER BY key"), saved)

    def test_delete_account_needs_confirmation_and_signs_out(self):
        visitor = self.app.test_client()
        self.register(visitor)
        self.assertEqual(visitor.post("/settings/delete-account").status_code, 400)
        self.assertIn(("ann@example.com", "Ann"), self.users())

        response = visitor.post("/settings/delete-account", data={"confirm": "yes"})
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["Location"], "/login")
        self.assertNotIn(("ann@example.com", "Ann"), self.users())
        self.assertEqual(visitor.get("/settings").status_code, 302)
        self.assertEqual(self.login(visitor).status_code, 400)

    def test_demo_account_is_read_only(self):
        demo = self.demo_client()
        before = self.query("SELECT email, name, password_hash FROM users ORDER BY id")
        page = demo.get("/settings")
        self.assertIn(b"This is the shared demo account.", page.data)
        for field in (b'name="email"', b'name="new_password"', b'name="confirm"'):
            self.assertNotIn(field, page.data)
        self.assertIn(b'data-theme-set="system"', page.data)
        self.assertIn(b'name="company"', page.data)

        for path, data in (
            ("/settings/profile", {"name": "Mine", "email": "mine@example.com"}),
            ("/settings/password", {"current_password": "", "new_password": "secret2"}),
            ("/settings/delete-account", {"confirm": "yes"}),
        ):
            with self.subTest(path=path):
                self.assertEqual(demo.post(path, data=data).status_code, 400)
        self.assertEqual(
            self.query("SELECT email, name, password_hash FROM users ORDER BY id"), before
        )
        self.assertEqual(demo.get("/settings").status_code, 200)

        response = demo.post(
            "/settings/workspace", data={"company": "Demo Co", "currency": "$", "low_stock": "3"}
        )
        self.assertEqual(response.status_code, 303)
