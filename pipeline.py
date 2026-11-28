import crm
from inventory import record_movement
from validation import clean_text, parse_whole_number

MAX_AMOUNT = 100_000_000
MAX_QUANTITY = 1_000_000
MAX_ID = 2**63 - 1
NEXT_STAGE = {"lead": "qualified", "qualified": "proposal", "proposal": "won"}
CLOSED = "A won deal is closed and cannot be changed."


def parse_id(text):
    """Return a row id that SQLite can store, or None."""
    number = parse_whole_number(text)
    return number if number is not None and 1 <= number <= MAX_ID else None


def validate_deal(db, form):
    customer_id = parse_id(form.get("customer_id"))
    if customer_id is None or not db.execute(
        "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
    ).fetchone():
        raise ValueError("Choose an existing customer.")
    title = clean_text(form.get("title"), "a deal title", 120)
    amount_text = (form.get("amount") or "").strip()
    amount = parse_whole_number(amount_text) if amount_text else 0
    if amount is None or amount > MAX_AMOUNT:
        raise ValueError("Enter the amount as a whole number from 0 to 100,000,000.")
    return {"customer_id": customer_id, "title": title, "amount": amount}


def add_deal(db, values):
    return db.execute(
        "INSERT INTO deals (customer_id, title, amount) VALUES (?, ?, ?)",
        (values["customer_id"], values["title"], values["amount"]),
    ).lastrowid


def touch_open_deal(db, deal_id):
    # Checking the stage in the UPDATE itself keeps a deal that is being won
    # by another request from changing underneath it.
    updated = db.execute(
        "UPDATE deals SET updated_at = CURRENT_TIMESTAMP WHERE id = ? AND stage != 'won'",
        (deal_id,),
    )
    if updated.rowcount == 0:
        raise ValueError(CLOSED)


def update_deal(db, deal_id, values):
    touch_open_deal(db, deal_id)
    db.execute(
        "UPDATE deals SET customer_id = ?, title = ?, amount = ? WHERE id = ?",
        (values["customer_id"], values["title"], values["amount"], deal_id),
    )


def set_item(db, deal_id, part_id, quantity):
    touch_open_deal(db, deal_id)
    if type(part_id) is not int or not 1 <= part_id <= MAX_ID or not db.execute(
        "SELECT 1 FROM parts WHERE id = ?", (part_id,)
    ).fetchone():
        raise ValueError("Choose an existing part.")
    if type(quantity) is not int or not 1 <= quantity <= MAX_QUANTITY:
        raise ValueError("Enter a whole quantity between 1 and 1,000,000.")
    db.execute(
        "INSERT INTO deal_items (deal_id, part_id, quantity) VALUES (?, ?, ?) "
        "ON CONFLICT(deal_id, part_id) DO UPDATE SET quantity = excluded.quantity",
        (deal_id, part_id, quantity),
    )


def remove_item(db, deal_id, item_id):
    touch_open_deal(db, deal_id)
    db.execute("DELETE FROM deal_items WHERE id = ? AND deal_id = ?", (item_id, deal_id))


def move_to_stage(db, deal, stage):
    """Change the stage; winning a deal issues its parts from stock.

    Run it inside one transaction so a part that is short leaves everything as it was.
    """
    if deal["stage"] == "won":
        raise ValueError(CLOSED)
    if stage not in crm.STAGE_LABELS:
        raise ValueError("Choose a stage from the list.")

    if stage == "won":
        items = db.execute(
            "SELECT i.part_id, i.quantity, p.sku, p.stock FROM deal_items i "
            "JOIN parts p ON p.id = i.part_id WHERE i.deal_id = ? ORDER BY p.sku",
            (deal["id"],),
        ).fetchall()
        for item in items:
            if item["stock"] < item["quantity"]:
                raise ValueError(
                    f"Not enough {item['sku']} in stock: {item['quantity']} needed, "
                    f"{item['stock']} available."
                )
        for item in items:
            record_movement(db, item["part_id"], -item["quantity"], deal["id"])

    updated = db.execute(
        "UPDATE deals SET stage = ?, updated_at = CURRENT_TIMESTAMP "
        "WHERE id = ? AND stage != 'won'",
        (stage, deal["id"]),
    )
    if updated.rowcount == 0:
        raise ValueError(CLOSED)
