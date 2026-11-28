import re
from datetime import date

from validation import clean_text, parse_whole_number


def validate_customer(form):
    name = clean_text(form.get("name"), "a customer name", 100)
    company = clean_text(form.get("company"), "the company", 100, required=False)
    email = clean_text(form.get("email"), "the email", 254, required=False)
    phone = clean_text(form.get("phone"), "the phone number", 32, required=False)
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("Enter an email address like name@example.com.")
    if phone and not (re.fullmatch(r"[0-9 +()-]+", phone) and re.search(r"[0-9]", phone)):
        raise ValueError("Use only digits, spaces and + - ( ) in the phone number.")
    return {"name": name, "company": company, "email": email, "phone": phone}


def validate_task(db, form):
    title = clean_text(form.get("title"), "a task title", 140)

    due_date = clean_text(form.get("due_date"), "the due date", 10, required=False) or None
    if due_date is not None:
        try:
            due_date = date.fromisoformat(due_date).isoformat()
        except ValueError:
            raise ValueError("Enter the due date as YYYY-MM-DD.") from None

    customer_id = None
    if form.get("customer_id"):
        customer_id = parse_whole_number(form.get("customer_id"))
        found = customer_id is not None and db.execute(
            "SELECT 1 FROM customers WHERE id = ?", (customer_id,)
        ).fetchone()
        if not found:
            raise ValueError("Choose an existing customer.")
    return {"title": title, "due_date": due_date, "customer_id": customer_id}


def validate_note(text):
    # clean_text drops line breaks, so turn them into spaces first to keep words apart.
    if isinstance(text, str):
        text = " ".join(text.split())
    return clean_text(text, "a note", 1000)
