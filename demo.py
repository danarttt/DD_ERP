from datetime import date, timedelta

CUSTOMERS = [
    ("Marta Lind", "FixPoint Repairs", "marta@fixpoint.example", "+1 555 0101"),
    ("Oleh Bondar", "Bondar Mobile Service", "oleh@bondar.example", "+1 555 0134"),
    ("Sara Kim", "Second Life Phones", "sara@secondlife.example", "+1 555 0178"),
    ("Tom Reyes", "", "tom.reyes@mail.example", "+1 555 0192"),
]
# customer index, title, amount, stage, [(part code, quantity)]
DEALS = [
    (0, "Monthly battery restock", 1800, "proposal", [("BAT-400", 6)]),
    (1, "Camera modules for refurbishing", 2400, "qualified", [("CAM-130", 4)]),
    (2, "Charging ports, bulk order", 950, "lead", [("PRT-0C1", 20)]),
    (2, "Back covers, trial batch", 300, "lead", []),
    (3, "Single battery replacement", 45, "lost", []),
]
# title, days from today, customer index or None
TASKS = [
    ("Send the battery quote to Marta", 1, 0),
    ("Call Oleh about camera delivery dates", 3, 1),
    ("Check charging port stock before confirming", -1, 2),
    ("Order more back covers", 5, None),
]
NOTES = [
    (0, "Wants a fixed monthly delivery. Prefers invoices by email."),
    (2, "Asked for a discount on orders above 50 units."),
]


def load_crm_demo(db):
    """Insert the sample CRM records unless customers already exist."""
    if db.execute("SELECT 1 FROM customers LIMIT 1").fetchone():
        return False
    customer_ids = [
        db.execute(
            "INSERT INTO customers (name, company, email, phone) VALUES (?, ?, ?, ?)", row
        ).lastrowid
        for row in CUSTOMERS
    ]
    parts = {row["sku"]: row["id"] for row in db.execute("SELECT id, sku FROM parts")}
    for customer, title, amount, stage, items in DEALS:
        deal_id = db.execute(
            "INSERT INTO deals (customer_id, title, amount, stage) VALUES (?, ?, ?, ?)",
            (customer_ids[customer], title, amount, stage),
        ).lastrowid
        for sku, quantity in items:
            if sku in parts:
                db.execute(
                    "INSERT INTO deal_items (deal_id, part_id, quantity) VALUES (?, ?, ?)",
                    (deal_id, parts[sku], quantity),
                )
    today = date.today()
    for title, days, customer in TASKS:
        db.execute(
            "INSERT INTO tasks (title, due_date, customer_id) VALUES (?, ?, ?)",
            (title, (today + timedelta(days=days)).isoformat(),
             None if customer is None else customer_ids[customer]),
        )
    for customer, body in NOTES:
        db.execute(
            "INSERT INTO notes (customer_id, author, body) VALUES (?, ?, ?)",
            (customer_ids[customer], "Demo User", body),
        )
    return True
