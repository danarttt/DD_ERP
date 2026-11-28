from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import crm
from contacts import validate_customer, validate_note
from db import get_db

bp = Blueprint("customers", __name__)


def render_index(error=None):
    db = get_db()
    marks = ", ".join("?" * len(crm.OPEN_STAGES))
    customers = db.execute(
        "SELECT c.id, c.name, c.company, c.email, c.phone, "
        f"(SELECT COUNT(*) FROM deals d WHERE d.customer_id = c.id AND d.stage IN ({marks})) "
        "AS open_deals FROM customers c ORDER BY c.name COLLATE NOCASE, c.id",
        crm.OPEN_STAGES,
    ).fetchall()
    total = len(customers)
    search = request.args.get("q", "").strip()
    if search:
        # SQLite's LIKE ignores case only for ASCII letters, so match in Python instead.
        needle = search.casefold()
        customers = [
            row for row in customers
            if any(needle in row[field].casefold() for field in ("name", "company", "email"))
        ]
    return render_template(
        "customers.html", customers=customers, total=total, search=search,
        error=error, form=request.form,
    ), 400 if error else 200


def render_detail(customer_id, error=None):
    db = get_db()
    customer = db.execute(
        "SELECT id, name, company, email, phone FROM customers WHERE id = ?", (customer_id,)
    ).fetchone()
    if customer is None:
        abort(404)
    notes = db.execute(
        "SELECT author, body, created_at FROM notes WHERE customer_id = ? ORDER BY id DESC",
        (customer_id,),
    ).fetchall()
    deals = db.execute(
        "SELECT id, title, amount, stage FROM deals WHERE customer_id = ? ORDER BY id DESC",
        (customer_id,),
    ).fetchall()
    tasks = db.execute(
        "SELECT id, title, due_date, done FROM tasks WHERE customer_id = ? "
        "ORDER BY done, due_date IS NULL, due_date, id",
        (customer_id,),
    ).fetchall()
    return render_template(
        "customer.html", customer=customer, notes=notes, deals=deals, tasks=tasks,
        error=error, form=request.form,
    ), 400 if error else 200


@bp.route("/customers", methods=["GET"])
def index():
    return render_index()


@bp.route("/customers", methods=["POST"])
def create():
    try:
        customer = validate_customer(request.form)
    except ValueError as error:
        return render_index(str(error))
    db = get_db()
    with db:
        customer_id = db.execute(
            "INSERT INTO customers (name, company, email, phone) "
            "VALUES (:name, :company, :email, :phone)",
            customer,
        ).lastrowid
    flash("Customer added.")
    return redirect(url_for("customers.detail", customer_id=customer_id), code=303)


@bp.route("/customers/<int:customer_id>", methods=["GET"])
def detail(customer_id):
    return render_detail(customer_id)


@bp.route("/customers/<int:customer_id>", methods=["POST"])
def update(customer_id):
    try:
        customer = validate_customer(request.form)
    except ValueError as error:
        return render_detail(customer_id, str(error))
    db = get_db()
    with db:
        updated = db.execute(
            "UPDATE customers SET name = :name, company = :company, email = :email, "
            "phone = :phone WHERE id = :id",
            {**customer, "id": customer_id},
        )
    if updated.rowcount == 0:
        abort(404)
    flash("Customer saved.")
    return redirect(url_for("customers.detail", customer_id=customer_id), code=303)


@bp.route("/customers/<int:customer_id>/notes", methods=["POST"])
def add_note(customer_id):
    try:
        body = validate_note(request.form.get("body"))
    except ValueError as error:
        return render_detail(customer_id, str(error))
    db = get_db()
    if db.execute("SELECT 1 FROM customers WHERE id = ?", (customer_id,)).fetchone() is None:
        abort(404)
    with db:
        db.execute(
            "INSERT INTO notes (customer_id, author, body) VALUES (?, ?, ?)",
            (customer_id, g.user["name"], body),
        )
    flash("Note added.")
    return redirect(url_for("customers.detail", customer_id=customer_id), code=303)
