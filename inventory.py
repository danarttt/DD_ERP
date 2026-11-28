import re


def validate_part(sku, name):
    if not isinstance(sku, str) or not isinstance(name, str):
        raise ValueError("Part code and name must be text.")
    sku = sku.strip()
    # Drop control and zero-width characters so the name cannot look empty.
    name = "".join(ch for ch in name if ch.isprintable()).strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,31}", sku):
        raise ValueError("Use 1–32 letters, digits, hyphens or underscores for the part code.")
    if not 1 <= len(name) <= 100:
        raise ValueError("Enter a part name between 1 and 100 characters.")
    return sku.upper(), name


def add_part(db, sku, name):
    return db.execute("INSERT INTO parts (sku, name) VALUES (?, ?)", (sku, name)).lastrowid


def record_movement(db, part_id, quantity, deal_id=None):
    if type(quantity) is not int or not 1 <= abs(quantity) <= 1_000_000:
        raise ValueError("Enter a whole quantity between 1 and 1,000,000.")

    # The guarded UPDATE checks and changes the stock in the same SQL statement.
    updated = db.execute(
        "UPDATE parts SET stock = stock + ? WHERE id = ? AND stock + ? >= 0",
        (quantity, part_id, quantity),
    )
    if updated.rowcount == 0:
        part = db.execute("SELECT stock FROM parts WHERE id = ?", (part_id,)).fetchone()
        if part is None:
            raise ValueError("Choose an existing part.")
        raise ValueError(f"Insufficient stock. Available quantity: {part['stock']}.")
    db.execute(
        "INSERT INTO movements (part_id, quantity, deal_id) VALUES (?, ?, ?)",
        (part_id, quantity, deal_id),
    )
