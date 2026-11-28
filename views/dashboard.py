from datetime import date

from flask import Blueprint, render_template

import crm
from db import get_db, get_settings

bp = Blueprint("dashboard", __name__)


@bp.route("/", methods=["GET"])
def index():
    db = get_db()
    today = date.today().isoformat()
    low_stock = get_settings(db)["low_stock"]

    by_stage = {
        row["stage"]: row for row in db.execute(
            "SELECT stage, COUNT(*) AS deals, COALESCE(SUM(amount), 0) AS amount "
            "FROM deals GROUP BY stage"
        )
    }
    pipeline = []
    for stage, label in crm.STAGES:
        row = by_stage.get(stage)
        pipeline.append({
            "stage": stage,
            "label": label,
            "deals": row["deals"] if row else 0,
            "amount": row["amount"] if row else 0,
        })
    largest = max(row["amount"] for row in pipeline)
    for row in pipeline:
        row["share"] = round(row["amount"] * 100 / largest) if largest else 0
    open_deals = [row for row in pipeline if row["stage"] in crm.OPEN_STAGES]

    stock = db.execute(
        "SELECT COUNT(*) AS parts, COALESCE(SUM(stock), 0) AS units, "
        "COALESCE(SUM(stock <= ?), 0) AS low FROM parts", (low_stock,)
    ).fetchone()
    tasks = db.execute(
        "SELECT COUNT(*) AS open, COALESCE(SUM(due_date < ?), 0) AS overdue "
        "FROM tasks WHERE done = 0", (today,)
    ).fetchone()
    totals = {
        "parts": stock["parts"],
        "units": stock["units"],
        "low": stock["low"],
        "customers": db.execute("SELECT COUNT(*) FROM customers").fetchone()[0],
        "open_deals": sum(row["deals"] for row in open_deals),
        "pipeline": sum(row["amount"] for row in open_deals),
        "won": by_stage["won"]["amount"] if "won" in by_stage else 0,
        "open_tasks": tasks["open"],
        "overdue": tasks["overdue"],
    }

    low_parts = db.execute(
        "SELECT sku, name, stock FROM parts WHERE stock <= ? ORDER BY stock, sku LIMIT 6",
        (low_stock,),
    ).fetchall()
    upcoming = db.execute("""
        SELECT tasks.title, tasks.due_date, tasks.customer_id, customers.name AS customer
        FROM tasks LEFT JOIN customers ON customers.id = tasks.customer_id
        WHERE tasks.done = 0
        ORDER BY tasks.due_date IS NULL, tasks.due_date, tasks.id
        LIMIT 6
    """).fetchall()
    movements = db.execute("""
        SELECT parts.sku, parts.name, movements.quantity, movements.deal_id, movements.created_at
        FROM movements JOIN parts ON parts.id = movements.part_id
        ORDER BY movements.id DESC
        LIMIT 6
    """).fetchall()
    return render_template(
        "dashboard.html", totals=totals, pipeline=pipeline, low_parts=low_parts,
        upcoming=upcoming, movements=movements,
    )
