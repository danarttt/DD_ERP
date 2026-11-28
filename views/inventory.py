import sqlite3

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from db import get_db
from inventory import add_part, record_movement, validate_part
from validation import parse_whole_number

bp = Blueprint("inventory", __name__)

MOVEMENTS = """
    SELECT parts.sku, parts.name, movements.quantity, movements.deal_id, movements.created_at
    FROM movements JOIN parts ON parts.id = movements.part_id
"""


def show_inventory(error=None, form=None):
    db = get_db()
    parts = db.execute("SELECT id, sku, name, stock FROM parts ORDER BY sku").fetchall()
    # Matching in Python keeps the search case-insensitive for non-ASCII names too.
    search = request.args.get("q", "").strip()
    needle = search.casefold()
    shown = [
        part for part in parts
        if needle in part["sku"].casefold() or needle in part["name"].casefold()
    ]
    movements = db.execute(MOVEMENTS + "ORDER BY movements.id DESC LIMIT 10").fetchall()
    return render_template(
        "inventory.html", parts=parts, shown=shown, search=search, movements=movements,
        error=error, form=form or {},
    ), 400 if error else 200


@bp.route("/inventory", methods=["GET"])
def index():
    return show_inventory()


@bp.route("/parts", methods=["POST"])
def create_part():
    try:
        sku, name = validate_part(request.form.get("sku", ""), request.form.get("name", ""))
        db = get_db()
        with db:
            add_part(db, sku, name)
    except ValueError as error:
        return show_inventory(str(error), request.form)
    except sqlite3.IntegrityError as error:
        if error.sqlite_errorname != "SQLITE_CONSTRAINT_UNIQUE":
            raise
        return show_inventory("A part with this code already exists.", request.form)
    flash(f"Part {sku} added.")
    return redirect(url_for("inventory.index"), code=303)


@bp.route("/movements", methods=["POST"])
def create_movement():
    direction = request.form.get("direction")
    if direction not in {"in", "out"}:
        return show_inventory("Choose a movement type.", request.form)
    part_id = parse_whole_number(request.form.get("part_id"))
    if part_id is None or not 1 <= part_id <= 2**63 - 1:
        return show_inventory("Choose an existing part.", request.form)
    quantity = parse_whole_number(request.form.get("quantity"))
    if quantity is None or not 1 <= quantity <= 1_000_000:
        return show_inventory("Enter a whole quantity between 1 and 1,000,000.", request.form)

    db = get_db()
    try:
        with db:
            record_movement(db, part_id, quantity if direction == "in" else -quantity)
    except ValueError as error:
        return show_inventory(str(error), request.form)
    flash("Movement saved.")
    return redirect(url_for("inventory.index"), code=303)


@bp.route("/inventory/movements", methods=["GET"])
def movements():
    db = get_db()
    parts = db.execute("SELECT id, sku, name FROM parts ORDER BY sku").fetchall()
    part_id = None
    if request.args.get("part_id"):
        part_id = parse_whole_number(request.args["part_id"])
        if part_id not in {part["id"] for part in parts}:
            abort(404)
        rows = db.execute(
            MOVEMENTS + "WHERE movements.part_id = ? ORDER BY movements.id DESC", (part_id,)
        ).fetchall()
    else:
        rows = db.execute(MOVEMENTS + "ORDER BY movements.id DESC").fetchall()
    return render_template("movements.html", parts=parts, part_id=part_id, movements=rows)
